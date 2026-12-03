from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.ai.common import (
    _close_async_iter,
    _format_ndjson_stream_error,
    _ndjson_stream_response,
    _pkg_attr,
    page_data,
)
from app.core.database import SessionLocal, get_db
from app.core.exceptions import AppException
from app.core.request_utils import get_client_ip
from app.core.response import success
from app.core.security import get_current_user
from app.models.ai_config import FlowPointRule, FlowPointTransaction
from app.models.ai_task import AiTask
from app.models.resume import Resume
from app.models.user import User
from app.schemas.ai import FlowPointRedeemRequest, GenerateResumeRequest
from app.services.ai.token_usage import build_token_usage
from app.services.ai_config_service import get_active_ai_config, public_ai_capability
from app.services.ai_service_client import ai_service_task_events
from app.services.ai_task_service import (
    ai_feature_label,
    ai_task_data,
    ai_task_usage_payload,
    create_ai_task,
    create_feature_task,
    finish_ai_task,
    user_visible_task_model_name,
    user_visible_task_clause,
)
from app.services.app_settings_service import get_setting
from app.services.flow_points_service import (
    ACTIVE_AI_FEATURE_TYPES,
    ensure_default_point_rules,
    point_number,
    redeem_flow_points,
)
from app.services.resume_normalization import normalize_resume_data

logger = logging.getLogger(__name__)
router = APIRouter()


def ai_payload(payload: Any) -> dict[str, Any]:
    return payload.model_dump(exclude={"resume_id"})


def _ai_service_task_stream_response(
    task_id: int,
    task_type: str,
    input_payload: dict[str, Any],
    *,
    model_ref: str | None = None,
    normalize_context: dict[str, Any] | None = None,
    db_factory: Callable[[], Session] = SessionLocal,
) -> StreamingResponse:
    """代理一次性 AI 服务任务并在流内完成积分结算与收尾。"""

    async def iterator():
        task_events_fn = _pkg_attr("ai_service_task_events", ai_service_task_events)
        finish_fn = _pkg_attr("finish_ai_task", finish_ai_task)
        normalize_fn = _pkg_attr("normalize_resume_data", normalize_resume_data)
        events = task_events_fn(task_type, input_payload, model_ref=model_ref)
        db = db_factory()
        try:
            task = db.get(AiTask, task_id)
        except Exception:
            await _close_async_iter(events)
            db.close()
            raise
        if task is None:
            await _close_async_iter(events)
            db.close()
            yield json.dumps({"type": "error", "message": "AI 任务不存在或已被删除"}, ensure_ascii=False) + "\n"
            return
        # 释放连接池连接：避免 60-300s 生成流期间长期占用数据库连接。
        db.rollback()
        finished = False
        try:
            async for event in events:
                event_type = event.get("type")
                if event_type == "result":
                    task = db.get(AiTask, task_id) or task
                    result_data = event.get("data") or {}
                    usage_entries = event.get("usage") or []
                    if not isinstance(result_data.get("resume_data"), dict):
                        message = "AI 返回的生成结果缺少 resume_data"
                        finish_fn(db, task, "failed", error_message=message)
                        finished = True
                        yield json.dumps({"type": "error", "message": message}, ensure_ascii=False) + "\n"
                        return
                    result_data["resume_data"] = normalize_fn(result_data["resume_data"], normalize_context or {})
                    token_usage = build_token_usage(
                        sum(int(item.get("input_tokens") or 0) for item in usage_entries),
                        sum(int(item.get("output_tokens") or 0) for item in usage_entries),
                        usage_entries,
                        estimated=False,
                    )
                    finish_fn(
                        db,
                        task,
                        "success",
                        output_data={"stream": True, "result": result_data},
                        token_usage=token_usage,
                    )
                    db.refresh(task)
                    finished = True
                    yield json.dumps(
                        {"type": "result", "data": {**result_data, "usage": ai_task_usage_payload(task)}},
                        ensure_ascii=False,
                    ) + "\n"
                elif event_type == "error":
                    finish_fn(db, task, "failed", error_message=str(event.get("message") or "AI 调用失败"))
                    finished = True
                    yield json.dumps(event, ensure_ascii=False) + "\n"
                else:
                    yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as exc:  # defensive: never let a relay failure surface as a raw 500
            if not finished:
                err_msg = exc.message if isinstance(exc, AppException) else (str(exc) or "AI 调用失败")
                finish_fn(db, task, "failed", error_message=err_msg[:4000])
                finished = True
            yield _format_ndjson_stream_error(
                exc,
                context=f"task:{task_type}:{task_id}",
                fallback_message="AI 处理失败，请稍后重试",
            )
        finally:
            try:
                await _close_async_iter(events)
            finally:
                try:
                    if not finished:
                        finish_fn(db, task, "failed", error_message="前端连接已断开，AI 流式响应未完成")
                except Exception:
                    # 收尾失败不能掩盖原异常，但要留痕：否则任务会永远停在 pending。
                    logger.warning("AI 任务收尾失败 task_id=%s", task_id, exc_info=True)
                finally:
                    db.close()

    return _ndjson_stream_response(iterator())


@router.get("/capability")
async def ai_capability(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return success(await public_ai_capability(db, include_all_chat_models=current_user.role == "admin"))


@router.get("/records")
def my_ai_records(
    page: int = 1,
    page_size: int = 20,
    task_type: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    # 内部任务（摘要压缩）不进用户视图：用户没有发起它，也不该为它付点。
    visibility = user_visible_task_clause()
    query = (
        select(AiTask, Resume.title)
        .outerjoin(Resume, (Resume.id == AiTask.resume_id) & (Resume.user_id == current_user.id))
        .where(AiTask.user_id == current_user.id, visibility)
    )
    count_query = (
        select(func.count()).select_from(AiTask).where(AiTask.user_id == current_user.id, visibility)
    )
    if task_type:
        query = query.where(AiTask.task_type == task_type)
        count_query = count_query.where(AiTask.task_type == task_type)
    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(AiTask.create_time.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return success(page_data([ai_task_data(task, resume_title) for task, resume_title in rows], total, page, page_size))


@router.get("/histories")
def my_ai_histories(
    task_type: str,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if task_type not in {"resume_score", "jd_optimize", "resume_translate"}:
        raise AppException("只支持查看简历诊断、JD 优化和简历翻译历史", 400)
    return my_ai_records(page, page_size, task_type, db, current_user)


@router.get("/flow-points")
def my_flow_points(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_default_point_rules(db)
    spent = db.scalar(
        select(func.coalesce(func.sum(FlowPointTransaction.points_delta), 0))
        .where(FlowPointTransaction.user_id == current_user.id, FlowPointTransaction.points_delta < 0)
    ) or 0
    earned = db.scalar(
        select(func.coalesce(func.sum(FlowPointTransaction.points_delta), 0))
        .where(FlowPointTransaction.user_id == current_user.id, FlowPointTransaction.points_delta > 0)
    ) or 0
    rules = list(
        db.scalars(
            select(FlowPointRule)
            .where(FlowPointRule.feature_type.in_(ACTIVE_AI_FEATURE_TYPES))
            .order_by(FlowPointRule.id.asc())
        )
    )
    return success(
        {
            "balance": point_number(current_user.flow_points),
            "spent": point_number(abs(spent)),
            "earned": point_number(earned),
            "hint": get_setting(db, "ai_records_hint"),
            "rules": [
                {
                    "feature_type": item.feature_type,
                    "display_name": item.display_name,
                    "points_per_call": point_number(item.points_per_call),
                    "points_per_1k_tokens": point_number(item.points_per_1k_tokens),
                    "points_per_million_tokens": point_number(item.points_per_million_tokens),
                    "points_per_million_input_tokens": point_number(item.points_per_million_input_tokens),
                    "points_per_million_output_tokens": point_number(item.points_per_million_output_tokens),
                    "enabled": item.enabled,
                }
                for item in rules
            ],
        }
    )


@router.get("/flow-points/transactions")
def my_flow_point_transactions(
    page: int = 1,
    page_size: int = 20,
    feature_type: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    condition = FlowPointTransaction.user_id == current_user.id
    if feature_type:
        condition = condition & (FlowPointTransaction.feature_type == feature_type)
    total = db.scalar(select(func.count()).select_from(FlowPointTransaction).where(condition)) or 0
    rows = list(
        db.execute(
            select(FlowPointTransaction, AiTask)
            .outerjoin(AiTask, AiTask.id == FlowPointTransaction.task_id)
            .where(condition)
            .order_by(FlowPointTransaction.create_time.desc(), FlowPointTransaction.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    items = [
        {
            "id": item.id,
            "feature_type": item.feature_type,
            "feature_label": ai_feature_label(item.feature_type),
            "points_delta": point_number(item.points_delta),
            "balance_after": point_number(item.balance_after),
            "tokens_used": item.tokens_used,
            "model_name": user_visible_task_model_name(task),
            "description": item.description,
            "create_time": item.create_time,
        }
        for item, task in rows
    ]
    return success(page_data(items, total, page, page_size))


@router.post("/flow-points/redeem")
def redeem_points(
    payload: FlowPointRedeemRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    record = redeem_flow_points(db, current_user, payload.code, get_client_ip(request))
    return success(
        {
            "points": point_number(record.points),
            "balance": point_number(current_user.flow_points),
        },
        "兑换成功",
    )


@router.post("/generate-resume/stream")
def generate_resume_stream_api(
    payload: GenerateResumeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 先解析模型配置再扣点建任务：解析失败时直接报错，且把 config 复用进建任务避免二次查询。
    config = get_active_ai_config(db)
    task = create_feature_task(
        db,
        current_user,
        "generate_resume",
        payload,
        config=config,
        create_fn=_pkg_attr("create_ai_task", create_ai_task),
        finish_fn=_pkg_attr("finish_ai_task", finish_ai_task),
    )
    return _ai_service_task_stream_response(
        task.id,
        "generate_resume",
        ai_payload(payload),
        model_ref=config.model_ref,
        normalize_context=ai_payload(payload),
    )
