from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, inspect as sa_inspect, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import DetachedInstanceError

from app.core.sql_utils import escape_like
from app.models.admin_audit import AdminAuditLog
from app.models.user import User

logger = logging.getLogger(__name__)

_MAX_STR_LEN = 400

ACTION_LABELS: dict[str, str] = {
    "user.status_update": "变更用户状态",
    "user.points_adjust": "调整用户点数",
    "points.grant_all": "全员发放点数",
    "points.grant_all_revoke": "撤回全员发放",
    "point_rule.update": "更新点数规则",
    "settings.update": "更新系统设置",
    "announcement.create": "创建公告",
    "announcement.update": "更新公告",
    "announcement.status_update": "变更公告状态",
    "announcement.delete": "删除公告",
    "feedback.update": "处理用户反馈",
    "feedback.send_email": "反馈发送结果邮件",
    "template.update": "更新模板展示",
    "resume_starter.create": "创建岗位预设",
    "resume_starter.update": "更新岗位预设",
    "resume_starter.delete": "删除岗位预设",
    "resume_starter_industry_template.update": "更新行业默认模板",
    "resume_starter_industry_template.delete": "删除行业默认模板",
    "redeem_code.generate": "生成兑换码",
    "redeem_code.import": "导入兑换码",
    "redeem_code.batch_price": "批量改兑换码价格",
    "redeem_code.status_update": "变更兑换码状态",
    "redeem_code.update": "编辑兑换码",
    "redeem_code.delete": "删除兑换码",
    "model_pricing.save": "保存模型定价",
    "ai_config.create": "创建模型配置",
    "ai_config.update": "更新模型配置",
    "ai_config.delete": "删除模型配置",
    "ai_catalog.provider_create": "创建模型服务商",
    "ai_catalog.provider_update": "更新模型服务商",
    "ai_catalog.provider_delete": "删除模型服务商",
    "ai_catalog.provider_sync_dev": "同步服务商模型资料",
    "ai_catalog.model_create": "添加目录模型",
    "ai_catalog.model_update": "更新目录模型",
    "ai_catalog.model_delete": "删除目录模型",
    "ai_catalog.model_import": "批量导入目录模型",
    "ai_catalog.group_create": "创建路由组",
    "ai_catalog.group_update": "更新路由组",
    "ai_catalog.group_delete": "删除路由组",
    "maintenance.sweep": "手动执行清扫",
}

TARGET_TYPE_LABELS: dict[str, str] = {
    "user": "用户",
    "points": "点数",
    "point_rule": "点数规则",
    "settings": "系统设置",
    "announcement": "公告",
    "feedback": "意见反馈",
    "template": "模板",
    "resume_starter": "岗位预设",
    "redeem_code": "兑换码",
    "ai_model": "模型定价",
    "ai_config": "模型配置",
    "ai_catalog": "模型目录",
    "maintenance": "运维清扫",
}


def _resolve_admin_identity(admin: Any) -> tuple[int, str]:
    """安全提取管理员 (id, username)，兼容元组快照、测试 Stub 以及已 detach/expired 的 ORM 对象。"""
    if isinstance(admin, tuple) and len(admin) == 2:
        raw_id, raw_name = admin
        try:
            admin_id = int(raw_id or 0)
        except (TypeError, ValueError):
            admin_id = 0
        return admin_id, str(raw_name or "").strip()[:64]

    if isinstance(admin, User):
        state = sa_inspect(admin, raiseerr=False)
        if state is not None and state.detached:
            loaded = state.dict
            raw_id = loaded.get("id")
            if raw_id is None and state.identity:
                raw_id = state.identity[0]
            raw_name = loaded.get("username")
            try:
                admin_id = int(raw_id or 0)
            except (TypeError, ValueError):
                admin_id = 0
            return admin_id, str(raw_name or "").strip()[:64]
        try:
            return int(admin.id or 0), (admin.username or "").strip()[:64]
        except DetachedInstanceError:
            loaded = state.dict if state is not None else {}
            raw_id = loaded.get("id")
            if raw_id is None and state is not None and state.identity:
                raw_id = state.identity[0]
            raw_name = loaded.get("username")
            try:
                admin_id = int(raw_id or 0)
            except (TypeError, ValueError):
                admin_id = 0
            return admin_id, str(raw_name or "").strip()[:64]

    return 0, "system"


def _json_safe(value: Any, depth: int = 0) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        if len(value) > _MAX_STR_LEN:
            return value[:_MAX_STR_LEN] + f"...（共 {len(value)} 字）"
        return value
    if depth >= 4:
        return str(value)[:_MAX_STR_LEN]
    if isinstance(value, dict):
        return {str(k): _json_safe(v, depth + 1) for k, v in list(value.items())[:50]}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v, depth + 1) for v in list(value)[:50]]
    return str(value)[:_MAX_STR_LEN]


def record_admin_audit(
    db: Session,
    admin: Any,
    action: str,
    target_type: str,
    *,
    target_id: Any = None,
    summary: str = "",
    before: Any = None,
    after: Any = None,
    commit: bool = False,
) -> Optional[AdminAuditLog]:
    """记录一条后台管理员写操作审计日志。

    支持传入 `User` 实例或预先快照好的 `(admin_id, admin_username)` 元组（兼容批处理
    `expunge_all()` 场景及未走 DI 直接调用路由函数的单元测试）。
    先在保存点外刷出外层待提交的业务 DML（让业务自身 `IntegrityError` 正常抛给调用方），
    再在保存点内写入审计表，避免缺表或审计故障影响主业务流程。
    """
    admin_id, admin_username = _resolve_admin_identity(admin)

    entry = AdminAuditLog(
        admin_id=admin_id,
        admin_username=admin_username,
        action=action[:80],
        target_type=target_type[:40],
        target_id=str(target_id)[:80] if target_id is not None and str(target_id) != "" else None,
        summary=(summary or ACTION_LABELS.get(action, action))[:255],
        before_data=_json_safe(before) if before is not None else None,
        after_data=_json_safe(after) if after is not None else None,
    )
    flush_fn = getattr(db, "flush", None)
    if callable(flush_fn):
        flush_fn()
    try:
        with db.begin_nested():
            db.add(entry)
            db.flush()
        if commit:
            db.commit()
        return entry
    except SQLAlchemyError:
        if commit:
            try:
                db.rollback()
            except SQLAlchemyError:
                pass
        logger.warning("写入后台操作审计失败（action=%s target=%s/%s）", action, target_type, target_id, exc_info=True)
        return None


def serialize_admin_audit(item: AdminAuditLog) -> dict[str, Any]:
    return {
        "id": item.id,
        "admin_id": item.admin_id,
        "admin_username": item.admin_username,
        "action": item.action,
        "action_label": ACTION_LABELS.get(item.action, item.action),
        "target_type": item.target_type,
        "target_type_label": TARGET_TYPE_LABELS.get(item.target_type, item.target_type),
        "target_id": item.target_id,
        "summary": item.summary,
        "before_data": item.before_data,
        "after_data": item.after_data,
        "create_time": item.create_time,
    }


def list_admin_audit_logs(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    keyword: str = "",
    action: Optional[str] = None,
    target_type: Optional[str] = None,
) -> tuple[list[dict[str, Any]], int]:
    query = select(AdminAuditLog)
    count_query = select(func.count()).select_from(AdminAuditLog)
    filters = []
    if action and action.strip():
        filters.append(AdminAuditLog.action == action.strip())
    if target_type and target_type.strip():
        filters.append(AdminAuditLog.target_type == target_type.strip())
    if keyword and keyword.strip():
        kw = keyword.strip()
        pattern = f"%{escape_like(kw)}%"
        filters.append(
            or_(
                AdminAuditLog.admin_username.like(pattern, escape="\\"),
                AdminAuditLog.summary.like(pattern, escape="\\"),
                AdminAuditLog.target_id.like(pattern, escape="\\"),
                AdminAuditLog.action.like(pattern, escape="\\"),
            )
        )
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total = int(db.scalar(count_query) or 0)
    rows = list(
        db.scalars(
            query.order_by(AdminAuditLog.create_time.desc(), AdminAuditLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return [serialize_admin_audit(row) for row in rows], total
