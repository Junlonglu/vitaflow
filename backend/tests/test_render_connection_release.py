"""渲染前必须先把数据库连接还回池里（RF-053）。

请求级 Session 的只读事务会一直持有连接直到请求结束，而 Chromium 首次渲染要
5–60s。15 个并发预览/导出就能把池占满，全站接口跟着排队——这不是「慢」，
是「整站不可用」。

这条不变量只能靠「render 被调用时事务已经结束」来断言：render 之后 rollback
也算通过的话，就完全测不出问题。
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.api import resumes as resumes_api
from app.models.export_record import ExportRecord
from app.models.resume import Resume
from app.services import pdf_export_service


def _pooled_session(tmp_path: Path):
    """带真实连接池与 ORM 过期行为的 SQLite Session。

    与 SimpleNamespace 不同，真实 ORM 对象在 ``db.rollback()`` 后属性会立即过期；
    若渲染前/中误访问任意 ORM 列，SQLAlchemy 会隐式重新借出连接触发 SELECT，
    立刻被 ``checked_out`` 与 ``queries`` 抓出。
    """
    engine = create_engine(f"sqlite:///{tmp_path / 'render.db'}")
    for table in (Resume.__table__, ExportRecord.__table__):
        table.create(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    seed = Session()
    seed.add(
        Resume(
            id=7,
            user_id=1,
            title="测试简历",
            resume_data={"basics": {"name": "张三"}},
            template_id="tech",
            template_config={},
            language="zh-CN",
        )
    )
    seed.commit()
    seed.close()

    state = {"checked_out": 0, "queries": 0}

    @event.listens_for(engine, "checkout")
    def _on_checkout(*_args):
        state["checked_out"] += 1

    @event.listens_for(engine, "checkin")
    def _on_checkin(*_args):
        state["checked_out"] -= 1

    @event.listens_for(engine, "before_cursor_execute")
    def _on_sql(*_args):
        state["queries"] += 1

    db = Session()
    next_id = {"export": 1}

    @event.listens_for(db, "before_flush")
    def _assign_export_id(session, _flush_context, _instances):
        for obj in session.new:
            if isinstance(obj, ExportRecord) and obj.id is None:
                obj.id = next_id["export"]
                next_id["export"] += 1

    return engine, db, state


def _user() -> SimpleNamespace:
    return SimpleNamespace(id=1)


def test_preview_pdf_rolls_back_before_rendering(tmp_path):
    engine, db, state = _pooled_session(tmp_path)
    seen: list[tuple[bool, int]] = []

    def _fake_get_pdf_path(source):
        # 渲染入口处：事务已关闭且连接已还回池里；读取快照字段也不得重新触发 SQL
        queries_before = state["queries"]
        _ = (source.id, source.template_id, source.resume_data, source.template_config, source.language)
        assert state["queries"] == queries_before, "渲染快照不得触发 ORM 懒加载重新借连接"
        seen.append((db.in_transaction(), state["checked_out"]))
        return Path("unused.pdf")

    try:
        with patch.object(resumes_api, "get_pdf_path", side_effect=_fake_get_pdf_path):
            resumes_api.preview_pdf(7, db, _user())
        assert seen == [(False, 0)]
    finally:
        db.close()
        engine.dispose()


def test_preview_html_rolls_back_before_rendering(tmp_path):
    engine, db, state = _pooled_session(tmp_path)
    seen: list[tuple[bool, int]] = []

    def _fake_render(*_args, **_kwargs):
        seen.append((db.in_transaction(), state["checked_out"]))
        return "<html></html>"

    try:
        with patch.object(resumes_api, "render_resume_html", side_effect=_fake_render):
            resumes_api.preview_html(7, None, db, _user())
        assert seen == [(False, 0)]
    finally:
        db.close()
        engine.dispose()


def test_preview_html_by_data_rolls_back_before_rendering(tmp_path):
    engine, db, state = _pooled_session(tmp_path)
    seen: list[tuple[bool, int]] = []

    def _fake_render(*_args, **_kwargs):
        seen.append((db.in_transaction(), state["checked_out"]))
        return "<html></html>"

    payload = SimpleNamespace(resume_data={"basics": {"name": "张三"}})
    try:
        with (
            patch.object(resumes_api, "render_resume_html", side_effect=_fake_render),
            patch.object(resumes_api, "normalize_resume_data", side_effect=lambda data, _ctx: data),
        ):
            resumes_api.preview_html_by_data(7, payload, db, _user())
        assert seen == [(False, 0)]
    finally:
        db.close()
        engine.dispose()


def test_export_pdf_rolls_back_before_rendering(tmp_path):
    """导出同样在请求里渲染，必须先归还连接再渲染，渲染结束后再写导出流水。"""
    engine, db, state = _pooled_session(tmp_path)
    seen: list[tuple[bool, int]] = []

    def _fake_get_pdf_path(source):
        queries_before = state["queries"]
        _ = (source.id, source.template_id, source.resume_data, source.template_config, source.language)
        assert state["queries"] == queries_before, "渲染快照不得触发 ORM 懒加载重新借连接"
        seen.append((db.in_transaction(), state["checked_out"]))
        return Path("unused.pdf")

    try:
        resume = db.get(Resume, 7)
        assert db.in_transaction()
        assert state["checked_out"] == 1
        with patch.object(pdf_export_service, "get_pdf_path", side_effect=_fake_get_pdf_path):
            pdf_export_service.export_pdf(db, 1, resume)

        assert seen == [(False, 0)]
        assert db.query(ExportRecord).count() == 1
    finally:
        db.close()
        engine.dispose()
