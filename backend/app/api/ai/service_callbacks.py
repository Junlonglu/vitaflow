from __future__ import annotations

from copy import deepcopy
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.ai.common import _pkg_attr
from app.api.ai.service_auth import (
    AI_CHAT_FEATURES,
    _verify_service_ticket,
    guard_turn_scope,
    require_turn_ticket,
)
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import success
from app.core.service_ticket import TurnTicket
from app.models.ai_task import AiTask
from app.models.user import User
from app.schemas.ai import (
    AiServiceTraceRequest,
    AiServiceUsageEntry,
    AiServiceUsageRequest,
    SearchEvidenceRequest,
    UpdateResumeRequest,
)
from app.schemas.info_fragment import ServiceProposeFragmentsRequest
from app.services import info_fragment_service
from app.services.ai.token_usage import build_token_usage
from app.services.ai_chat_service import (
    known_basics_for_user,
    library_evidence_for_user,
    list_chat_messages,
    tool_issue_category,
    validate_propose_change,
)
from app.services.ai_config_service import get_ai_config_by_model_ref
from app.services.ai_task_service import (
    BILLING_BILLED,
    create_ai_task,
    finish_ai_task,
    record_agent_trace,
    turn_tasks,
)
from app.services.flow_points_service import point_number
from app.services.info_fragment_service import (
    import_fragments as import_info_fragments,
    search_for_agent,
    validate_proposals,
)
from app.services.resume_service import get_resume
from app.services.search_evidence_service import get_recent_search_evidence, store_search_evidence

router = APIRouter()


@router.post("/service/tool/update-resume")
def service_update_resume(
    payload: UpdateResumeRequest,
    request: Request,
    db: Session = Depends(get_db),
    ticket: TurnTicket = Depends(require_turn_ticket),
):
    """Agent 的唯一写入端点：信息库导入 + 模块改动，一次合并、一次校验。"""
    guard_turn_scope(ticket, user_id=payload.user_id, resume_id=payload.resume_id, request=request)
    get_resume_fn = _pkg_attr("get_resume", get_resume)
    import_fragments_fn = _pkg_attr("import_info_fragments", import_info_fragments)
    list_messages_fn = _pkg_attr("list_chat_messages", list_chat_messages)
    search_evidence_fn = _pkg_attr("get_recent_search_evidence", get_recent_search_evidence)

    resume = get_resume_fn(db, payload.user_id, payload.resume_id)
    if payload.session_id is None:
        # 不回落「最近活跃会话」：两个标签页交叉提问时，回落会把别人的上下文
        # 当成这一轮的历史喂给数值守卫，误拦/误放都无从复现（RF-014）。
        raise AppException("工具回调缺少 session_id，无法确定本轮对话上下文", 400)
    data: dict[str, Any] = deepcopy(payload.base_resume_data or resume.resume_data or {})
    labels: list[str] = []

    if payload.from_library:
        data, added, _rows = import_fragments_fn(
            db, payload.user_id, resume, payload.from_library, base_data=data
        )
        labels.extend(f"导入信息库：{label}" for label in added)

    if payload.updates:
        chat_rows = list_messages_fn(
            db, payload.user_id, payload.resume_id, limit=40, session_id=payload.session_id
        )
        history = [{"role": item.role, "content": item.content} for item in chat_rows]
        latest_user = next((item for item in reversed(chat_rows) if getattr(item, "role", None) == "user"), None)
        user_message = (getattr(latest_user, "content", None) or "") if latest_user is not None else ""
        turn_attachments = [
            a.model_dump() if hasattr(a, "model_dump") else a
            for a in (getattr(latest_user, "attachments", None) or [])
        ]
        merged, suggestions, issue = validate_propose_change(
            data,
            payload.updates,
            history,
            user_message,
            search_evidence=search_evidence_fn(payload.user_id, payload.resume_id),
            known_basics=known_basics_for_user(db, payload.user_id),
            attachments=turn_attachments,
            library_evidence=library_evidence_for_user(db, payload.user_id),
        )
        if issue:
            return success({"ok": False, "category": tool_issue_category(issue), "retryable": False, "reason": issue})
        data = merged or data
        labels.extend(suggestions)

    if not labels:
        return success(
            {
                "ok": False,
                "category": "business",
                "retryable": False,
                "reason": "这次改动没有产生实际内容变化，请检查要改的条目或字段。",
            }
        )
    return success({"ok": True, "optimized_resume_data": data, "suggestions": labels})


@router.post("/service/tool/search-evidence")
def service_search_evidence(
    payload: SearchEvidenceRequest,
    request: Request,
    ticket: TurnTicket = Depends(require_turn_ticket),
):
    """记录 web_search 结果作为本轮数值防幻觉守卫的外部证据（仅内存 TTL）。"""
    guard_turn_scope(ticket, user_id=payload.user_id, resume_id=payload.resume_id, request=request)
    stored = store_search_evidence(
        payload.user_id,
        payload.resume_id,
        payload.query,
        [item.model_dump() for item in payload.results],
    )
    return success({"ok": True, "stored": stored})


def _fragment_card(row) -> dict[str, Any]:
    """给模型的精简卡片：够判断相关性就够了，不塞整份 payload 撑上下文。"""
    return {
        "id": row.id,
        "kind": row.kind,
        "kind_label": info_fragment_service.fragment_kind_label(row.kind),
        "title": row.title,
        "summary": row.summary,
        "tags": row.tags or [],
        "payload": row.payload or {},
        "usage_count": row.usage_count or 0,
        # 默认个人信息：模型要「用我的信息」时优先这条，不必再问用户。
        "is_default": bool(row.is_default),
    }


@router.get("/service/tool/info-fragments/search")
def service_search_info_fragments(
    user_id: int,
    request: Request,
    query: str = "",
    kinds: str = "",
    limit: int = 8,
    db: Session = Depends(get_db),
    ticket: TurnTicket = Depends(require_turn_ticket),
):
    """内部工具回调：检索用户的原子信息库（只读）。"""
    guard_turn_scope(ticket, user_id=user_id, request=request)
    kind_list = [item.strip() for item in str(kinds or "").split(",") if item.strip()]
    rows = search_for_agent(db, user_id, query, kind_list, limit)
    return success({"ok": True, "items": [_fragment_card(row) for row in rows], "total": len(rows)})


@router.post("/service/tool/info-fragments/propose")
def service_propose_info_fragments(
    payload: ServiceProposeFragmentsRequest,
    request: Request,
    db: Session = Depends(get_db),
    ticket: TurnTicket = Depends(require_turn_ticket),
):
    """内部工具回调：校验 Agent 从对话里整理出的信息条目。"""
    guard_turn_scope(ticket, user_id=payload.user_id, resume_id=payload.resume_id, request=request)
    proposals = [item.model_dump() for item in payload.fragments]
    pending, issues = validate_proposals(db, payload.user_id, proposals)
    if not pending:
        reason = "；".join(issues) or "没有可保存的信息"
        return success({"ok": False, "reason": reason, "category": "validation", "retryable": False})
    return success(
        {
            "ok": True,
            "pending_info_fragments": pending,
            "suggestions": [f"{item['kind_label']}：{item['title']}" for item in pending],
            "issues": issues,
        }
    )


def _usage_entry_payload(task: AiTask) -> dict[str, Any]:
    """把已落库的任务行还原成上报响应里的一条（重放路径用）。"""
    data = task.input_data or {}
    billing_mode = data.get("billing_mode") or "platform"
    task_billing_status = getattr(task, "billing_status", BILLING_BILLED)
    return {
        "pi_model_ref": data.get("model"),
        "mapped": bool(data.get("mapped")),
        "model_config_id": data.get("model_config_id"),
        "points_used": point_number(task.points_used),
        "tokens_used": int(task.tokens_used or 0),
        "requests": int(data.get("requests") or 1),
        "billed": billing_mode == "platform" and task_billing_status == BILLING_BILLED,
        "billing_mode": billing_mode,
        "replayed": True,
    }


def _replay_turn_usage(db: Session, turn_id: int, user_id: int) -> list[dict[str, Any]] | None:
    """这一回合已经结算过就返回既有结果；没结算过返回 None。"""
    tasks = turn_tasks(db, turn_id)
    if not tasks:
        return None
    if {task.user_id for task in tasks} != {user_id}:
        raise AppException("回合不属于该用户", 409)
    return [_usage_entry_payload(task) for task in tasks if (task.input_data or {}).get("model")]


def _record_failed_turn_usage(
    db: Session,
    user: User,
    payload: AiServiceUsageRequest,
    *,
    feature: str | None,
    tool_quality: list[dict[str, Any]],
    turn_timing: dict[str, Any] | None,
) -> dict[str, Any]:
    """失败回合不计费，只落一条 failed 任务行（遇并发冲突则按重放返回）。"""
    create_fn = _pkg_attr("create_ai_task", create_ai_task)
    finish_fn = _pkg_attr("finish_ai_task", finish_ai_task)
    turn_input: dict[str, Any] = {}
    if payload.tool_calls:
        turn_input["tool_calls"] = payload.tool_calls
    if tool_quality:
        turn_input["tool_quality"] = tool_quality
    if turn_timing:
        turn_input["turn_timing"] = turn_timing
    try:
        task = create_fn(
            db,
            user.id,
            "ai_chat",
            resume_id=payload.resume_id,
            input_data=turn_input or None,
            model_name=None,
            feature=feature,
            turn_id=payload.turn_id,
        )
    except IntegrityError:
        db.rollback()
        replayed = _replay_turn_usage(db, payload.turn_id, user.id) if payload.turn_id else None
        if replayed is None:
            raise AppException("回合计费冲突，请重试", 409) from None
        return {"entries": replayed, "replayed": True}
    finish_fn(db, task, "failed", error_message=(payload.error_message or "AI 回合失败")[:4000])
    return {"entries": []}


def _settle_usage_slot(
    db: Session,
    user: User,
    payload: AiServiceUsageRequest,
    *,
    slot: int,
    item: AiServiceUsageEntry,
    feature: str | None,
    tool_quality: list[dict[str, Any]],
    turn_timing: dict[str, Any] | None,
    attach_turn_meta: bool,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """结算单个模型槽位。返回 ``(entry, replay_payload)``；并发冲突时返回后者。"""
    get_config_fn = _pkg_attr("get_ai_config_by_model_ref", get_ai_config_by_model_ref)
    create_fn = _pkg_attr("create_ai_task", create_ai_task)
    finish_fn = _pkg_attr("finish_ai_task", finish_ai_task)

    ref = f"{item.provider.strip()}/{item.model.strip()}"
    # 用户自带模型（BYOK）：仍记一条 AI 记录用于成功率/功能统计，但不消耗平台 Flow Points。
    billing_mode = "byok" if item.provider.strip().startswith("byok-") else "platform"
    config = get_config_fn(db, ref)
    # 路由组：成员模型可能没有单独的配置映射，此时按请求原始引用（组）的配置结算。
    if config is None and payload.requested_ref:
        config = get_config_fn(db, payload.requested_ref.strip())
    token_usage = build_token_usage(item.input_tokens, item.output_tokens, estimated=False)
    display_model_name = (
        config.name
        if config
        else (f"自带 · {item.model.strip()}" if billing_mode == "byok" else ref)
    )[:120]
    input_data: dict[str, Any] = {
        "model": ref,
        "model_name": display_model_name,
        "pi_model_ref": ref,
        "token_usage": token_usage,
        "billing_override": config.chat_billing_override() if config else None,
        "billing_mode": billing_mode,
        # 供重放路径还原与首次结算一致的响应。
        "mapped": config is not None,
        "model_config_id": config.id if config else None,
        "requests": item.requests,
    }
    if payload.tool_calls:
        input_data["tool_calls"] = payload.tool_calls
    if tool_quality and attach_turn_meta:
        input_data["tool_quality"] = tool_quality
    if turn_timing and attach_turn_meta:
        input_data["turn_timing"] = turn_timing
    try:
        task = create_fn(
            db,
            user.id,
            "ai_chat",
            resume_id=payload.resume_id,
            input_data=input_data,
            model_name=input_data["model_name"],
            feature=feature,
            turn_id=payload.turn_id,
            turn_slot=slot,
        )
    except IntegrityError:
        db.rollback()
        replayed = _replay_turn_usage(db, payload.turn_id, user.id) if payload.turn_id else None
        if replayed is None:
            raise AppException("回合计费冲突，请重试", 409) from None
        return None, {"entries": replayed, "replayed": True}
    try:
        finish_fn(
            db,
            task,
            "success",
            output_data={"source": "ai_service_usage"},
            token_usage=token_usage,
            settle=billing_mode == "platform",
        )
        if billing_mode == "byok":
            task.points_used = 0
            db.add(task)
            db.commit()
    except AppException as exc:
        finish_fn(db, task, "failed", error_message=exc.message)
        return {
            "pi_model_ref": ref,
            "mapped": config is not None,
            "model_config_id": config.id if config else None,
            "points_used": point_number(task.points_used),
            "tokens_used": int(task.tokens_used or 0),
            "requests": item.requests,
            "billed": False,
            "error": exc.message,
        }, None
    refreshed_task = db.get(AiTask, task.id) if isinstance(task, AiTask) else task
    if not isinstance(refreshed_task, AiTask):
        refreshed_task = task
    task_billing_status = getattr(refreshed_task, "billing_status", BILLING_BILLED)
    return {
        "pi_model_ref": ref,
        "mapped": config is not None,
        "model_config_id": config.id if config else None,
        "points_used": point_number(refreshed_task.points_used),
        "tokens_used": int(refreshed_task.tokens_used or 0),
        "requests": item.requests,
        "billed": billing_mode == "platform" and task_billing_status == BILLING_BILLED,
        "billing_mode": billing_mode,
    }, None


@router.post("/service/usage")
def report_ai_service_usage(
    payload: AiServiceUsageRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """按模型粒度结算对话回合 Flow Points；未映射 ref 按默认 ai_chat 规则兜底，失败回合不计费。"""
    guard_turn_scope(
        _verify_service_ticket(request),
        user_id=payload.user_id,
        resume_id=payload.resume_id,
        turn_id=payload.turn_id,
        require_turn_id=True,
        request=request,
    )
    user = db.get(User, payload.user_id)
    if not user:
        raise AppException("用户不存在", 404)

    feature = payload.feature if payload.feature in AI_CHAT_FEATURES else None
    tool_quality = [step.model_dump(exclude_none=True) for step in payload.tool_quality]
    turn_timing = payload.turn_timing.model_dump(exclude_none=True) if payload.turn_timing else None

    # 按槽位幂等：若本回合所有槽位均已落库（或已记失败行），原样返回重放结果；
    # 若多模型回合上次仅落库了前几个槽位，重试时跳过已存在的槽位、补齐剩余槽位。
    existing_by_slot: dict[int, AiTask] = {}
    if payload.turn_id:
        existing_tasks = turn_tasks(db, payload.turn_id)
        if existing_tasks:
            if {task.user_id for task in existing_tasks} != {user.id}:
                raise AppException("回合不属于该用户", 409)
            if payload.status == "failed" or len(existing_tasks) >= len(payload.usage):
                replayed = [_usage_entry_payload(task) for task in existing_tasks if (task.input_data or {}).get("model")]
                return success({"entries": replayed, "replayed": True})
            existing_by_slot = {int(task.turn_slot or 0): task for task in existing_tasks}

    if payload.status == "failed":
        return success(
            _record_failed_turn_usage(
                db, user, payload, feature=feature, tool_quality=tool_quality, turn_timing=turn_timing
            )
        )

    entries: list[dict[str, Any]] = []
    for slot, item in enumerate(payload.usage):
        if slot in existing_by_slot:
            entries.append(_usage_entry_payload(existing_by_slot[slot]))
            continue
        entry, replay_payload = _settle_usage_slot(
            db,
            user,
            payload,
            slot=slot,
            item=item,
            feature=feature,
            tool_quality=tool_quality,
            turn_timing=turn_timing,
            attach_turn_meta=not entries,
        )
        if replay_payload is not None:
            return success(replay_payload)
        if entry is not None:
            entries.append(entry)
    return success({"entries": entries})


@router.post("/service/trace")
def report_agent_trace(
    payload: AiServiceTraceRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Persist one agent turn's L1 trajectory (docs/ai/ai-trajectory.md, P0)."""
    guard_turn_scope(
        _verify_service_ticket(request),
        user_id=payload.user_id,
        resume_id=payload.resume_id,
        turn_id=payload.turn_id,
        require_turn_id=True,
        request=request,
    )
    event_count = record_agent_trace(db, payload)
    return success({"trace_id": payload.trace_id, "event_count": event_count})
