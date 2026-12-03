"""Node AI 服务（pi-agent 旁路）代理客户端。"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import anyio
import httpx

from app.core.config import settings
from app.core.service_ticket import issue_ticket
from app.services.storage.storage_service import read_uploaded_file

logger = logging.getLogger(__name__)


# 附件 content_type 由客户端传入，转发前再按白名单收敛一次。
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _extract_error(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return ""
    try:
        body = json.loads(text)
        return str(body.get("message") or body.get("detail") or text)
    except json.JSONDecodeError:
        return text


def _http_timeout() -> httpx.Timeout:
    # 读超时必须大于 Node 回合总时长（见 core.contracts），否则代理会先于 Node 错误事件断流。
    return httpx.Timeout(
        connect=5,
        read=settings.ai_proxy_read_timeout_ms / 1000,
        write=10,
        pool=5,
    )


async def _attachment_image_blocks(
    attachments: list[dict[str, Any]] | None,
    allowed_object_names: set[str],
) -> list[dict[str, str]]:
    """将已鉴权的上传图片转为 base64 ImageContent 块；异常图片静默跳过，不阻断纯文本回合。"""
    blocks: list[dict[str, str]] = []
    for item in attachments or []:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        content_type = (item.get("content_type") or "").strip().lower()
        object_name = item.get("object_name")
        if not url or content_type not in ALLOWED_IMAGE_TYPES or not object_name:
            continue
        # 附件载荷来自客户端，仅允许读取已校验归属的对象，防止越权读取他人上传文件。
        if object_name not in allowed_object_names:
            continue
        # 存储读取为同步 HTTP，丢进线程池避免阻塞事件循环拉高首字延迟。
        try:
            content, _ = await anyio.to_thread.run_sync(read_uploaded_file, object_name)
        except Exception:
            continue
        blocks.append({"type": "image", "data": base64.b64encode(content).decode("ascii"), "mimeType": content_type})
    return blocks


async def ai_service_chat_events(
    message: str,
    system_prompt: str | None = None,
    context: dict[str, Any] | None = None,
    user_id: int | None = None,
    resume_id: int | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    attachments: list[dict[str, Any]] | None = None,
    model_ref: str | None = None,
    model_override: dict[str, Any] | None = None,
    skills: list[dict[str, str]] | None = None,
    allowed_attachment_names: set[str] | None = None,
    turn_id: int | None = None,
    session_id: int | None = None,
    trigger: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """流式代理 /v1/chat 的 NDJSON 事件。"""
    if not settings.ai_service_token:
        yield {"type": "error", "message": "AI 服务令牌未配置，无法调用 AI 服务"}
        return

    payload: dict[str, Any] = {"message": message}
    if system_prompt:
        payload["system_prompt"] = system_prompt
    if context:
        payload["context"] = context
    if user_id is not None:
        payload["user_id"] = user_id
        # 签发回合票据，供工具/计费回调校验「用户 + 简历 + 消息」归属。
        payload["turn_ticket"] = issue_ticket(user_id=user_id, resume_id=resume_id, turn_id=turn_id)
    if resume_id is not None:
        payload["resume_id"] = resume_id
    # 缺省 allowed_attachment_names 按空集处理（fail-closed），避免漏传调用点泄露文件。
    image_blocks = await _attachment_image_blocks(attachments, allowed_attachment_names or set())
    if image_blocks:
        payload["images"] = image_blocks
    if model_ref:
        payload["model"] = model_ref
    if model_override:
        payload["model_override"] = model_override
    if skills:
        payload["skills"] = skills
    if turn_id is not None:
        payload["turn_id"] = turn_id
    if session_id is not None:
        payload["session_id"] = session_id
    if trigger:
        payload["trigger"] = trigger

    url = f"{settings.ai_service_url.rstrip('/')}/v1/chat"
    headers = {"Authorization": f"Bearer {settings.ai_service_token}"}

    client = httpx.AsyncClient(transport=transport, timeout=_http_timeout())
    try:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                raw = await resp.aread()
                detail = _extract_error(raw)
                yield {
                    "type": "error",
                    "message": detail or f"AI 服务返回异常状态码 {resp.status_code}",
                }
                return
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict):
                    yield event
    except httpx.HTTPError as exc:
        logger.warning("AI 服务对话流连接失败：%s", exc)
        detail = f"AI 服务连接失败：{exc}" if settings.debug_enabled else "AI 服务暂时不可用，请稍后重试"
        yield {"type": "error", "message": detail}
    except Exception as exc:
        logger.exception("转发 AI 服务消息失败")
        detail = f"转发 AI 服务消息失败：{exc}" if settings.debug_enabled else "AI 对话处理失败，请稍后重试"
        yield {"type": "error", "message": detail}
    finally:
        await client.aclose()


async def ai_service_task_events(
    task_type: str,
    input_payload: dict[str, Any],
    *,
    model_ref: str | None = None,
    images: list[dict[str, str]] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """流式代理一次性任务 /v1/task；token 用量随 result 事件同步回传结算。"""
    if not settings.ai_service_token:
        yield {"type": "error", "message": "AI 服务令牌未配置，无法调用 AI 服务"}
        return

    payload: dict[str, Any] = {"task": task_type, "input": input_payload}
    if model_ref:
        payload["model"] = model_ref
    if images:
        payload["images"] = images

    url = f"{settings.ai_service_url.rstrip('/')}/v1/task"
    headers = {"Authorization": f"Bearer {settings.ai_service_token}"}

    client = httpx.AsyncClient(transport=transport, timeout=_http_timeout())
    try:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                raw = await resp.aread()
                detail = _extract_error(raw)
                yield {
                    "type": "error",
                    "message": detail or f"AI 服务返回异常状态码 {resp.status_code}",
                }
                return
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict):
                    yield event
    except httpx.HTTPError as exc:
        logger.warning("AI 服务任务流连接失败：%s", exc)
        detail = f"AI 服务连接失败：{exc}" if settings.debug_enabled else "AI 服务暂时不可用，请稍后重试"
        yield {"type": "error", "message": detail}
    except Exception as exc:
        logger.exception("调用 AI 服务任务失败")
        detail = f"调用 AI 服务任务失败：{exc}" if settings.debug_enabled else "AI 处理失败，请稍后重试"
        yield {"type": "error", "message": detail}
    finally:
        await client.aclose()


async def ai_service_task_result(
    task_type: str,
    input_payload: dict[str, Any],
    *,
    model_ref: str | None = None,
    images: list[dict[str, str]] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """执行一次性任务直到结束，返回 ``(result_data, usage)``，失败抛 AppException。"""
    from app.core.exceptions import AppException

    data: dict[str, Any] | None = None
    usage: list[dict[str, Any]] = []
    async for event in ai_service_task_events(
        task_type,
        input_payload,
        model_ref=model_ref,
        images=images,
        transport=transport,
    ):
        event_type = event.get("type")
        if event_type == "result":
            data = event.get("data") or {}
            usage = event.get("usage") or []
        elif event_type == "error":
            raise AppException(str(event.get("message") or "AI 任务失败"), 502)
    if data is None:
        raise AppException("AI 服务未返回任务结果", 502)
    return data, usage


def ai_service_task_result_sync(
    task_type: str,
    input_payload: dict[str, Any],
    *,
    model_ref: str | None = None,
    images: list[dict[str, str]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """供同步路由调用的桥接入口。"""
    return asyncio.run(ai_service_task_result(task_type, input_payload, model_ref=model_ref, images=images))


def _catalog_headers() -> dict[str, str]:
    if not settings.ai_service_token:
        from app.core.exceptions import AppException

        raise AppException("AI 服务令牌未配置，无法访问模型目录", 503)
    return {"Authorization": f"Bearer {settings.ai_service_token}"}


def _catalog_url(path: str) -> str:
    return f"{settings.ai_service_url.rstrip('/')}{path}"


def call_catalog(method: str, path: str, json_body: dict[str, Any] | None = None) -> Any:
    """管理端模型目录同步代理，非 2xx 时透传 AI 服务错误消息。"""
    from app.core.exceptions import AppException

    with httpx.Client(timeout=httpx.Timeout(connect=5, read=30, write=10, pool=5)) as client:
        resp = client.request(method, _catalog_url(path), json=json_body, headers=_catalog_headers())
    if resp.status_code >= 400:
        raise AppException(_extract_error(resp.content) or f"模型目录请求失败（{resp.status_code}）", 502)
    return resp.json()


async def afetch_catalog_providers(*, transport: httpx.AsyncBaseTransport | None = None) -> list[dict[str, Any]]:
    body = await afetch_catalog_payload(transport=transport)
    return body.get("providers") or []


async def afetch_catalog_payload(*, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(connect=5, read=30, write=10, pool=5)) as client:
        resp = await client.get(_catalog_url("/v1/catalog"), headers=_catalog_headers())
    if resp.status_code >= 400:
        from app.core.exceptions import AppException

        raise AppException(_extract_error(resp.content) or f"模型目录请求失败（{resp.status_code}）", 502)
    return resp.json()
