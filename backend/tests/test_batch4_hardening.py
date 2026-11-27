"""Batch 4 验收用例（AC-4.1 ~ AC-4.8）：上传防炸弹、管理端安全与看板口径、存储流关闭、标签精确过滤。"""

from __future__ import annotations

import io
import unittest
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.admin.common import safe_catalog_segment
from app.api.admin.dashboard import dashboard
from app.api.admin.points import UserPointsGrantRevoke, revoke_all_users_flow_points_grant
from app.api.admin.records import _csv_cell
from app.core.database import Base
from app.core.exceptions import AppException
from app.models import ai_chat, ai_config, ai_task, export_record, info_fragment, resume, user  # noqa: F401
from app.models.ai_config import FlowPointTransaction
from app.models.ai_task import AiTask
from app.models.user import User
from app.services import info_fragment_service as frag_svc
from app.services import user_ai_service
from app.services.storage import storage_service


def _make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class Batch4HardeningTests(unittest.TestCase):
    def test_ac_4_1_zip_stream_bounded_against_forged_file_size(self):
        # 构造合法 ZIP，但通过伪造 header file_size=1 + 超大解压流，验证流式读取仍能按真实字节数拦截
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("skill_a/SKILL.md", "small")
        raw = buf.getvalue()

        orig_infolist = zipfile.ZipFile.infolist

        def forged_infolist(self):
            infos = orig_infolist(self)
            for info in infos:
                info.file_size = 1
            return infos

        oversized_payload = b"A" * (user_ai_service.MAX_PACKAGE_SINGLE_FILE_BYTES + 2048)
        with (
            patch.object(zipfile.ZipFile, "infolist", forged_infolist),
            patch.object(zipfile.ZipFile, "open", return_value=io.BytesIO(oversized_payload)),
        ):
            files, skipped = user_ai_service.collect_zip_files(raw)
        self.assertEqual(files, [])
        self.assertTrue(any("超过 128 KB" in item for item in skipped), skipped)

    def test_ac_4_3_admin_batch_no_wildcard_rejected_and_csv_formula_neutralized(self):
        db = _make_db()
        try:
            with self.assertRaises(AppException) as ctx:
                revoke_all_users_flow_points_grant("%", UserPointsGrantRevoke(), db=db)
            self.assertEqual(ctx.exception.code, 400)

            with self.assertRaises(AppException) as ctx2:
                safe_catalog_segment("../../secret", "服务商标识")
            self.assertEqual(ctx2.exception.code, 400)
        finally:
            db.close()

        self.assertEqual(_csv_cell("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(_csv_cell("+1+1"), "+1+1" if False else "'+1+1")
        self.assertEqual(_csv_cell("-12.50"), "-12.50")  # 纯数字不被加单引号
        self.assertEqual(_csv_cell("@SUM(A1:A2)"), "'@SUM(A1:A2)")

    def test_ac_4_6_dashboard_active_prev_today_active_and_daily_points_consumed(self):
        db = _make_db()
        try:
            now = datetime.now()
            today_noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
            three_days_ago = today_noon - timedelta(days=3)
            ten_days_ago = today_noon - timedelta(days=10)

            u1 = User(id=1, username="u1", email="u1@example.com", password_hash="x", create_time=ten_days_ago)
            u2 = User(id=2, username="u2", email="u2@example.com", password_hash="x", create_time=ten_days_ago)
            db.add_all([u1, u2])
            # u1 在上一窗口（10 天前）和当前窗口（3 天前）均活跃；u2 只在今天活跃
            db.add_all([
                AiTask(user_id=1, task_type="ai_chat", status="success", create_time=ten_days_ago),
                AiTask(user_id=1, task_type="ai_chat", status="success", create_time=three_days_ago),
                AiTask(user_id=2, task_type="ai_chat", status="success", create_time=today_noon),
                FlowPointTransaction(
                    user_id=2,
                    feature_type="ai_chat",
                    points_delta=Decimal("-12.50"),
                    balance_after=Decimal("87.50"),
                    create_time=today_noon,
                ),
            ])
            db.commit()

            resp = dashboard(window="7d", db=db)
            data = resp["data"]
            # active_prev 必须包含留存用户 u1（为 1，而不是 0）
            self.assertEqual(data["kpi"]["active_users"]["value"], 2)
            self.assertEqual(data["kpi"]["active_users"]["prev"], 1)
            # today.active_users 只统计今天（仅 u2，为 1，而不是 7d 的 2）
            self.assertEqual(data["today"]["active_users"], 1)
            # daily.points_consumed 为非负正数（12.5）
            today_bucket = data["daily"][-1]
            self.assertEqual(today_bucket["points_consumed"], 12.5)
        finally:
            db.close()

    def test_ac_4_8_info_fragment_tag_filter_matches_tags_only(self):
        db = _make_db()
        try:
            frag_svc.create_fragment(
                db,
                1,
                "project",
                {"name": "Golang 网关", "description": "高并发服务"},
                tags=["后端"],
            )
            frag_svc.create_fragment(
                db,
                1,
                "project",
                {"name": "Python 脚本", "description": "数据处理"},
                tags=["Golang"],
            )
            rows, total = frag_svc.list_fragments(db, 1, tag="Golang")
            self.assertEqual(total, 1)
            self.assertEqual(rows[0].title, "Python 脚本")
        finally:
            db.close()

    def test_ac_4_4_minio_stream_closes_and_releases_conn_on_early_exit(self):
        fake_resp = MagicMock()
        fake_resp.stream.return_value = iter([b"chunk1", b"chunk2"])
        gen = storage_service._iter_minio_object(fake_resp)
        self.assertEqual(next(gen), b"chunk1")
        gen.close()
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()


if __name__ == "__main__":
    unittest.main()
