from __future__ import annotations

from datetime import datetime, timedelta
import re
from urllib.parse import quote

from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.core.exceptions import AppException
from app.core.sql_utils import escape_like, parse_positive_int64
from app.models.ai_task import AiTask
from app.models.ai_config import AiModelConfig

_SAFE_CATALOG_KEY_RE = re.compile(r"^[A-Za-z0-9._:@-]{1,120}$")


def safe_catalog_segment(value: str, label: str = "参数") -> str:
    """校验并 URL 编码代理给 ai-service 的路径段，拒绝首尾空白与路径穿越字符。"""
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or ".." in value
        or "/" in value
        or "\\" in value
        or not _SAFE_CATALOG_KEY_RE.fullmatch(value)
    ):
        raise AppException(f"非法的{label}", 400)
    return quote(value, safe="")


OTHER_MODEL_FILTER_VALUE = "__other__"

# 后台列表与看板共用的时间窗口。看板概览的环比、漏斗、失败归因都跟着它走，
# 避免「有的卡是累计值、有的卡是近 7 天」这种口径混乱。
WINDOW_DAYS = {"today": 1, "7d": 7, "30d": 30, "90d": 90}


def window_start(window: str | None) -> datetime | None:
    """range 参数 → 窗口起点（当天 00:00 往前推 N-1 天）。

    ``None`` / ``"all"`` / 未知取值都表示不限时间，交给调用方决定是否兜底。
    """
    if not window or window == "all":
        return None
    days = WINDOW_DAYS.get(window)
    if days is None:
        return None
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return today - timedelta(days=days - 1)


def _configured_ai_model_names(db: Session) -> list[str]:
    names = {
        str(model_ref or name).strip()
        for model_ref, name in db.execute(select(AiModelConfig.model_ref, AiModelConfig.name)).all()
        if str(model_ref or name or "").strip()
    }
    return sorted(names)


def _ai_task_model_filter(db: Session, model: str | None):
    if not model:
        return None
    if model == OTHER_MODEL_FILTER_VALUE:
        configured_models = _configured_ai_model_names(db)
        other_condition = or_(AiTask.model_name.is_(None), AiTask.model_name == "")
        if configured_models:
            other_condition = or_(other_condition, AiTask.model_name.not_in(configured_models))
        return other_condition
    return AiTask.model_name == model


def _ai_model_config_lookups(
    db: Session,
) -> tuple[dict[int, AiModelConfig], dict[str, AiModelConfig]]:
    configs = list(db.scalars(select(AiModelConfig)))
    by_id = {item.id: item for item in configs}
    model_candidates: dict[str, list[AiModelConfig]] = {}
    for item in configs:
        raw_name = str(getattr(item, "model_ref", None) or "").strip()
        if raw_name:
            model_candidates.setdefault(raw_name, []).append(item)
    by_unique_model = {
        raw_name: items[0]
        for raw_name, items in model_candidates.items()
        if len(items) == 1
    }
    return by_id, by_unique_model


def admin_task_model_info(
    task: AiTask | None,
    configs_by_id: dict[int, AiModelConfig] | None = None,
    configs_by_model: dict[str, AiModelConfig] | None = None,
) -> dict[str, str | None]:
    if not task:
        return {"model_name": None, "model_config_name": None, "model_raw_name": None}
    input_data = task.input_data or {}
    config_name = input_data.get("model_name")
    raw_name = input_data.get("model") or task.model_name
    config = None
    config_id = input_data.get("model_config_id")
    if configs_by_id and config_id is not None:
        try:
            config = configs_by_id.get(int(config_id))
        except (TypeError, ValueError):
            config = None
    if not config and configs_by_model and raw_name:
        config = configs_by_model.get(str(raw_name).strip())
    if not config_name and config:
        config_name = config.name
    if not raw_name and config:
        raw_name = getattr(config, "model_ref", None)
    display_name = config_name or raw_name
    return {
        "model_name": str(display_name) if display_name else None,
        "model_config_name": str(config_name) if config_name else None,
        "model_raw_name": str(raw_name) if raw_name else None,
    }


def page_data(items: list[dict], total: int, page: int, page_size: int) -> dict:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def paginate_query(
    db: Session,
    query,
    count_query,
    page: int,
    page_size: int,
    *,
    filters: list | None = None,
    order_by: tuple = (),
    scalars: bool = False,
):
    """后台分页列表共用查询：统一应用过滤、统计总数并切片。"""
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)
    total = int(db.scalar(count_query) or 0)
    if order_by:
        query = query.order_by(*order_by)
    paged = query.offset((page - 1) * page_size).limit(page_size)
    rows = list(db.scalars(paged)) if scalars else db.execute(paged).all()
    return rows, total
