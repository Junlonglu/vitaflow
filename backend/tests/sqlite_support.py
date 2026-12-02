"""共享内存 SQLite 测试会话辅助。

统一处理建表、SQLite 下 BigInteger 主键手动递增，以及退出时的 close() + engine.dispose()。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def make_sqlite_session(
    *tables,
    auto_id_models: tuple[type, ...] = (),
    static_pool: bool = False,
) -> tuple[Engine, Session]:
    """创建内存 SQLite 引擎和会话；调用方负责 close + dispose（或改用 sqlite_session）。"""
    kwargs = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool} if static_pool else {}
    engine = create_engine("sqlite:///:memory:", **kwargs)
    for table in tables:
        table.create(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    if auto_id_models:
        counters = {model: 1 for model in auto_id_models}

        @event.listens_for(db, "before_flush")
        def _assign_ids(session, _flush_context, _instances):
            for obj in session.new:
                for model in auto_id_models:
                    if isinstance(obj, model) and obj.id is None:
                        obj.id = counters[model]
                        counters[model] += 1
                        break

    return engine, db


@contextmanager
def sqlite_session(
    *tables,
    auto_id_models: tuple[type, ...] = (),
    static_pool: bool = False,
) -> Iterator[Session]:
    """上下文管理器版内存 SQLite 会话，退出时自动关闭会话并释放连接池。"""
    engine, db = make_sqlite_session(*tables, auto_id_models=auto_id_models, static_pool=static_pool)
    try:
        yield db
    finally:
        db.close()
        engine.dispose()
