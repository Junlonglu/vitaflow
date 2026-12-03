"""代码评审回归测试：覆盖票据 bool 绕过、计费并发回滚、路径段空白、轨迹幂等、BYOK 多模态与摘要清理。"""

from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.admin.common import safe_catalog_segment
from app.api.ai import require_turn_ticket, router as ai_router
from app.api.ai.service_callbacks import _record_failed_turn_usage, _settle_usage_slot
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.exceptions import AppException, register_exception_handlers
from app.core.service_ticket import TurnTicket, issue_ticket, verify_ticket
from app.models import ai_chat, ai_config, ai_task, ai_trace, resume, user  # noqa: F401
from app.models.ai_chat import AiChatMessage, AiChatSession
from app.models.ai_task import AiTask
from app.models.ai_trace import AiAgentTrace
from app.models.user import User
from app.schemas.ai import AiServiceTraceRequest, AiServiceUsageEntry, AiServiceUsageRequest
from app.services import ai_chat_service
from app.services.ai_chat.sessions import clear_chat_messages
from app.services.ai_task_service import BILLING_BILLED, create_ai_task, record_agent_trace
from tests.service_ticket_support import SERVICE_TOKEN, service_headers


def _make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class ReviewFixesRegressionTests(unittest.TestCase):
    def setUp(self):
        self._original_token = settings.ai_service_token
        settings.ai_service_token = SERVICE_TOKEN

    def tearDown(self):
        settings.ai_service_token = self._original_token

    def test_turn_ticket_rejects_bool_body_and_missing_user_id(self):
        ticket = verify_ticket(issue_ticket(user_id=7, resume_id=99))
        self.assertTrue(ticket.scope_problems(user_id=None))
        self.assertTrue(ticket.scope_problems(user_id=True))

        app = FastAPI()
        register_exception_handlers(app)

        @app.post("/probe")
        def probe(t: TurnTicket = Depends(require_turn_ticket)):
            return {"user_id": t.user_id}

        client = TestClient(app)
        resp = client.post(
            "/probe",
            json={"user_id": True, "resume_id": True},
            headers=service_headers(7, 99),
        )
        self.assertEqual(resp.status_code, 403, resp.text)

        # 端到端验证 /service/tool/update-resume 不会被 bool 绕过
        db = _make_db()
        try:
            full_app = FastAPI()
            register_exception_handlers(full_app)
            full_app.include_router(ai_router, prefix="/api")
            full_app.dependency_overrides[get_db] = lambda: db
            full_client = TestClient(full_app)
            resp2 = full_client.post(
                "/api/ai/service/tool/update-resume",
                json={"user_id": True, "resume_id": True, "session_id": 1, "updates": []},
                headers=service_headers(7, 99),
            )
            self.assertEqual(resp2.status_code, 403, resp2.text)
        finally:
            db.close()

    def test_usage_integrity_error_rolls_back_and_replays_cleanly(self):
        """真实 SQLAlchemy 会话撞上 (turn_id, turn_slot) 唯一约束时必须先 rollback 再重放。"""
        db = _make_db()
        try:
            u = User(id=7, username="u7", email="u7@example.com", password_hash="x", flow_points=100)
            db.add(u)
            db.commit()
            db.refresh(u)

            # 预先写入同回合 slot=0 的任务行，模拟并发请求已先落库
            existing = create_ai_task(
                db,
                u.id,
                "ai_chat",
                resume_id=3,
                input_data={"model": "deepseek/deepseek-chat", "billing_mode": "platform", "mapped": True, "requests": 1},
                model_name="DeepSeek",
                turn_id=501,
                turn_slot=0,
            )
            existing.status = "success"
            existing.billing_status = BILLING_BILLED
            existing.points_used = 1.5
            existing.tokens_used = 300
            db.add(existing)
            db.commit()

            entry_in = AiServiceUsageEntry(provider="deepseek", model="deepseek-chat", input_tokens=200, output_tokens=100)
            payload = AiServiceUsageRequest(user_id=7, resume_id=3, turn_id=501, usage=[entry_in])
            entry, replay = _settle_usage_slot(
                db,
                u,
                payload,
                slot=0,
                item=entry_in,
                feature="chat",
                tool_quality=[],
                turn_timing=None,
                attach_turn_meta=True,
            )
            self.assertIsNone(entry)
            self.assertIsNotNone(replay)
            self.assertTrue(replay["replayed"])
            self.assertEqual(len(replay["entries"]), 1)
            self.assertTrue(replay["entries"][0]["billed"])

            # 失败分支同样必须先 rollback 再重放
            failed_payload = AiServiceUsageRequest(
                user_id=7, resume_id=3, turn_id=501, status="failed", error_message="boom"
            )
            failed_replay = _record_failed_turn_usage(
                db, u, failed_payload, feature="chat", tool_quality=[], turn_timing=None
            )
            self.assertTrue(failed_replay["replayed"])
        finally:
            db.close()

    def test_safe_catalog_segment_rejects_surrounding_whitespace(self):
        for bad in (" gpt-4o", "gpt-4o ", " gpt-4o ", "\tdeepseek\n"):
            with self.assertRaises(AppException) as ctx:
                safe_catalog_segment(bad, "模型标识")
            self.assertEqual(ctx.exception.code, 400, bad)
        self.assertEqual(safe_catalog_segment("gpt-4o", "模型标识"), "gpt-4o")

    def test_record_agent_trace_clamps_long_model_and_handles_upsert_race(self):
        db = _make_db()
        try:
            long_model = "provider/" + "m" * 200
            p1 = AiServiceTraceRequest(
                trace_id="trace-race-1234",
                user_id=7,
                resume_id=3,
                model=long_model,
                outcome="ok",
                events=[{"type": "turn_start"}],
            )
            self.assertEqual(len(p1.model or ""), 120)
            self.assertEqual(record_agent_trace(db, p1), 1)

            # 模拟并发：首次 select 返回 None，触发 IntegrityError 后回滚重查覆盖更新
            p2 = AiServiceTraceRequest(
                trace_id="trace-race-1234",
                user_id=7,
                resume_id=3,
                model="deepseek/v3",
                outcome="ok",
                events=[{"type": "turn_start"}, {"type": "turn_end"}],
            )
            real_scalar = db.scalar
            calls = {"n": 0}

            def _stale_first_scalar(*args, **kwargs):
                calls["n"] += 1
                if calls["n"] == 1:
                    return None
                return real_scalar(*args, **kwargs)

            with patch.object(db, "scalar", side_effect=_stale_first_scalar):
                self.assertEqual(record_agent_trace(db, p2), 2)

            saved = db.query(AiAgentTrace).filter_by(trace_id="trace-race-1234").one()
            self.assertEqual(saved.event_count, 2)
            self.assertEqual(saved.model, "deepseek/v3")
        finally:
            db.close()

    def test_byok_non_vision_model_not_overridden_by_platform_vision_capability(self):
        fake_config = SimpleNamespace(model_ref="platform/vision-model", chat_billing_override=lambda: None)
        fake_user = SimpleNamespace(id=7, role="user")
        attachments = [{"url": "https://example.com/a.png", "content_type": "image/png"}]
        with (
            patch.object(ai_chat_service, "_resolve_turn_model_config", return_value=fake_config),
            patch.object(
                ai_chat_service,
                "_resolve_user_ai",
                return_value=({"model": "text-only", "supports_image": False}, []),
            ),
            patch.object(
                ai_chat_service,
                "get_catalog_capabilities",
                new=AsyncMock(return_value={"platform/vision-model": {"multimodal": True}}),
            ),
            patch.object(ai_chat_service, "_precheck_turn_points") as mock_precheck,
        ):
            _cfg, _override, _skills, issue = asyncio.run(
                ai_chat_service._prepare_turn_model(SimpleNamespace(), fake_user, None, 1, attachments)
            )
            self.assertIsNotNone(issue)
            self.assertIn("多模态", issue)
            mock_precheck.assert_not_called()

    def test_clear_chat_messages_resets_context_summary(self):
        db = _make_db()
        try:
            session = AiChatSession(
                user_id=7,
                resume_id=3,
                title="旧对话",
                context_summary="历史摘要",
                summary_message_id=42,
            )
            db.add(session)
            db.commit()
            db.refresh(session)

            db.add(
                AiChatMessage(
                    session_id=session.id,
                    user_id=7,
                    resume_id=3,
                    role="user",
                    content="你好",
                )
            )
            db.commit()

            clear_chat_messages(db, 7, 3, session.id)
            db.refresh(session)
            self.assertIsNone(session.context_summary)
            self.assertIsNone(session.summary_message_id)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
