"""AI 路由共享流式与分页辅助函数。"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.exceptions import AppException
from app.services.ai_chat_service import stream_ai_service_chat

logger = logging.getLogger(__name__)


def _pkg_attr(name: str, default: Any) -> Any:
    """兼容单测通过 ``app.api.ai.<name>`` 打桩的钩子解析。"""
    pkg = sys.modules.get("app.api.ai")
    return getattr(pkg, name, default) if pkg is not None else default


async def _close_async_iter(events: Any) -> None:
    """显式关闭上游异步生成器，确保客户端断连或早退时释放 httpx 连接。"""
    aclose = getattr(events, "aclose", None)
    if callable(aclose):
        await aclose()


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
        finally:
            await _close_async_iter(events)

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


def page_data(items: list[dict[str, Any]], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"items": items, "total": total, "page": page, "page_size": page_size}
