"""ai-service 内部回调鉴权：服务令牌 + 回合票据双证与作用域守卫。"""

from __future__ import annotations

import hmac
import json
import logging

from fastapi import Request

from app.api.ai.common import _pkg_attr
from app.core import service_ticket
from app.core.config import settings
from app.core.exceptions import AppException
from app.core.service_ticket import TicketError, TurnTicket, verify_ticket

logger = logging.getLogger(__name__)

# 对话回合的 feature 取值（与 ai-service 的 skill id 对齐，chat 为自由对话；
# optimize / generate 是旧命令的遗产值，仅用于历史记录查询）。
AI_CHAT_FEATURES = frozenset(
    {"polish", "translate", "optimize", "generate", "greeting", "diagnose", "match", "rewrite", "chat"}
)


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
    值不一致，或携带 bool 等非法类型，直接 403 拒绝。
    """

    def _int(value: object, field_name: str, *, strict_json: bool = False) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool):
            raise AppException(f"越权：非法的 {field_name} 参数类型", 403)
        if strict_json and not isinstance(value, int):
            raise AppException(f"越权：非法的 {field_name} 参数类型", 403)
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise AppException(f"越权：非法的 {field_name} 参数类型", 403) from None

    query_user = _int(request.query_params.get("user_id"), "user_id")
    query_resume = _int(request.query_params.get("resume_id"), "resume_id")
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
            body_user = _int(parsed.get("user_id"), "user_id", strict_json=True)
            body_resume = _int(parsed.get("resume_id"), "resume_id", strict_json=True)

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
