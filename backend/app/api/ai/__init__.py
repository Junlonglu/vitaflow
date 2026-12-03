"""AI 路由聚合包，按职责拆分为记录/积分、对话会话、内部回调与回调鉴权。

``app.main`` 仍以 ``from app.api import ai`` 注册 ``ai.router``；本文件仅保留对外与单测
实际使用的符号导出，子模块通过 ``_pkg_attr`` 解析可打桩钩子以保持单测兼容。
"""

from fastapi import APIRouter

from app.api.ai import chat, records, service_callbacks
from app.api.ai.common import _format_ndjson_stream_error
from app.api.ai.records import _ai_service_task_stream_response, my_ai_records
from app.api.ai.service_auth import _claimed_scope, guard_turn_scope, require_turn_ticket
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
    "require_turn_ticket",
    "guard_turn_scope",
    "_claimed_scope",
    "_format_ndjson_stream_error",
    "_ai_service_task_stream_response",
]
