from __future__ import annotations

import re
from typing import Any

from app.models.ai_chat import AiChatMessage
from app.schemas.ai_chat import AiChatMessageOut
from app.services.resume_normalization import strip_thinking_text
from app.services.storage.storage_service import sign_private_url

# 待确认提案的状态机：pending → applying → applied / rejected。
# superseded 表示「被更新的方案取代，永远不能再应用」；stale 表示应用过程中
# 进程消失了、无法确认是否已写入，只能人工看。前端只对 pending 渲染按钮。
ACTION_NONE = "none"
ACTION_PENDING = "pending"
ACTION_APPLYING = "applying"
ACTION_APPLIED = "applied"
ACTION_REJECTED = "rejected"
ACTION_SUPERSEDED = "superseded"
ACTION_STALE = "stale"
ACTION_TERMINAL = frozenset({ACTION_NONE, ACTION_APPLIED, ACTION_REJECTED, ACTION_SUPERSEDED, ACTION_STALE})

SECTION_LABELS = {
    "basics": "基本信息",
    "summary": "个人简介",
    "education": "教育经历",
    "skills": "专业技能",
    "work": "实习/工作经历",
    "projects": "项目经历",
    "awards": "荣誉奖项",
}


def _attachment_data(attachment: Any) -> dict[str, Any]:
    if hasattr(attachment, "model_dump"):
        return attachment.model_dump()
    if isinstance(attachment, dict):
        return attachment
    return {}


def _attachment_field(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, key, None)


def _is_image_attachment(item: Any) -> bool:
    """判断附件是否为有效图片（同时兼容 dict 与 AiChatAttachment 模型对象）。"""
    if item is None:
        return False
    url = _attachment_field(item, "url")
    object_name = _attachment_field(item, "object_name")
    has_ref = bool(
        (isinstance(url, str) and url.strip())
        or (isinstance(object_name, str) and object_name.strip())
    )
    if not has_ref:
        return False
    content_type = str(_attachment_field(item, "content_type") or "").strip().lower()
    kind = str(_attachment_field(item, "kind") or "").strip().lower()
    if content_type:
        return content_type == "image" or content_type.startswith("image/")
    return kind == "image"


def _signed_attachments(items: list[Any] | None) -> list[dict[str, Any]]:
    """返回给前端前给私有附件补短签名（落库不带签名，读消息现签）。"""
    signed: list[dict[str, Any]] = []
    for raw in items or []:
        item = dict(_attachment_data(raw))
        object_name = item.get("object_name")
        if isinstance(object_name, str) and object_name:
            item["url"] = sign_private_url(str(item.get("url") or ""), object_name)
        signed.append(item)
    return signed


def _message_out(message: AiChatMessage) -> AiChatMessageOut:
    return AiChatMessageOut.model_validate(
        {
            "id": message.id,
            "role": message.role,
            "content": strip_thinking_text(message.content or "") if message.role == "assistant" else message.content,
            "attachments": _signed_attachments(message.attachments),
            "suggestions": message.suggestions or [],
            "optimized_resume_data": message.optimized_resume_data,
            "pending_info_fragments": getattr(message, "pending_info_fragments", None),
            "tool_trace": message.tool_trace,
            "timing": message.timing,
            "pending_questions": message.pending_questions,
            "action_status": message.action_status or "none",
            "create_time": message.create_time,
        }
    )


def _clip_text(value: Any, limit: int = 600) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text if len(text) <= limit else text[:limit] + "..."
