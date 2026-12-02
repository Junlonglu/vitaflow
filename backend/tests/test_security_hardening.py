"""Batch 1 安全加固验收用例（AC-1.2 ~ AC-1.10）。"""

from __future__ import annotations

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.ai import _claimed_scope, guard_turn_scope
from app.api.files import get_font_asset
from app.core.database import Base
from app.core.exceptions import AppException
from app.core.request_utils import get_client_ip
from app.core.service_ticket import issue_ticket, verify_ticket
from app.core.url_guard import literal_public_url, probe_public_url
from app.models import ai_chat, ai_config, ai_task, resume, user  # noqa: F401
from app.models.ai_config import AiModelConfig
from app.models.user import User
from app.services.ai_chat_service import _precheck_turn_points, _resolve_turn_model_config
from app.services.pdf_export_service import _fulfill_uploaded_file_route, _local_font_asset_path
from app.services.rich_text_service import sanitize_rich_text_html


def _make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class SecurityHardeningBatch1Tests(unittest.TestCase):
    def test_ac_1_3_invalid_model_config_id_raises_and_zero_balance_cannot_bypass(self):
        db = _make_db()
        try:
            u = User(id=1, username="u1", email="u1@example.com", password_hash="x", flow_points=0)
            db.add(u)
            db.commit()
            db.refresh(u)

            with self.assertRaises(AppException) as ctx:
                _resolve_turn_model_config(db, u, 999999)
            self.assertEqual(ctx.exception.code, 404)

            # 即使 model_config is None，非 BYOK 也必须执行积分预检
            with patch("app.services.ai_chat_service.precheck_flow_points") as mock_precheck:
                _precheck_turn_points(db, u, None, byok_active=False)
                mock_precheck.assert_called_once()
        finally:
            db.close()

    def test_ac_1_4_turn_ticket_smuggling_and_turn_id_binding(self):
        # POST 请求在 query 伪造自己的 user_id、body 携带受害者 user_id，必须拒绝
        body = json.dumps({"user_id": 2, "resume_id": 20}).encode("utf-8")

        class FakeRequest:
            method = "POST"
            query_params = {"user_id": "1", "resume_id": "10"}
            url = SimpleNamespace(path="/api/ai/service/tool/update-resume")

            async def body(self):
                return body

        with self.assertRaises(AppException) as ctx:
            asyncio.run(_claimed_scope(FakeRequest()))
        self.assertEqual(ctx.exception.code, 403)

        # turn_id 绑定：缺少或不一致都必须 403
        ticket = verify_ticket(issue_ticket(user_id=1, resume_id=10, turn_id=99))
        with self.assertRaises(AppException):
            guard_turn_scope(ticket, user_id=1, resume_id=10, turn_id=None, require_turn_id=True)
        with self.assertRaises(AppException):
            guard_turn_scope(ticket, user_id=1, resume_id=10, turn_id=100, require_turn_id=True)
        guard_turn_scope(ticket, user_id=1, resume_id=10, turn_id=99, require_turn_id=True)

    def test_ac_1_5_font_asset_blocks_windows_backslash_and_non_allowlist(self):
        for bad in [r"..\..\main.py", "../main.py", "README.md", "..\\..\\.env", "unknown.woff2"]:
            with self.assertRaises(HTTPException) as ctx:
                get_font_asset(bad)
            self.assertEqual(ctx.exception.status_code, 404, bad)

    def test_ac_1_7_pdf_blocks_private_ai_chat_and_resolves_local_fonts(self):
        route = MagicMock()
        route.request.url = "http://127.0.0.1:8000/api/files/ai-chat/2_secret.png"
        with patch("app.services.pdf_export_service.read_uploaded_file") as mock_read:
            _fulfill_uploaded_file_route(route)
            mock_read.assert_not_called()
            route.abort.assert_called_once()

        # 白名单字体命中本地路径（不再错打对象存储），用临时目录构造真实存在的字体文件确保分支执行
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import PropertyMock
        from app.services import pdf_export_service

        with TemporaryDirectory() as tmpdir:
            font_dir = Path(tmpdir) / "app" / "static" / "fonts"
            font_dir.mkdir(parents=True)
            expected_font = font_dir / "NotoSansSC-Regular.woff2"
            expected_font.write_bytes(b"woff2")
            with patch.object(
                type(pdf_export_service.settings),
                "backend_root",
                new_callable=PropertyMock,
                return_value=Path(tmpdir),
            ):
                font_url = "http://127.0.0.1:8000/api/files/font-assets/NotoSansSC-Regular.woff2"
                path = _local_font_asset_path(font_url)
                self.assertIsNotNone(path)
                self.assertEqual(path.resolve(), expected_font.resolve())
                # 非白名单字体或穿越路径仍返回 None
                self.assertIsNone(
                    _local_font_asset_path("http://127.0.0.1:8000/api/files/font-assets/evil.woff2")
                )

    def test_ac_1_8_url_guard_blocks_alibaba_metadata_file_scheme_and_single_label(self):
        for bad_url in [
            "http://100.100.100.200/latest/meta-data/",
            "http://100.64.0.1/",
            "http://ai-service:8300/v1/chat",
            "http://2130706433/",
            "http://0x7f000001/",
            "http://[::ffff:127.0.0.1]/",
        ]:
            ok, _ = literal_public_url(bad_url, allow_private=False)
            self.assertFalse(ok, f"{bad_url} should be rejected")

        # allow_private=True 也不允许 file:// 协议
        ok_file, _ = literal_public_url("file:///etc/passwd", allow_private=True)
        self.assertFalse(ok_file)
        ok_file_probe, _ = probe_public_url("file:///etc/passwd", allow_private=True)
        self.assertFalse(ok_file_probe)

    def test_ac_1_10_rich_text_strips_background_url_and_class_and_preserves_plain_rel(self):
        cleaned = sanitize_rich_text_html(
            '<p class="resume-page" style="background: url(http://169.254.169.254/); color: red;">test rel="canonical" ok</p>'
        )
        self.assertNotIn("url(", cleaned)
        self.assertNotIn("169.254.169.254", cleaned)
        self.assertNotIn("resume-page", cleaned)
        self.assertIn('rel="canonical"', cleaned)

    def test_client_ip_ignores_cf_header_and_non_ip_spoofing(self):
        req = SimpleNamespace(
            client=SimpleNamespace(host="172.18.0.5"),
            headers={
                "x-forwarded-for": "172.18.0.2",
                "x-real-ip": "not-an-ip-spoof",
                "cf-connecting-ip": "1.2.3.4",
            },
        )
        self.assertEqual(get_client_ip(req), "172.18.0.5")


if __name__ == "__main__":
    unittest.main()
