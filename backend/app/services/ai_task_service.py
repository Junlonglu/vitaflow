from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.models.ai_config import FlowPointTransaction
from app.models.ai_task import AiTask
from app.models.user import User
from app.services.ai.token_usage import merge_token_usage, normalize_token_usage
from app.services.ai_config_service import (
    get_active_ai_config,
    get_ai_config_by_id,
    get_catalog_capabilities_sync,
    get_default_chat_ai_config,
)
from app.services.flow_points_service import (
    ACTIVE_AI_FEATURE_TYPES,
    POINT_ZERO,
    add_point_transaction,
    consume_flow_points,
    estimate_tokens,
    point_amount,
    point_number,
    precheck_flow_points,
    settle_task_flow_points,
)

if TYPE_CHECKING:
    from app.schemas.ai import AiServiceTraceRequest

logger = logging.getLogger(__name__)

# 执行结果（status）
TASK_PENDING = "pending"
TASK_SUCCESS = "success"
TASK_FAILED = "failed"

# 计费结果（billing_status），与 status 正交：
#   unbilled 已建任务、结算尚未完成（进程中断会停在这里，由清扫器接手）
#   billed   已按实际用量结清
#   refunded 执行失败且预扣点数已退回
#   failed   结算过程自身异常（内容可能已交付，需要人工核对）
#   none     不涉及平台计费（用户自带模型）
BILLING_UNBILLED = "unbilled"
BILLING_BILLED = "billed"
BILLING_REFUNDED = "refunded"
BILLING_FAILED = "failed"
BILLING_NONE = "none"

# 平台自己的任务，不是用户发起的动作：出现在「我的 AI 记录」里只会让用户
# 困惑（"chat_summary" 是什么？），也会让用户侧的调用次数虚高（RF-018）。
# 它们是真实的平台成本，所以只从用户视图里排除，统计与成本核算仍要算上。
INTERNAL_TASK_TYPES = frozenset({"chat_summary"})


def user_visible_task_clause():
    """用户侧列表的过滤条件。定义在这里，避免每个列表各写一遍漏一个。"""
    return AiTask.task_type.notin_(INTERNAL_TASK_TYPES)


def task_lease_deadline(now: datetime | None = None) -> datetime:
    base = now or datetime.now()
    return base + timedelta(seconds=int(settings.ai_task_lease_seconds))


def create_ai_task(
    db: Session,
    user_id: int,
    task_type: str,
    resume_id: int | None = None,
    input_data: dict[str, Any] | None = None,
    model_name: str | None = None,
    feature: str | None = None,
    turn_id: int | None = None,
    turn_slot: int | None = None,
) -> AiTask:
    # 有回合键才写槽位：历史/非对话任务留给 NULL，唯一索引对 NULL 不生效，
    # 不会因为这些行互相冲突。
    slot = turn_slot if turn_slot is not None else (0 if turn_id is not None else None)
    task = AiTask(
        user_id=user_id,
        resume_id=resume_id,
        task_type=task_type,
        feature=feature,
        input_data=input_data or {},
        model_name=model_name,
        status=TASK_PENDING,
        billing_status=BILLING_UNBILLED,
        # 没租约的 pending 行等于永久挂起：进程被杀、Node 超时、客户端断连都会让它
        # 停在这里，预扣的点数也跟着卡住。清扫器只认这一列。
        expires_at=task_lease_deadline(),
        turn_id=turn_id,
        turn_slot=slot,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def turn_tasks(db: Session, turn_id: int) -> list[AiTask]:
    """同一回合已落库的任务行，按槽位排序（计费幂等的判重依据）。"""
    return list(
        db.scalars(
            select(AiTask)
            .where(AiTask.turn_id == turn_id)
            .order_by(AiTask.turn_slot.asc(), AiTask.id.asc())
        )
    )



def _log_finish(task: AiTask) -> None:
    """一行可 grep 的收尾日志：`turn_id=` 能把「消息 / 任务 / 流水」串起来。

    事后复盘一次故障回合，先 grep `turn_id=<消息 id>`，再看 `billing=` 与
    `points=`，就不用再去数据库里拼三张表（M5）。
    """
    logger.info(
        "任务收尾 task_id=%s turn_id=%s type=%s status=%s billing=%s points=%s",
        task.id,
        task.turn_id if task.turn_id is not None else "-",
        task.task_type,
        task.status,
        task.billing_status,
        point_number(task.points_used),
    )


def finish_ai_task(
    db: Session,
    task: AiTask,
    status: str,
    error_message: str | None = None,
    output_data: dict[str, Any] | None = None,
    token_usage: dict[str, Any] | None = None,
    settle: bool = True,
) -> None:
    # AI 服务可能复用过同一个 Session，事务可能停在失败状态。只在真的需要时
    # 回滚：无条件 rollback 会把调用方尚未提交的变更一起丢掉，这是个随时会
    # 被踩的坑（当前调用点恰好都先 commit 过，不代表以后也是）。
    if not db.is_active:
        db.rollback()
        refreshed = db.get(AiTask, task.id)
        if refreshed is None:
            return
        task = refreshed
    now = datetime.now()
    next_error = error_message[:4000] if error_message else None
    next_output = output_data or {}
    next_input = merge_token_usage(task.input_data or {}, token_usage) if token_usage else task.input_data
    next_tokens = int(next_input["token_usage"]["total_tokens"] or 0) if token_usage else task.tokens_used

    if status == TASK_PENDING:
        # 非终态保持租约，留给清扫器收尾。
        task.status = status
        task.error_message = next_error
        task.output_data = next_output
        task.input_data = next_input
        task.tokens_used = next_tokens
        task.update_time = now
        task.billing_status = BILLING_UNBILLED
        task.expires_at = task.expires_at or task_lease_deadline()
        db.add(task)
        db.commit()
        _log_finish(task)
        return

    if status == TASK_FAILED:
        # 必须先原子抢占 pending -> failed（在修改内存 ORM 属性触发 autoflush 之前），
        # 确保与 expire_stale_pending_tasks 并发时只有唯一胜出方执行退款。
        with db.no_autoflush:
            claimed = db.execute(
                update(AiTask)
                .where(AiTask.id == task.id, AiTask.status == TASK_PENDING)
                .values(
                    status=TASK_FAILED,
                    expires_at=None,
                    error_message=next_error,
                    output_data=next_output,
                    input_data=next_input,
                    tokens_used=next_tokens,
                    update_time=now,
                )
                .execution_options(synchronize_session=False)
            )
        if claimed.rowcount == 0:
            db.rollback()
            return
        db.expire(task)
        task = db.get(AiTask, task.id) or task
        if token_usage:
            transactions = db.scalars(
                select(FlowPointTransaction).where(FlowPointTransaction.task_id == task.id)
            ).all()
            for transaction in transactions:
                transaction.tokens_used = task.tokens_used
                db.add(transaction)
        _refund_failed_task_points(db, task)
        task.billing_status = BILLING_REFUNDED
        db.add(task)
        db.commit()
        _log_finish(task)
        return

    # 非失败终态（success）同样必须从 pending 抢占，防止已过期退款的任务被复活。
    with db.no_autoflush:
        claimed = db.execute(
            update(AiTask)
            .where(AiTask.id == task.id, AiTask.status == TASK_PENDING)
            .values(
                status=status,
                expires_at=None,
                error_message=next_error,
                output_data=next_output,
                input_data=next_input,
                tokens_used=next_tokens,
                billing_status=BILLING_NONE if not settle else BILLING_UNBILLED,
                update_time=now,
            )
            .execution_options(synchronize_session=False)
        )
    if claimed.rowcount == 0:
        db.rollback()
        return
    if token_usage:
        transactions = db.scalars(
            select(FlowPointTransaction).where(FlowPointTransaction.task_id == task.id)
        ).all()
        for transaction in transactions:
            transaction.tokens_used = next_tokens
            db.add(transaction)
    db.commit()
    db.expire(task)
    task = db.get(AiTask, task.id) or task

    if not settle:
        _log_finish(task)
        return

    # 交付结果与结算分两个事务落地：结算抛错时不能把 status 改回 failed——
    # 内容已经给到用户了，看板的成功率不该因此变差（RF-017）。
    settle_task_billing(db, task)
    _log_finish(task)


def settle_task_billing(db: Session, task: AiTask) -> bool:
    """按实际用量结清任务，只改 billing_status。返回是否结清。

    通过原子抢占 ``billing_status IN ('unbilled', 'failed') -> 'settling'``，
    确保定时清扫器、后台手动 sweep 与主流程并发时绝不重复扣款。
    """
    claimed = db.execute(
        update(AiTask)
        .where(
            AiTask.id == task.id,
            AiTask.billing_status.in_((BILLING_UNBILLED, BILLING_FAILED)),
        )
        .values(billing_status="settling", update_time=datetime.now())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if claimed.rowcount == 0:
        db.expire(task)
        refreshed = db.get(AiTask, task.id)
        return bool(refreshed and refreshed.billing_status == BILLING_BILLED)
    db.expire(task)
    task = db.get(AiTask, task.id) or task
    try:
        settle_task_flow_points(db, task)
        task.billing_status = BILLING_BILLED
        db.add(task)
        db.commit()
        return True
    except Exception:  # noqa: BLE001 - 结算失败不能反向影响已交付的回合
        logger.exception("AI 任务结算失败，已标记待核 task_id=%s", task.id)
        db.rollback()
        refreshed = db.get(AiTask, task.id)
        if refreshed is None:
            return False
        refreshed.billing_status = BILLING_FAILED
        db.add(refreshed)
        db.commit()
        return False


def _refund_failed_task_points(db: Session, task: AiTask) -> None:
    """Return points for failed AI tasks once, keeping usage history auditable."""
    transactions = list(
        db.scalars(select(FlowPointTransaction).where(FlowPointTransaction.task_id == task.id))
    )
    net_points = sum((point_amount(item.points_delta) for item in transactions), POINT_ZERO)
    if net_points >= 0:
        task.points_used = POINT_ZERO
        return

    refund_points = abs(net_points)
    user = db.get(User, task.user_id)
    if not user:
        task.points_used = POINT_ZERO
        return

    # 余额变更必须交给数据库做增量：这里原来是 `user.flow_points = 旧值 + 退款`，
    # 同一个用户两个任务同时失败时会互相覆盖，只退一次（RF-015）。
    add_point_transaction(
        db,
        user,
        task.task_type,
        refund_points,
        "AI 任务失败，自动退还 Flow Points",
        task=task,
        tokens_used=int(task.tokens_used or 0),
    )
    # 退款流水落库后该任务的净额正好归零，显式写 0 而不是依赖净额推算。
    task.points_used = POINT_ZERO
    db.add(task)


def ai_task_usage_payload(task: AiTask) -> dict[str, Any]:
    return {
        "points_used": point_number(task.points_used),
        "tokens_used": int(task.tokens_used or 0),
        "token_usage": (task.input_data or {}).get("token_usage"),
    }


def expire_stale_pending_tasks(db: Session, *, now: datetime | None = None, limit: int = 200) -> int:
    """把租约过期的 pending 任务收尾：failed + 退款。返回处理条数。

    以 `status='pending' AND expires_at < now` 为唯一判据，配合条件 UPDATE 抢占，
    所以两个清扫器同时跑也不会退两次款（第二次 UPDATE 的 rowcount 是 0）。
    """
    moment = now or datetime.now()
    stale_ids = list(
        db.scalars(
            select(AiTask.id)
            .where(
                AiTask.status == TASK_PENDING,
                AiTask.expires_at.is_not(None),
                AiTask.expires_at < moment,
            )
            .order_by(AiTask.id.asc())
            .limit(limit)
        )
    )
    handled = 0
    for task_id in stale_ids:
        # 抢占：只有把 pending 改成 failed 的那个进程负责退款。
        claimed = db.execute(
            update(AiTask)
            .where(AiTask.id == task_id, AiTask.status == TASK_PENDING)
            .values(
                status=TASK_FAILED,
                expires_at=None,
                error_message="任务超时未结算，已自动结束并退回预扣点数",
                update_time=datetime.now(),
            )
            .execution_options(synchronize_session=False)
        )
        db.commit()
        if not claimed.rowcount:
            continue
        task = db.get(AiTask, task_id)
        if task is None:
            continue
        db.refresh(task)
        _refund_failed_task_points(db, task)
        task.billing_status = BILLING_REFUNDED
        db.add(task)
        db.commit()
        handled += 1
    return handled


def settle_overdue_billed_tasks(db: Session, *, now: datetime | None = None, limit: int = 100) -> int:
    """补结算「已交付但没结完账」的任务。返回处理条数。

    交付与结算分两个事务：进程恰好死在两者之间时，任务停在 success/unbilled，
    已经没有租约（终态）也没有人再管它——用户用了服务但平台没收钱。
    """
    moment = now or datetime.now()
    overdue = list(
        db.scalars(
            select(AiTask)
            .where(
                AiTask.status == TASK_SUCCESS,
                AiTask.billing_status == BILLING_UNBILLED,
                AiTask.create_time < moment - timedelta(seconds=int(settings.ai_task_lease_seconds)),
            )
            .order_by(AiTask.id.asc())
            .limit(limit)
        )
    )
    handled = 0
    for task in overdue:
        settle_task_billing(db, task)
        handled += 1
    return handled


def ai_feature_label(task_type: str) -> str:
    labels = {
        "generate_resume": "AI 简历生成",
        "import_resume": "导入简历",
        "ai_chat": "AI 对话",
        "resume_score": "简历诊断",
        "jd_optimize": "JD 优化",
        "resume_translate": "简历翻译",
        "section_optimize": "AI 润色",
        "redeem": "兑换码充值",
        "admin_adjust": "管理员调整",
        "admin_grant_all": "全员发放",
        "admin_grant_all_revoke": "全员发放撤回",
        "signup_gift": "注册赠送",
    }
    return labels.get(task_type, task_type)


def ai_metadata(task_type: str, payload: Any, model_name: str, model_config_id: int | None = None) -> dict[str, Any]:
    data = payload.model_dump()
    metadata: dict[str, Any] = {"model": model_name}
    if model_config_id:
        metadata["model_config_id"] = model_config_id
    for key in ("section_type", "section_title", "target_position", "optimize_style", "current_language", "target_language"):
        if data.get(key):
            metadata[key] = data[key]
    if data.get("job_description"):
        metadata["job_description_length"] = len(data["job_description"])
    if task_type == "generate_resume":
        metadata["style"] = data.get("style", "")
    metadata["request_input_tokens"] = estimate_tokens({"task_type": task_type, "payload": data, "model": model_name})
    return metadata


def user_visible_task_model_name(task: AiTask | None) -> str | None:
    if not task or task.task_type != "ai_chat":
        return None
    input_data = task.input_data or {}
    return str(input_data.get("model_name") or "AI 对话模型")


def ai_task_data(task: AiTask, resume_title: str | None = None) -> dict[str, Any]:
    input_data = dict(task.input_data or {})
    input_data["token_usage"] = normalize_token_usage(input_data, task.tokens_used or 0)
    input_data.pop("model", None)
    input_data.pop("model_config_id", None)
    input_data.pop("billing_override", None)
    return {
        "id": task.id,
        "resume_id": task.resume_id,
        "resume_title": resume_title,
        "task_type": task.task_type,
        "task_label": ai_feature_label(task.task_type),
        "status": task.status,
        "model_name": user_visible_task_model_name(task),
        "points_used": point_number(task.points_used),
        "tokens_used": task.tokens_used,
        "input_data": input_data,
        "output_data": task.output_data or {},
        "error_message": task.error_message,
        "create_time": task.create_time,
        "update_time": task.update_time,
    }


def create_feature_task(
    db: Session,
    user: User,
    task_type: str,
    payload: Any,
    resume_id: int | None = None,
    *,
    config: Any = None,
    create_fn: Callable[..., AiTask] = create_ai_task,
    finish_fn: Callable[..., Any] = finish_ai_task,
) -> AiTask:
    """校验功能/模型/积分并创建任务；非对话类任务同步预扣积分，扣减失败立即标 failed。"""
    if task_type not in ACTIVE_AI_FEATURE_TYPES:
        raise AppException("该 AI 功能已停用", 400)
    if config is None:
        is_admin = getattr(user, "role", "") == "admin"
        requested_model_id = getattr(payload, "model_config_id", None) if task_type == "ai_chat" else None
        config = (
            get_ai_config_by_id(db, int(requested_model_id), require_chat_selectable=not is_admin)
            if requested_model_id
            else get_default_chat_ai_config(db) if task_type == "ai_chat" else get_active_ai_config(db)
        )
    metadata = ai_metadata(task_type, payload, config.model_ref or config.name, config.id)
    metadata["model_name"] = config.name
    if task_type == "ai_chat":
        metadata["supports_multimodal"] = get_catalog_capabilities_sync().get(
            config.model_ref or "", {}
        ).get("multimodal")
        metadata["billing_override"] = config.chat_billing_override()
    request_tokens = int(metadata.get("request_input_tokens") or 0)
    charge_on_finish = task_type == "ai_chat"
    precheck_flow_points(
        db,
        user,
        task_type,
        input_tokens=0 if charge_on_finish else request_tokens,
        pricing_override=metadata.get("billing_override") if charge_on_finish else None,
    )
    task = create_fn(
        db,
        user.id,
        task_type,
        resume_id=resume_id if resume_id is not None else getattr(payload, "resume_id", None),
        input_data=metadata,
        model_name=config.model_ref or config.name,
    )
    if not charge_on_finish:
        try:
            consume_flow_points(
                db,
                user,
                task_type,
                task=task,
                tokens_used=request_tokens,
                input_tokens=request_tokens,
                description=f"{ai_feature_label(task_type)}调用扣减",
            )
        except Exception as exc:
            # 预扣失败（如并发余额不足 402）时立即把刚建的任务标 failed，避免遗留 15 分钟孤儿 pending。
            db.rollback()
            refreshed = db.get(AiTask, task.id)
            if refreshed is not None:
                finish_fn(db, refreshed, "failed", error_message=str(exc)[:4000])
            raise
    return task


def record_agent_trace(db: Session, payload: AiServiceTraceRequest) -> int:
    """按 trace_id 幂等写入 Agent L1 轨迹，跨用户覆盖直接拒绝，返回有效事件数。"""
    from app.models.ai_trace import AiAgentTrace

    events = [event for event in payload.events if isinstance(event, dict)]
    model_name = payload.model[:120] if isinstance(payload.model, str) and payload.model else None
    values = {
        "turn_id": payload.turn_id,
        "session_id": payload.session_id,
        "user_id": payload.user_id,
        "resume_id": payload.resume_id,
        "outcome": payload.outcome,
        "model": model_name,
        "prompt_versions": payload.prompt_versions or None,
        "events": events,
        "event_count": len(events),
    }

    def _apply_existing(row: AiAgentTrace) -> None:
        existing_uid = getattr(row, "user_id", None)
        if existing_uid is not None and payload.user_id is not None and int(existing_uid) != int(payload.user_id):
            raise AppException("越权：轨迹不属于当前用户", 403)
        for key, value in values.items():
            setattr(row, key, value)
        db.add(row)

    existing = db.scalar(select(AiAgentTrace).where(AiAgentTrace.trace_id == payload.trace_id))
    if existing:
        _apply_existing(existing)
        db.commit()
        return len(events)

    db.add(AiAgentTrace(trace_id=payload.trace_id, **values))
    try:
        db.commit()
    except IntegrityError:
        # 并发重试同一 trace_id 时回滚后按幂等覆盖更新，同时复核归属。
        db.rollback()
        existing = db.scalar(select(AiAgentTrace).where(AiAgentTrace.trace_id == payload.trace_id))
        if existing is None:
            raise
        _apply_existing(existing)
        db.commit()
    return len(events)
