"""AI 路由聚合包，按职责拆分为记录/积分、对话会话与内部服务回调。

``app.main`` 仍以 ``from app.api import ai`` 注册 ``ai.router``；本文件保留对外与测试
常用的符号导出，子模块通过 ``_pkg_attr`` 解析可打桩的钩子以保持单测兼容。
"""

from fastapi import APIRouter

from app.api.ai import chat, records, service_callbacks
from app.api.ai.common import (
    AI_CHAT_FEATURES,
    _ai_service_stream_response,
    _ai_service_task_stream_response,
    _claimed_scope,
    _format_ndjson_stream_error,
    _ndjson_stream_response,
    _relay_ndjson_events,
    _verify_service_ticket,
    ai_feature_label,
    ai_metadata,
    ai_payload,
    ai_task_data,
    guard_turn_scope,
    new_task,
    page_data,
    require_ai_service_token,
    require_turn_ticket,
    user_visible_task_model_name,
)
from app.api.ai.records import my_ai_records
from app.core.config import settings
from app.services.ai_chat_service import list_chat_messages
from app.services.ai_config_service import get_ai_config_by_model_ref
from app.services.ai_service_client import ai_service_task_events
from app.services.ai_task_service import create_ai_task, finish_ai_task
from app.services.info_fragment_service import import_fragments as import_info_fragments
from app.services.resume_normalization import normalize_resume_data
from app.services.resume_service import get_resume
from app.services.search_evidence_service import get_recent_search_evidence

router = APIRouter(prefix="/ai", tags=["ai"])

for _module in (records, chat, service_callbacks):
    router.include_router(_module.router)

__all__ = [
    "AI_CHAT_FEATURES",
    "router",
    "settings",
    "get_resume",
    "list_chat_messages",
    "get_recent_search_evidence",
    "import_info_fragments",
    "create_ai_task",
    "finish_ai_task",
    "get_ai_config_by_model_ref",
    "ai_service_task_events",
    "normalize_resume_data",
    "my_ai_records",
    "ai_feature_label",
    "ai_metadata",
    "ai_payload",
    "ai_task_data",
    "new_task",
    "page_data",
    "user_visible_task_model_name",
    "require_ai_service_token",
    "require_turn_ticket",
    "guard_turn_scope",
    "_claimed_scope",
    "_verify_service_ticket",
    "_ndjson_stream_response",
    "_format_ndjson_stream_error",
    "_relay_ndjson_events",
    "_ai_service_stream_response",
    "_ai_service_task_stream_response",
]
