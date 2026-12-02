"""Flow Points 扣减的并发正确性。

原来的实现是「读余额 → 加减 → 写回」：两个并发回合都读到 100、各扣 5，最后
只扣了一次。这里锁定新的语义——加减在数据库里以当前值为基准完成，余额不足时
由 UPDATE 的条件把扣费拒掉，而不是靠内存里的旧数字判断。
"""

import unittest
from decimal import Decimal

from sqlalchemy import event, select

from app.models.ai_config import FlowPointTransaction
from app.models.user import User
from app.services.flow_points_service import add_point_transaction
from tests.sqlite_support import make_sqlite_session, sqlite_session


def _open_points_session():
    return sqlite_session(
        User.__table__, FlowPointTransaction.__table__, auto_id_models=(FlowPointTransaction,)
    )


def _seed_user(db, *, user_id: int = 7, balance: str = "100.00") -> None:
    db.add(
        User(
            id=user_id,
            username=f"u{user_id}",
            email=f"u{user_id}@example.com",
            password_hash="x",
            flow_points=Decimal(balance),
        )
    )
    db.commit()


def _stale_user(balance: str = "100.00", user_id: int = 7) -> User:
    return User(id=user_id, flow_points=Decimal(balance))


class ConcurrentChargeTest(unittest.TestCase):
    def test_charge_uses_the_database_balance_not_the_stale_object(self) -> None:
        # 内存里的 user 还是 100，但数据库里另一个回合已经把它扣到了 95。
        with _open_points_session() as db:
            _seed_user(db, balance="95.00")
            stale = _stale_user("100.00")

            txn = add_point_transaction(db, stale, "ai_chat", -5, "AI 对话扣费")
            db.commit()

            self.assertEqual(txn.balance_after, Decimal("90.00"), "应以 DB 当前值 95 为基准，而不是 100")
            self.assertEqual(txn.points_delta, Decimal("-5.00"))
            persisted = db.scalar(select(User.flow_points).where(User.id == 7))
            self.assertEqual(persisted, Decimal("90.00"))

    def test_insufficient_balance_is_rejected_by_the_update_condition(self) -> None:
        with _open_points_session() as db:
            _seed_user(db, balance="3.00")
            stale = _stale_user("100.00")  # 即使内存对象误以为有 100，DB 条件 UPDATE 仍必须拒绝

            with self.assertRaises(Exception) as ctx:
                add_point_transaction(db, stale, "ai_chat", -5, "AI 对话扣费")

            self.assertEqual(ctx.exception.code, 402)
            self.assertIn("当前余额 3.00 点", ctx.exception.message)
            self.assertEqual(db.scalars(select(FlowPointTransaction)).all(), [], "扣费失败时不该写入账本记录")
            self.assertEqual(db.scalar(select(User.flow_points).where(User.id == 7)), Decimal("3.00"))

    def test_overdraft_to_zero_clamps_without_raising(self) -> None:
        with _open_points_session() as db:
            _seed_user(db, balance="3.00")
            stale = _stale_user("100.00")

            txn = add_point_transaction(
                db, stale, "ai_chat", -5, "AI 对话扣费", allow_overdraft_to_zero=True
            )
            db.commit()

            self.assertEqual(txn.balance_after, Decimal("0.00"), "允许透支时钳到 0，不报余额不足")
            self.assertEqual(txn.points_delta, Decimal("-3.00"), "流水扣减额应与实际扣到 0 的差额一致")
            self.assertEqual(db.scalar(select(User.flow_points).where(User.id == 7)), Decimal("0.00"))

    def test_charge_statement_compares_against_the_column(self) -> None:
        engine, db = make_sqlite_session(
            User.__table__, FlowPointTransaction.__table__, auto_id_models=(FlowPointTransaction,)
        )
        updates: list[str] = []
        try:
            _seed_user(db, balance="100.00")

            @event.listens_for(engine, "before_cursor_execute")
            def _capture(_conn, _cursor, statement, *_rest):
                if statement.lstrip().upper().startswith("UPDATE"):
                    updates.append(statement)

            add_point_transaction(db, _stale_user("100.00"), "ai_chat", -5, "扣费")
            self.assertEqual(len(updates), 1)
            sql = updates[0]
            self.assertIn("UPDATE users SET flow_points=", sql)
            self.assertIn("users.flow_points + ", sql, "新值必须由列值算出，不能是固定数字")
            self.assertIn("users.flow_points + ", sql.split("WHERE", 1)[1], "余额不足的判定也要落在 WHERE 上")
        finally:
            db.close()
            engine.dispose()

    def test_zero_delta_does_not_touch_the_row(self) -> None:
        engine, db = make_sqlite_session(
            User.__table__, FlowPointTransaction.__table__, auto_id_models=(FlowPointTransaction,)
        )
        updates: list[str] = []
        try:
            _seed_user(db, balance="100.00")

            @event.listens_for(engine, "before_cursor_execute")
            def _capture(_conn, _cursor, statement, *_rest):
                if statement.lstrip().upper().startswith("UPDATE"):
                    updates.append(statement)

            txn = add_point_transaction(db, _stale_user("100.00"), "ai_chat", 0, "无变化")
            self.assertEqual(updates, [], "0 点差额不该产生一条 UPDATE")
            self.assertEqual(txn.balance_after, Decimal("100.00"))
        finally:
            db.close()
            engine.dispose()


class TopUpTest(unittest.TestCase):
    def test_top_up_adds_to_the_database_balance(self) -> None:
        with _open_points_session() as db:
            _seed_user(db, balance="40.00")
            stale = _stale_user("10.00")

            txn = add_point_transaction(db, stale, "redeem", 25, "兑换码充值")
            db.commit()

            self.assertEqual(txn.balance_after, Decimal("65.00"))
            self.assertEqual(db.scalar(select(User.flow_points).where(User.id == 7)), Decimal("65.00"))


if __name__ == "__main__":
    unittest.main()
