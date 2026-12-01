"""Phase 2 回归测试：模板变量响应、自定义模块去重与日期拼接、安全联系方式链接、分享时区与停用模型不可设为默认。"""
from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.exceptions import AppException
from app.schemas.resume import default_resume_data, default_template_config
from app.services.preview_service import render_resume_html, safe_contact_href
from app.services.resume_share_service import format_share_time
from app.services.user_ai_service import set_default_credential


def test_safe_contact_href_allows_email_and_https_and_blocks_unsafe_or_masked():
    assert safe_contact_href("alice@example.com", "email") == "mailto:alice@example.com"
    assert safe_contact_href("https://github.com/alice", "github") == "https://github.com/alice"
    assert safe_contact_href("github.com/alice", "github") == "https://github.com/alice"
    assert safe_contact_href("alice.dev", "website") == "https://alice.dev"
    assert safe_contact_href("linkedin.com/in/alice", "linkedin") == "https://linkedin.com/in/alice"
    assert safe_contact_href("blog.alice.dev", "blog") == "https://blog.alice.dev"
    assert safe_contact_href("portfolio.alice.dev", "portfolio") == "https://portfolio.alice.dev"
    assert safe_contact_href("https://[your-portfolio-url]", "website") == ""
    assert safe_contact_href("javascript:alert(1)", "website") == ""
    assert safe_contact_href("data:text/html,hi", "website") == ""
    assert safe_contact_href("***", "email") == ""


def test_custom_section_deduplicates_publisher_and_formats_date_range():
    data = default_resume_data()
    data["custom_sections"] = [
        {
            "id": "custom_pub",
            "title": "论文发表",
            "preset_type": "publications",
            "items": [
                {
                    "id": "p1",
                    "publisher": "Nature",
                    "start_date": "2023.01",
                    "end_date": "2024.06",
                    "description": "第一作者发表论文",
                }
            ],
        }
    ]
    data["layout"]["section_order"].append("custom_pub")
    html = render_resume_html(data, "classic", default_template_config("classic"), "zh-CN")
    assert "<strong>Nature</strong>" in html
    assert "2023.01 - 2024.06" in html
    assert "Nature / 2023.01" not in html
    assert "2023.01 / 2024.06" not in html


def test_basics_meta_renders_clickable_links_and_templates_honor_css_vars():
    data = default_resume_data()
    data["basics"]["email"] = "dev@resumeflow.cn"
    data["basics"]["github"] = "https://github.com/resumeflow"
    cfg = default_template_config("portfolio_cards")
    cfg["bg_color"] = "#fdfdfd"
    cfg["line_height"] = 1.8

    for tpl in ("compact_matrix", "portfolio_cards", "executive_panel", "editorial_serif"):
        html = render_resume_html(data, tpl, cfg, "zh-CN")
        assert 'href="mailto:dev@resumeflow.cn"' in html
        assert 'href="https://github.com/resumeflow"' in html
        assert "#fdfdfd" in html
        assert "line-height: var(--line-height)" in html


def test_format_share_time_attaches_local_timezone_offset():
    naive = datetime(2026, 11, 28, 18, 30, 0)
    formatted = format_share_time(naive)
    assert formatted is not None
    assert formatted.startswith("2026-11-28T18:30:00")
    assert "+" in formatted or formatted.endswith("Z") or "-" in formatted[19:]
    assert format_share_time(None) is None


def test_set_default_credential_rejects_disabled_model():
    disabled = SimpleNamespace(id=5, enabled=False, is_default=False)
    with patch("app.services.user_ai_service.require_credential", return_value=disabled):
        with pytest.raises(AppException) as ctx:
            set_default_credential(object(), 1, 5)  # type: ignore[arg-type]
    assert ctx.value.code == 400
    assert "启用" in ctx.value.message


def test_disabled_credential_cannot_be_default_across_create_update_and_fallback():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core.database import Base
    from app.models.user_ai import UserAiCredential
    from app.schemas.user_ai import UserAiCredentialIn
    from app.services.user_ai_service import create_credential, delete_credential, update_credential

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[UserAiCredential.__table__])
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        def _cred(**overrides):
            base = dict(
                provider_label="OpenAI",
                base_url="https://api.openai.com/v1",
                model="gpt-4o-mini",
                api_key="sk-test-1234567890",
                enabled=True,
                is_default=False,
            )
            base.update(overrides)
            return UserAiCredentialIn(**base)

        with pytest.raises(AppException) as exc:
            create_credential(db, 1, _cred(enabled=False, is_default=True))
        assert exc.value.code == 400

        first_disabled = create_credential(db, 1, _cred(enabled=False, is_default=False))
        assert first_disabled.is_default is False

        active = create_credential(db, 1, _cred(model="gpt-4o", enabled=True, is_default=False))
        assert active.is_default is True

        with pytest.raises(AppException) as exc2:
            update_credential(db, 1, first_disabled.id, _cred(api_key=None, enabled=False, is_default=True))
        assert exc2.value.code == 400

        # Deleting the only enabled default must NOT promote a disabled credential.
        delete_credential(db, 1, active.id)
        db.refresh(first_disabled)
        assert first_disabled.is_default is False
    finally:
        db.close()


def test_format_share_time_handles_extreme_naive_datetime_safely():
    formatted = format_share_time(datetime(9999, 12, 31, 23, 59, 59))
    assert formatted is not None
    assert formatted.startswith("9999-12-31T23:59:59")


def test_basics_meta_custom_field_uses_preset_key_for_bare_domain():
    data = default_resume_data()
    data["basics"]["custom_fields"] = [
        {"id": "cf_li", "label": "LinkedIn", "value": "linkedin.com/in/alice", "preset_key": "linkedin", "icon": "Globe", "row": 2, "order": 9},
    ]
    html = render_resume_html(data, "classic", default_template_config("classic"), "zh-CN")
    assert 'href="https://linkedin.com/in/alice"' in html
