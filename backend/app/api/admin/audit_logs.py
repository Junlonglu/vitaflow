from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.admin.common import page_data
from app.core.database import get_db
from app.core.response import success
from app.core.security import get_current_admin
from app.services.admin_audit_service import list_admin_audit_logs

router = APIRouter(prefix="", tags=["admin"], dependencies=[Depends(get_current_admin)])


@router.get("/audit-logs")
def admin_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str = "",
    action: Optional[str] = None,
    target_type: Optional[str] = None,
    db: Session = Depends(get_db),
):
    items, total = list_admin_audit_logs(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword,
        action=action,
        target_type=target_type,
    )
    return success(page_data(items, total, page, page_size))
