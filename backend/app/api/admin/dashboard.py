from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import success
from app.core.security import get_current_admin
from app.services.admin_dashboard_service import (  # noqa: F401 - re-exported for tests
    _active_user_ids,
    _breakdown_key,
    _day_key,
    _failure_reasons,
    _funnel,
    _kpi,
    _model_pricing,
    _normalize_reason,
    _p95,
    _pct_delta,
    _percentile,
    _points_consumed,
    _redeem_revenue,
    _redeem_revenue_query,
    _resolve_model_key,
    _resolve_window,
    _stage_quality_breakdown,
    build_dashboard_payload,
)

router = APIRouter(prefix="", tags=["admin"], dependencies=[Depends(get_current_admin)])


@router.get("/dashboard")
def dashboard(window: str = Query("7d", alias="range"), db: Session = Depends(get_db)):
    return success(build_dashboard_payload(db, window=window))
