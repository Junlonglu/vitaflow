"""Batch 2 并发、账本与事务原子性验收用例（AC-2.1 ~ AC-2.5）。"""

from __future__ import annotations

import unittest
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.core.signed_url import append_signature
from app.models import ai_chat, ai_config, ai_task, info_fragment, resume, user  # noqa: F401
from app.models.ai_chat import AiChatMessage, AiChatSession
from app.models.ai_config import FlowPointTransaction
from app.models.ai_task import AiTask
from app.models.info_fragment import InfoFragment
from app.models.resume import Resume
from app.models.user import User
from app.services.ai_chat_service import ACTION_PENDING, resolve_chat_change
from app.services.ai_task_service import (
    BILLING_BILLED,
    BILLING_REFUNDED,
    TASK_FAILED,
    create_ai_task,
    expire_stale_pending_tasks,
    finish_ai_task,
    settle_task_billing,
)
from app.services.flow_points_service import add_point_transaction, point_amount


def _make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class Batch2ReliabilityTests(unittest.TestCase):
    def test_ac_2_2_overdraft_clamp_keeps_ledger_balanced_and_refund_exact(self):
        db = _make_db()
        try:
            u = User(id=1, username="ledger_u", email="ledger@example.com", password_hash="x", flow_points=Decimal("0.00"))
            db.add(u)
            db.commit()
            # 初始充值 5.00
            add_point_transaction(db, u, "redeem", Decimal("5.00"), "初始充值")
            db.commit()

            task = create_ai_task(db, u.id, "ai_chat", input_data={"model": "m/1"})
            # 尝试透支扣 15.00，实际只能扣 5.00
            txn = add_point_transaction(
                db, u, "ai_chat", Decimal("-15.00"), "对话结算", task=task, allow_overdraft_to_zero=True
            )
            db.commit()

            self.assertEqual(point_amount(txn.points_delta), Decimal("-5.00"))
            self.assertEqual(point_amount(txn.balance_after), Decimal("0.00"))
            ledger_sum = point_amount(
                db.scalar(select(func.coalesce(func.sum(FlowPointTransaction.points_delta), 0)).where(FlowPointTransaction.user_id == u.id))
            )
            db.refresh(u)
            self.assertEqual(point_amount(u.flow_points), ledger_sum)

            # 模拟任务失败退款：只能退回实扣的 +5.00，不能放大退 +15.00
            finish_ai_task(db, task, TASK_FAILED, error_message="failed")
            db.refresh(u)
            self.assertEqual(point_amount(u.flow_points), Decimal("5.00"))
            self.assertEqual(task.billing_status, BILLING_REFUNDED)
        finally:
            db.close()

    def test_ac_2_3_finish_ai_task_is_atomic_against_double_refund_and_double_settle(self):
        db = _make_db()
        try:
            u = User(id=2, username="race_u", email="race@example.com", password_hash="x", flow_points=Decimal("0.00"))
            db.add(u)
            db.commit()
            add_point_transaction(db, u, "redeem", Decimal("100.00"), "充值")
            db.commit()

            task = create_ai_task(db, u.id, "generate_resume", input_data={"model": "m/1"})
            add_point_transaction(db, u, "generate_resume", Decimal("-20.00"), "预扣", task=task)
            db.commit()

            # 连续两次失败结束只能退一次 +20.00
            finish_ai_task(db, task, TASK_FAILED, error_message="err1")
            finish_ai_task(db, task, TASK_FAILED, error_message="err2")
            db.refresh(u)
            self.assertEqual(point_amount(u.flow_points), Decimal("100.00"))

            # 对已经 failed 的任务再次调用 success 不得复活任务
            finish_ai_task(db, task, "success", settle=True)
            db.refresh(task)
            self.assertEqual(task.status, TASK_FAILED)

            # 双重结算：settle_task_billing 第二次直接跳过，绝不双扣
            task2 = create_ai_task(db, u.id, "ai_chat", input_data={"model": "m/1"})
            task2.status = "success"
            db.add(task2)
            db.commit()
            with patch("app.services.ai_task_service.settle_task_flow_points") as mock_settle:
                self.assertTrue(settle_task_billing(db, task2))
                self.assertTrue(settle_task_billing(db, task2))
                mock_settle.assert_called_once()
                db.refresh(task2)
                self.assertEqual(task2.billing_status, BILLING_BILLED)
        finally:
            db.close()

    def test_ac_2_4_append_signature_is_idempotent(self):
        signed_once = append_signature("/api/files/ai-chat/1_a.png", "ai-chat/1_a.png")
        signed_twice = append_signature(signed_once, "ai-chat/1_a.png")
        self.assertIn("sig=", signed_once)
        self.assertEqual(signed_once, signed_twice)

    def test_ac_2_5_resolve_chat_change_rolls_back_fragments_on_resume_conflict(self):
        db = _make_db()
        try:
            u = User(id=3, username="atom_u", email="atom@example.com", password_hash="x", flow_points=Decimal("10.00"))
            db.add(u)
            db.commit()
            r = Resume(
                id=10,
                user_id=u.id,
                title="后端简历",
                template_id="tech",
                revision=5,
                resume_data={"basics": {"name": "旧名"}, "layout": {}},
                template_config={},
            )
            db.add(r)
            db.commit()
            s = AiChatSession(id=20, user_id=u.id, resume_id=r.id, title="测试会话")
            db.add(s)
            db.commit()
            msg = AiChatMessage(
                id=30,
                session_id=s.id,
                user_id=u.id,
                resume_id=r.id,
                role="assistant",
                content="已整理",
                action_status=ACTION_PENDING,
                optimized_resume_data={"basics": {"name": "新名"}, "layout": {}},
                pending_info_fragments=[
                    {"kind": "award", "title": "省一等奖", "payload": {"name": "省一等奖", "date": "2025.05"}}
                ],
            )
            db.add(msg)
            db.commit()

            # 传入过期的 expect_revision=1 触发 409 冲突：info_fragments 必须一起回滚！
            with self.assertRaises(AppException) as ctx:
                resolve_chat_change(db, u, r, msg.id, "apply", expect_revision=1)
            self.assertEqual(ctx.exception.code, 409)

            fragment_count = db.scalar(select(func.count()).select_from(InfoFragment).where(InfoFragment.user_id == u.id))
            self.assertEqual(fragment_count, 0, "简历写入冲突时，信息库写入必须一并回滚")
            db.refresh(msg)
            self.assertEqual(msg.action_status, ACTION_PENDING)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
