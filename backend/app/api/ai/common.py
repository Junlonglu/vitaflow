from __future__ import annotations

import hmac
import json
import logging
import sys
from collections.abc import Callable
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core import service_ticket
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException
from app.core.service_ticket import TicketError, TurnTicket, verify_ticket
from app.models.ai_task import AiTask
from app.models.user import User
from app.services.ai.token_usage import build_token_usage, normalize_token_usage
from app.services.ai_chat_service import stream_ai_service_chat
from app.services.ai_config_service import (
    get_active_ai_config,
    get_ai_config_by_id,
    get_catalog_capabilities_sync,
    get_default_chat_ai_config,
)
from app.services.ai_service_client import ai_service_task_events
from app.services.ai_task_service import (
    ai_task_usage_payload,
    create_ai_task,
    finish_ai_task,
)
from app.services.flow_points_service import (
    ACTIVE_AI_FEATURE_TYPES,
    consume_flow_points,
    estimate_tokens,
    point_number,
    precheck_flow_points,
)
from app.services.resume_normalization import normalize_resume_data

logger = logging.getLogger(__name__)

# 对话回合的 feature 取值（与 ai-service 的 skill id 对齐，chat 为自由对话；
# optimize / generate 是旧命令的遗产值，仅用于历史记录查询）。
AI_CHAT_FEATURES = frozenset(
    {"polish", "translate", "optimize", "generate", "greeting", "diagnose", "match", "rewrite", "chat"}
)


def _pkg_attr(name: str, default: Any) -> Any:
    """兼容单测通过 ``app.api.ai.<name>`` 打桩的钩子解析。"""
    pkg = sys.modules.get("app.api.ai")
    return getattr(pkg, name, default) if pkg is not None else default


def require_ai_service_token(request: Request) -> None:
    supplied = request.headers.get("x-ai-service-token") or ""
    expected = _pkg_attr("settings", settings).ai_service_token
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise AppException("未授权：需要有效的服务令牌", 401)


async def _claimed_scope(request: Request) -> tuple[int | None, int | None]:
    """从请求里取出 Node 声称的身份。

    GET 回调取 query；POST/PUT/PATCH 回调**必须以 JSON body 为准**（FastAPI 路由参数
    来自 body），绝不能因为 URL 附带了 query ``?user_id=...`` 就跳过 body 解析，
    否则可借 query/body 参数走私绕过票据作用域校验。若 query 与 body 同时出现且
    值不一致，直接拒绝。
    """

    def _int(value: object) -> int | None:
        if value is None or isinstance(value, bool):
            return None
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    query_user = _int(request.query_params.get("user_id"))
    query_resume = _int(request.query_params.get("resume_id"))
    if request.method not in {"POST", "PUT", "PATCH"}:
        return query_user, query_resume

    body_user: int | None = None
    body_resume: int | None = None
    body = await request.body()
    if body:
        try:
            parsed = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            parsed = None
        if isinstance(parsed, dict):
            body_user = _int(parsed.get("user_id"))
            body_resume = _int(parsed.get("resume_id"))

    if query_user is not None and body_user is not None and query_user != body_user:
        raise AppException("越权：请求参数与消息体中的 user_id 不一致", 403)
    if query_resume is not None and body_resume is not None and query_resume != body_resume:
        raise AppException("越权：请求参数与消息体中的 resume_id 不一致", 403)

    return (
        body_user if body_user is not None else query_user,
        body_resume if body_resume is not None else query_resume,
    )


def _verify_service_ticket(request: Request) -> TurnTicket:
    """校验服务令牌与票据本身；不做作用域比对（调用方知道自己的身份）。"""
    require_ai_service_token(request)
    try:
        return verify_ticket(request.headers.get(service_ticket.TICKET_HEADER) or "")
    except TicketError as exc:
        logger.warning("回合票据被拒（%s %s）：%s", request.method, request.url.path, exc.reason)
        raise AppException("未授权：回合票据缺失或已失效", 401)


def guard_turn_scope(
    ticket: TurnTicket,
    *,
    user_id: int | None,
    resume_id: int | None = None,
    turn_id: int | None = None,
    require_turn_id: bool = False,
    request: Request | None = None,
) -> None:
    """票据作用域与请求体不一致就 403。"""
    problem = ticket.scope_problems(
        user_id=user_id,
        resume_id=resume_id,
        turn_id=turn_id,
        require_turn_id=require_turn_id,
    )
    if problem:
        # 403 而不是 401：令牌和票据本身都有效，是「拿 A 的票据办 B 的事」。
        logger.warning(
            "回合票据越权（%s %s）：%s",
            request.method if request is not None else "-",
            request.url.path if request is not None else "-",
            problem,
        )
        raise AppException(f"越权：{problem}", 403)


async def require_turn_ticket(request: Request) -> TurnTicket:
    """服务令牌 + 回合票据双证（依赖形式，供工具回调端点用）。"""
    ticket = _verify_service_ticket(request)
    user_id, resume_id = await _claimed_scope(request)
    guard_turn_scope(ticket, user_id=user_id, resume_id=resume_id, request=request)
    return ticket


def ai_payload(payload: Any) -> dict[str, Any]:
    return payload.model_dump(exclude={"resume_id"})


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


def new_task(db: Session, user: User, task_type: str, payload: Any, resume_id: int | None = None):
    if task_type not in ACTIVE_AI_FEATURE_TYPES:
        raise AppException("该 AI 功能已停用", 400)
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
    create_fn = _pkg_attr("create_ai_task", create_ai_task)
    finish_fn = _pkg_attr("finish_ai_task", finish_ai_task)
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


def user_visible_task_model_name(task: AiTask | None) -> str | None:
    if not task or task.task_type != "ai_chat":
        return None
    input_data = task.input_data or {}
    return str(input_data.get("model_name") or "AI 对话模型")


def _ndjson_stream_response(iterator) -> StreamingResponse:
    return StreamingResponse(
        iterator,
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


def _format_ndjson_stream_error(
    exc: Exception,
    *,
    context: str,
    fallback_message: str = "AI 处理失败，请稍后重试",
) -> str:
    """将流式生成器内抛出的异常编码为 NDJSON error 行；非调试模式不回显底层异常细节。"""
    if isinstance(exc, AppException):
        return json.dumps({"type": "error", "message": exc.message, "code": exc.code}, ensure_ascii=False) + "\n"
    logger.exception("AI 流式响应失败（%s）", context)
    if _pkg_attr("settings", settings).debug_enabled:
        detail = str(exc).strip()
        if detail:
            prefix = fallback_message.removesuffix("，请稍后重试")
            return json.dumps({"type": "error", "message": f"{prefix}：{detail}"}, ensure_ascii=False) + "\n"
    return json.dumps({"type": "error", "message": fallback_message}, ensure_ascii=False) + "\n"


def _relay_ndjson_events(
    events,
    *,
    context: str,
    fallback_message: str = "AI 对话处理失败，请稍后重试",
) -> StreamingResponse:
    async def iterator():
        try:
            async for event in events:
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as exc:  # defensive: never let a relay failure surface as a raw 500
            yield _format_ndjson_stream_error(exc, context=context, fallback_message=fallback_message)

    return _ndjson_stream_response(iterator())


def _ai_service_stream_response(
    user_id: int,
    resume_id: int,
    content: str,
    attachments: list[dict[str, Any]] | None = None,
    model_config_id: int | None = None,
    session_id: int | None = None,
    user_model_id: int | None = None,
) -> StreamingResponse:
    """代理对话回合到 AI 服务，只传原始 ID，避免将请求级 ORM 实例带入长流。"""
    events = stream_ai_service_chat(
        user_id, resume_id, content, attachments, model_config_id, session_id, user_model_id
    )
    return _relay_ndjson_events(
        events,
        context=f"chat:user={user_id}:resume={resume_id}",
        fallback_message="AI 对话处理失败，请稍后重试",
    )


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
    task_events_fn = _pkg_attr("ai_service_task_events", ai_service_task_events)
    finish_fn = _pkg_attr("finish_ai_task", finish_ai_task)
    normalize_fn = _pkg_attr("normalize_resume_data", normalize_resume_data)
    events = task_events_fn(task_type, input_payload, model_ref=model_ref)

    async def iterator():
        db = db_factory()
        try:
            task = db.get(AiTask, task_id)
        except Exception:
            db.close()
            raise
        if task is None:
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
                if not finished:
                    finish_fn(db, task, "failed", error_message="前端连接已断开，AI 流式响应未完成")
            except Exception:
                # 收尾失败不能掩盖原异常，但要留痕：否则任务会永远停在 pending。
                logger.warning("AI 任务收尾失败 task_id=%s", task_id, exc_info=True)
            finally:
                db.close()

    return _ndjson_stream_response(iterator())


def page_data(items: list[dict[str, Any]], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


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
