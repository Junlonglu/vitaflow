from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.resume_schema import normalize_resume_document
from app.models.ai_chat import AiChatMessage
from app.models.resume import Resume
from app.models.user import User
from app.schemas.ai_chat import AiChatMessageOut
from app.services.ai_chat.common import (
    ACTION_APPLIED,
    ACTION_APPLYING,
    ACTION_PENDING,
    ACTION_REJECTED,
    ACTION_SUPERSEDED,
    SECTION_LABELS,
    _is_image_attachment,
    _message_out,
)
from app.services.info_fragment_service import apply_proposals
from app.services.resume_service import (
    VERSION_REASON_AI,
    VERSION_SOURCE_AI,
    persist_resume_data,
    stage_version,
)

_RESUME_SECTION_KEYS = {
    "basics",
    "summary",
    "education",
    "skills",
    "work",
    "projects",
    "awards",
    "custom_sections",
    "layout",
}
_RESUME_WRAPPER_KEYS = ("optimized_resume_data", "resume_data", "data", "result", "resume")

_NUMERIC_CLAIM_RE = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?(?:%|\+)?")
_NUMERIC_SKIP_KEYS = {"id", "row", "order", "icon", "field_config", "layout"}

_LIST_SECTION_KEYS = {"education", "skills", "work", "projects", "awards", "custom_sections"}
_DICT_SECTION_KEYS = {"basics", "summary", "layout"}
_SECTION_ITEM_ID_PREFIX = {
    "education": "edu",
    "skills": "skill",
    "work": "work",
    "projects": "project",
    "awards": "award",
    "custom_sections": "custom",
}

# 列表模块允许字段白名单：拦住模型自造模板不渲染的字段名（如 skills.items / awards.title）。
SECTION_ITEM_ALLOWED_FIELDS: dict[str, frozenset[str] | None] = {
    "education": frozenset({"school", "major", "degree", "start_date", "end_date", "description"}),
    "skills": frozenset({"name", "keywords", "description"}),
    "work": frozenset({"company", "position", "start_date", "end_date", "description", "highlights"}),
    "projects": frozenset({"name", "role", "start_date", "end_date", "tech_stack", "description", "highlights"}),
    "awards": frozenset({"name", "date", "description"}),
    "custom_sections": None,
}


def _merge_confirmed_resume_data(
    current_data: dict[str, Any] | None,
    optimized_data: dict[str, Any],
    replace_sections: set[str] | None = None,
) -> dict[str, Any]:
    """Apply the proposed content without dropping omitted resume configuration."""
    current = deepcopy(current_data or {})
    optimized = _unwrap_resume_data(optimized_data)
    merged = {**current, **optimized}
    replace_sections = replace_sections or set()

    for key in ("basics", "layout"):
        current_section = current.get(key)
        optimized_section = optimized.get(key)
        if (
            key not in replace_sections
            and isinstance(current_section, dict)
            and isinstance(optimized_section, dict)
        ):
            merged[key] = {**current_section, **optimized_section}

    return merged


def _normalize_keeping_section_titles(data: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """normalize_resume_data 但保留调用方的模块标题（避免翻译提案的标题被 locale 重置）。"""
    titles_in = deepcopy((data.get("layout") or {}).get("section_titles"))
    normalized = normalize_resume_document(data, payload)
    if isinstance(titles_in, dict) and titles_in:
        normalized.setdefault("layout", {})["section_titles"] = {
            **normalized.get("layout", {}).get("section_titles", {}),
            **titles_in,
        }
    return normalized


def _unwrap_resume_data(value: dict[str, Any]) -> dict[str, Any]:
    """Remove occasional model response wrappers before persisting resume JSON."""
    candidate: Any = deepcopy(value)
    for _ in range(5):
        if not isinstance(candidate, dict):
            raise AppException("AI 修改结果不是有效的简历数据", 502)
        if _RESUME_SECTION_KEYS.intersection(candidate):
            return candidate
        nested = next(
            (
                candidate.get(key)
                for key in _RESUME_WRAPPER_KEYS
                if isinstance(candidate.get(key), dict)
            ),
            None,
        )
        if nested is None:
            break
        candidate = nested
    raise AppException("AI 修改结果缺少可写入的简历模块，请重新生成", 502)


def _numeric_claim_variants(token: str) -> set[str]:
    """Treat common date normalizations as the same fact, e.g. 2025.9 -> 2025-09."""
    token = token.strip()
    if not token:
        return set()
    variants = {token}
    bare = token.rstrip("%+")
    variants.add(bare)
    if "." in bare:
        for part in bare.split("."):
            if not part:
                continue
            variants.add(part)
            if part.isdigit():
                variants.add(str(int(part)))
                if len(part) == 1:
                    variants.add(f"0{part}")
    elif bare.isdigit():
        variants.add(str(int(bare)))
        if len(bare) == 1:
            variants.add(f"0{bare}")
    return variants


def _numeric_claims(value: Any, key: str | None = None) -> set[str]:
    """Collect user-visible numeric claims while ignoring structural configuration."""
    if key in _NUMERIC_SKIP_KEYS:
        return set()
    if isinstance(value, dict):
        claims: set[str] = set()
        for child_key, child_value in value.items():
            claims.update(_numeric_claims(child_value, str(child_key)))
        return claims
    if isinstance(value, list):
        claims: set[str] = set()
        for item in value:
            claims.update(_numeric_claims(item, key))
        return claims
    if isinstance(value, str):
        claims: set[str] = set()
        for token in _NUMERIC_CLAIM_RE.findall(value):
            claims.update(_numeric_claim_variants(token))
        return claims
    return set()


def _unverified_numeric_claims(payload: dict[str, Any], optimized_data: dict[str, Any]) -> set[str]:
    if any(_is_image_attachment(item) for item in payload.get("attachments") or []):
        return set()

    source = {
        "resume_data": payload.get("resume", {}).get("resume_data") or {},
        "history": payload.get("history") or [],
        "user_message": payload.get("user_message") or "",
        "search_evidence": payload.get("search_evidence") or [],
        "known_basics": payload.get("known_basics") or {},
        "library_evidence": payload.get("library_evidence") or [],
    }
    return _numeric_claims(optimized_data) - _numeric_claims(source)


def tool_issue_category(issue: str) -> str:
    """将工具校验失败原因归类为统一错误信封的 category（business / validation）。"""
    if "量化结果" in issue or "没有生成实际内容变化" in issue:
        return "business"
    return "validation"


def _section_item_field_issue(section: str, proposed: Any) -> str:
    allowed = SECTION_ITEM_ALLOWED_FIELDS.get(section)
    if allowed is None or not isinstance(proposed, list):
        return ""
    for index, item in enumerate(proposed, start=1):
        if not isinstance(item, dict):
            continue
        unknown = sorted(str(key) for key in item if key != "id" and key not in allowed)
        if unknown:
            supported = ", ".join(sorted(allowed))
            return f"第 {index} 条记录包含不支持的字段：{'、'.join(unknown)}（该模块支持的字段：{supported}）"
    return ""


def _section_item_id(section: str, n: int) -> str:
    prefix = _SECTION_ITEM_ID_PREFIX.get(section, section.rstrip("s"))
    return f"{prefix}_{n}"


def _merge_list_section(section: str, current: list, proposed: list, removed_ids: list[str] | None) -> list:
    """按条目 id 就地合并列表模块，保留未提及条目及其顺序；未知 id 作为新条目追加并重编 id。"""
    if not isinstance(proposed, list):
        return deepcopy(current)

    removed = {str(item) for item in (removed_ids or [])}
    result: list = []
    for item in current:
        if not isinstance(item, dict):
            result.append(deepcopy(item))
            continue
        item_id = item.get("id")
        if item_id is not None and str(item_id) in removed:
            continue
        patch = next(
            (p for p in proposed if isinstance(p, dict) and p.get("id") is not None and str(p.get("id")) == str(item_id)),
            None,
        )
        if patch is None:
            result.append(deepcopy(item))
            continue
        merged_item = deepcopy(item)
        for key, value in patch.items():
            if key == "id":
                continue
            merged_item[key] = value
        result.append(merged_item)

    existing_ids = {
        str(item.get("id"))
        for item in result
        if isinstance(item, dict) and item.get("id") is not None
    }
    next_n = 1
    for patch in proposed:
        if not isinstance(patch, dict):
            continue
        patch_id = patch.get("id")
        if patch_id is not None and str(patch_id) in existing_ids:
            continue
        new_item = deepcopy(patch)
        while _section_item_id(section, next_n) in existing_ids:
            next_n += 1
        new_item["id"] = _section_item_id(section, next_n)
        existing_ids.add(new_item["id"])
        result.append(new_item)
    return result


def merge_section_update(
    current_data: dict[str, Any] | None,
    section: str,
    proposed: Any,
    removed_ids: list[str] | None = None,
) -> dict[str, Any]:
    """将单模块增量改动合并到当前简历快照（对象模块字段级合并，列表模块按 id 合并）。"""
    current = deepcopy(current_data or {})
    if section in _LIST_SECTION_KEYS:
        current_section = current.get(section)
        if not isinstance(current_section, list):
            current_section = deepcopy(current_section) if current_section is not None else []
            current[section] = current_section
        current[section] = _merge_list_section(section, current_section, proposed, removed_ids)
    elif section in _DICT_SECTION_KEYS:
        current_section = current.get(section)
        merged_section = deepcopy(current_section) if isinstance(current_section, dict) else {}
        if isinstance(proposed, dict):
            merged_section.update(proposed)
        current[section] = merged_section
    return current


def _section_update_has_content(section: str, proposed: Any, removed_ids: list[str] | None) -> bool:
    if section in _LIST_SECTION_KEYS:
        if removed_ids:
            return True
        return any(
            isinstance(item, dict) and any(
                key != "id" and str(value or "").strip()
                for key, value in item.items()
            )
            for item in (proposed or [])
        )
    return isinstance(proposed, dict) and any(str(value or "").strip() for value in proposed.values())


def validate_propose_change(
    current_data: dict[str, Any] | None,
    updates: list[dict[str, Any]] | None,
    history: list[dict[str, Any]] | None = None,
    user_message: str = "",
    search_evidence: list[str] | None = None,
    known_basics: dict[str, Any] | None = None,
    attachments: list[dict[str, Any]] | None = None,
    library_evidence: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any] | None, list[str], str]:
    """校验并合并 update_resume 提交的多模块提案，执行数值防幻觉守卫后返回待确认快照。"""
    if not isinstance(updates, list) or not updates:
        return None, [], "未提供需要修改的内容"

    merged = deepcopy(current_data or {})
    for entry in updates:
        if not isinstance(entry, dict):
            return None, [], "非法的修改提案"
        section = entry.get("section")
        proposed = entry.get("proposed")
        removed_ids = entry.get("removed_ids")
        if section not in _LIST_SECTION_KEYS and section not in _DICT_SECTION_KEYS:
            return None, [], f"不支持修改的简历模块：{section}"
        if not _section_update_has_content(section, proposed, removed_ids):
            return None, [], "未提供需要修改的模块内容"
        field_issue = _section_item_field_issue(section, proposed)
        if field_issue:
            return None, [], field_issue
        merged = merge_section_update(merged, section, proposed, removed_ids)

    if merged == (current_data or {}):
        return None, [], "模型没有生成实际内容变化，未创建待确认修改。"

    payload: dict[str, Any] = {
        "resume": {"resume_data": current_data or {}},
        "history": history or [],
        "user_message": user_message,
        "attachments": list(attachments or []),
        "search_evidence": search_evidence or [],
        "known_basics": known_basics or {},
        "library_evidence": library_evidence or [],
    }
    unverified = _unverified_numeric_claims(payload, merged)
    if unverified:
        sample = "、".join(sorted(unverified)[:5])
        return None, [], f"检测到方案包含简历和对话中未提供的量化结果（{sample}），已阻止写入。"
    suggestions = _actual_change_suggestions(current_data, merged)
    return merged, suggestions, ""


def _actual_change_suggestions(
    current_data: dict[str, Any] | None,
    optimized_data: dict[str, Any] | None,
) -> list[str]:
    if not optimized_data:
        return []
    current = current_data or {}
    suggestions: list[str] = []
    for section in ("basics", "summary", "education", "skills", "work", "projects", "awards", "custom_sections"):
        if current.get(section) == optimized_data.get(section):
            continue
        label = SECTION_LABELS.get(section, "自定义模块")
        before = current.get(section)
        after = optimized_data.get(section)
        if section == "basics" and isinstance(before, dict) and isinstance(after, dict):
            basic_labels = {
                "name": "姓名", "title": "求职方向", "status": "当前状态", "phone": "电话",
                "email": "邮箱", "location": "所在城市", "expected_salary": "期望薪资",
                "highest_degree": "最高学历", "website": "个人网站", "github": "代码仓库",
            }
            changed = [basic_labels[key] for key in basic_labels if before.get(key) != after.get(key)]
            detail = "、".join(changed) if changed else "内容"
            suggestions.append(f"已修改：基本信息（{detail}）")
        elif isinstance(before, list) and isinstance(after, list):
            item_names = [
                str(item.get("name") or item.get("school") or item.get("company") or "").strip()
                for item in after
                if isinstance(item, dict)
            ]
            names = "、".join([name for name in item_names if name][:4])
            detail = f"{len(before)} 条变为 {len(after)} 条" + (f"：{names}" if names else "")
            suggestions.append(f"已修改：{label}（{detail}）")
        else:
            suggestions.append(f"已修改：{label}内容")
    before_order = (current.get("layout") or {}).get("section_order", [])
    after_order = (optimized_data.get("layout") or {}).get("section_order", [])
    if before_order != after_order:
        suggestions.append("已修改：模块展示顺序")
    return suggestions


def _persist_resume_change(
    db: Session,
    user: User,
    resume: Resume,
    optimized_data: dict[str, Any],
    reason: str,
    expect_revision: int | None = None,
) -> dict[str, Any]:
    """Persist and verify one AI change before the assistant reports success."""
    before_data = deepcopy(resume.resume_data or {})
    next_data = deepcopy(_unwrap_resume_data(optimized_data))
    if next_data == before_data:
        raise AppException("本次方案没有产生实际内容变化，请重新生成修改", 400)
    # 暂存版本快照但不提交，确保 409 冲突时与简历写回一起回滚。
    stage_version(db, resume, reason or VERSION_REASON_AI, VERSION_SOURCE_AI)
    persist_resume_data(
        db,
        resume,
        next_data,
        source=VERSION_SOURCE_AI,
        expect_revision=expect_revision,
        user_id=user.id,
    )
    return deepcopy(resume.resume_data or {})


def _claim_pending_message(db: Session, message_id: int) -> bool:
    """把 pending 抢占成 applying；只有 rowcount==1 的调用方可以继续（防并发双写）。"""
    claimed = db.execute(
        update(AiChatMessage)
        .where(AiChatMessage.id == message_id, AiChatMessage.action_status == ACTION_PENDING)
        .values(action_status=ACTION_APPLYING, update_time=datetime.now())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return bool(claimed.rowcount)


def _release_claim(db: Session, message_id: int, status: str) -> None:
    """把 applying 落到终态（或退回 pending 允许重试）。"""
    values: dict[str, Any] = {"action_status": status, "update_time": datetime.now()}
    if status in (ACTION_APPLIED, ACTION_REJECTED):
        values["pending_info_fragments"] = None
    db.execute(
        update(AiChatMessage)
        .where(AiChatMessage.id == message_id, AiChatMessage.action_status == ACTION_APPLYING)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    db.commit()


def resolve_chat_change(
    db: Session,
    user: User,
    resume: Resume,
    message_id: int,
    action: str,
    merged_resume_data: dict[str, Any] | None = None,
    expect_revision: int | None = None,
) -> tuple[AiChatMessageOut, dict[str, Any] | None]:
    message = db.get(AiChatMessage, message_id)
    if (
        not message
        or message.user_id != user.id
        or message.resume_id != resume.id
        or message.role != "assistant"
    ):
        raise AppException("待确认修改不存在", 404)
    if message.action_status != ACTION_PENDING:
        raise AppException("这次修改已经处理过了", 409)
    newer_pending = db.scalar(
        select(func.max(AiChatMessage.id)).where(
            AiChatMessage.session_id == message.session_id,
            AiChatMessage.role == "assistant",
            AiChatMessage.action_status == ACTION_PENDING,
        )
    )
    if newer_pending and int(newer_pending) > int(message.id):
        raise AppException("已生成更新的修改方案，请处理最新那条", 409)

    if not _claim_pending_message(db, message.id):
        raise AppException("这次修改已经处理过了", 409)

    resume_data: dict[str, Any] | None = None
    try:
        if action == "apply":
            pending_fragments = getattr(message, "pending_info_fragments", None)
            had_fragments = bool(pending_fragments)
            if had_fragments:
                apply_proposals(db, user.id, pending_fragments, commit=False)
            if message.optimized_resume_data:
                if merged_resume_data is not None:
                    if not isinstance(merged_resume_data, dict) or not merged_resume_data:
                        raise AppException("提交的修改数据无效", 400)
                    pending_data = _normalize_keeping_section_titles(
                        deepcopy(merged_resume_data), {"language": resume.language}
                    )
                else:
                    pending_data = message.optimized_resume_data
                resume_data = _persist_resume_change(
                    db,
                    user,
                    resume,
                    pending_data,
                    VERSION_REASON_AI,
                    expect_revision=expect_revision,
                )
                db.execute(
                    update(AiChatMessage)
                    .where(
                        AiChatMessage.resume_id == resume.id,
                        AiChatMessage.user_id == user.id,
                        AiChatMessage.id != message.id,
                        AiChatMessage.action_status == ACTION_PENDING,
                        AiChatMessage.optimized_resume_data.is_not(None),
                    )
                    .values(action_status=ACTION_SUPERSEDED, update_time=datetime.now())
                    .execution_options(synchronize_session=False)
                )
                db.commit()
            elif had_fragments:
                db.commit()
            else:
                raise AppException("这次对话没有可写入的修改", 400)
            final_status = ACTION_APPLIED
        elif action == "reject":
            final_status = ACTION_REJECTED
        else:
            raise AppException("不支持的确认操作", 400)
    except Exception:
        db.rollback()
        _release_claim(db, message.id, ACTION_PENDING)
        raise

    _release_claim(db, message.id, final_status)
    db.refresh(message)
    return _message_out(message), resume_data
