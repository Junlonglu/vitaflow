"""In-memory, TTL-bounded store of web-search evidence per (user_id, resume_id).

Search results fetched by the ai-service's ``web_search`` tool are POSTed to
``/api/ai/service/tool/search-evidence`` and stored here so the numeric
anti-hallucination guard can treat them as a fourth evidence source (besides
resume data, chat history and the user message).

Memory only — no DB row, matching the ``_latest_pending_change`` precedent in
ai_chat_service. This assumes a single uvicorn worker (true today); scale-out
would need Redis. Sync ``def`` endpoints run in FastAPI's threadpool, hence the
lock around every read-modify-write.

Caps: TTL 30 分钟、每 (user, resume) 最多保留 50 条（每次搜索 ≤10 条，等效限 10 次
搜索）——约束「搜索摘要中的数字视为已验证」的暴露窗口。
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import OrderedDict

from redis.exceptions import RedisError

from app.core.config import settings
from app.core.redis import redis_client

logger = logging.getLogger(__name__)

_EVIDENCE_TTL_SECONDS = 30 * 60
_MAX_ENTRIES = 50
_MAX_FALLBACK_KEYS = 1000
_SNIPPET_MAX_CHARS = 300

_lock = threading.Lock()
# 降级内存缓存（Redis 不可用时使用），按访问顺序淘汰，上限 _MAX_FALLBACK_KEYS。
_store: OrderedDict[tuple[int, int], list[dict]] = OrderedDict()


def _redis_key(user_id: int, resume_id: int) -> str:
    return f"{settings.redis_key_prefix}:search-evidence:{user_id}:{resume_id}"


def _prune(now: float, entries: list[dict]) -> list[dict]:
    return [item for item in entries if now - item["time"] < _EVIDENCE_TTL_SECONDS]


def store_search_evidence(user_id: int, resume_id: int, query: str, results: list[dict]) -> int:
    """Store one search's results as evidence lines. Returns the stored count."""
    query = str(query or "").strip()
    lines = []
    for item in results or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        snippet = str(item.get("snippet") or "").strip()[:_SNIPPET_MAX_CHARS]
        if not (title or snippet):
            continue
        parts = [part for part in (query, title, snippet, url) if part]
        lines.append("｜".join(parts))
    if not lines:
        return 0
    now = time.time()
    rkey = _redis_key(user_id, resume_id)
    encoded = [json.dumps({"time": now, "text": line}, ensure_ascii=False) for line in lines]
    try:
        with redis_client.pipeline(transaction=True) as pipe:
            pipe.rpush(rkey, *encoded)
            pipe.ltrim(rkey, -_MAX_ENTRIES, -1)
            pipe.expire(rkey, _EVIDENCE_TTL_SECONDS)
            pipe.execute()
        return len(lines)
    except RedisError:
        logger.warning("搜索证据写入 Redis 失败，降级到进程内缓存", exc_info=True)
    with _lock:
        key = (user_id, resume_id)
        entries = _prune(now, _store.get(key, []))
        entries.extend({"time": now, "text": line} for line in lines)
        _store[key] = entries[-_MAX_ENTRIES:]
        _store.move_to_end(key)
        while len(_store) > _MAX_FALLBACK_KEYS:
            _store.popitem(last=False)
    return len(lines)


def get_recent_search_evidence(user_id: int, resume_id: int) -> list[str]:
    """Return non-expired evidence lines (oldest first); prunes expired entries."""
    now = time.time()
    rkey = _redis_key(user_id, resume_id)
    try:
        raw_items = redis_client.lrange(rkey, 0, -1) or []
        result: list[str] = []
        for raw in raw_items:
            try:
                parsed = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if isinstance(parsed, dict) and now - float(parsed.get("time") or 0) < _EVIDENCE_TTL_SECONDS:
                text = parsed.get("text")
                if isinstance(text, str) and text:
                    result.append(text)
        return result
    except RedisError:
        logger.warning("搜索证据读取 Redis 失败，降级到进程内缓存", exc_info=True)
    with _lock:
        entries = _prune(now, _store.get((user_id, resume_id), []))
        if entries:
            _store[(user_id, resume_id)] = entries
            _store.move_to_end((user_id, resume_id))
        elif (user_id, resume_id) in _store:
            del _store[(user_id, resume_id)]
        return [item["text"] for item in entries]


def clear_search_evidence(user_id: int, resume_id: int) -> None:
    """Test/maintenance hook: drop all evidence for one (user_id, resume_id)."""
    try:
        redis_client.delete(_redis_key(user_id, resume_id))
    except RedisError:
        pass
    with _lock:
        _store.pop((user_id, resume_id), None)
