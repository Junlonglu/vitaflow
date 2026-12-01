from copy import deepcopy
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, pass_context, select_autoescape
from markupsafe import Markup

from app.core.config import settings
from app.core.template_config import normalize_template_config
from app.services.avatar_service import resolve_for_render
from app.services.resume_locale import (
    localized_section_title,
    resolve_resume_language,
    resume_locale,
    section_field_labels,
)
from app.services.rich_text_service import rich_text_to_plain, sanitize_rich_text_html


env = Environment(
    loader=FileSystemLoader(settings.backend_root / "app" / "templates"),
    autoescape=select_autoescape(["html", "xml"]),
)
env.filters["rich_text"] = sanitize_rich_text_html


def inline_text(value: Any) -> str:
    lines = []
    for line in rich_text_to_plain(value).splitlines():
        text = re.sub(r"^[\s•·\-*]+", "", line).strip()
        if text:
            lines.append(text)
    return "；".join(lines)


env.filters["inline_text"] = inline_text

FONT_PRESETS: dict[str, list[str]] = {
    "vf-sans": [
        "VitaFlow Sans SC",
        "Noto Sans SC",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "WenQuanYi Micro Hei",
        "Microsoft YaHei",
        "PingFang SC",
        "Arial",
        "sans-serif",
    ],
    "vf-serif": [
        "VitaFlow Serif SC",
        "Noto Serif SC",
        "Noto Serif CJK SC",
        "Source Han Serif SC",
        "AR PL SungtiL GB",
        "SimSun",
        "Songti SC",
        "serif",
    ],
    "vf-rounded": [
        "VitaFlow Rounded SC",
        "Yuanti SC",
        "圆体-简",
        "STYuanti-SC-Regular",
        "HarmonyOS Sans SC",
        "MiSans",
        "PingFang SC",
        "Microsoft YaHei",
        "Arial Rounded MT Bold",
        "Arial",
        "sans-serif",
    ],
    "vf-kai": ["VitaFlow Kai SC", "LXGW WenKai", "AR PL UKai CN", "KaiTi", "STKaiti", "serif"],
}
FONT_FACE_FILES: dict[str, list[tuple[str, int, str]]] = {
    "vf-sans": [
        ("VitaFlow Sans SC", 400, "NotoSansSC-Regular.woff2"),
        ("VitaFlow Sans SC", 700, "NotoSansSC-Bold.woff2"),
    ],
    "vf-serif": [
        ("VitaFlow Serif SC", 400, "NotoSerifSC-Regular.woff2"),
        ("VitaFlow Serif SC", 700, "NotoSerifSC-Bold.woff2"),
    ],
    "vf-rounded": [
        ("VitaFlow Rounded SC", 400, "HarmonyOSSansSC-Regular.woff2"),
        ("VitaFlow Rounded SC", 700, "HarmonyOSSansSC-Bold.woff2"),
    ],
    "vf-kai": [
        ("VitaFlow Kai SC", 400, "LXGWWenKai-Regular.woff2"),
        ("VitaFlow Kai SC", 700, "LXGWWenKai-Bold.woff2"),
    ],
}

ALLOWED_FONT_FILES: frozenset[str] = frozenset(
    file_name for entries in FONT_FACE_FILES.values() for _, _, file_name in entries
)


def _quote_font(font: str) -> str:
    return "sans-serif" if font == "sans-serif" else "serif" if font == "serif" else f'"{font}"'


def css_font_family(value: Any) -> Markup:
    """只接受预设字体键。

    早期实现允许传入任意 font stack 并逐项清洗，但 CSS 里 `;`、`{}`、`()` 不会
    被 Jinja 转义，任何自由文本都是一条注入通道。字体选项本来就来自固定预设，
    这里直接按预设键查表，未知值回落到默认无衬线。
    """
    raw = str(value or "").strip()
    fonts = FONT_PRESETS.get(raw) or FONT_PRESETS["vf-sans"]
    if not any(font.lower() in {"arial", "sans-serif"} for font in fonts):
        fonts = [*fonts, "Arial", "sans-serif"]
    return Markup(", ".join(_quote_font(font) for font in fonts))


env.filters["css_font_family"] = css_font_family


@pass_context
def font_face_css(context: Any, value: Any) -> Markup:
    """字体地址按消费者分流。

    PDF 由 Chromium 在服务端打开，只能用绝对地址（``PDF_BASE_URL``）；预览与
    分享页交给浏览器，用相对地址跟随页面源站。过去两者共用 ``PDF_BASE_URL``，
    远程访问时浏览器会去请求**访客自己机器**的 127.0.0.1，表现为字体回退 +
    头像裂图，而 PDF 一切正常。
    """
    raw = str(value or "").strip()
    prefix = settings.pdf_base_url.rstrip("/") if context.get("absolute_assets") else ""
    faces = []
    for family, weight, file_name in FONT_FACE_FILES.get(raw, []):
        file_path = settings.backend_root / "app" / "static" / "fonts" / file_name
        if not file_path.is_file():
            continue
        url = f"{prefix}/api/files/font-assets/{file_name}"
        faces.append(
            "@font-face { "
            f"font-family: {_quote_font(family)}; "
            f"src: url('{url}') format('woff2'); "
            f"font-weight: {weight}; "
            "font-style: normal; "
            "font-display: swap; "
            "}"
        )
    return Markup("\n".join(faces))


env.filters["font_face_css"] = font_face_css


def split_tags(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        raw_items = value
    else:
        raw_items = re.split(r"[,，、;；\n\r]+", str(value))
    tags: list[str] = []
    for item in raw_items:
        text = str(item).strip()
        if text and text not in tags:
            tags.append(text)
    return tags


env.filters["split_tags"] = split_tags

_EMAIL_RE = re.compile(r"^[^@\s<>'\"]+@[^@\s<>'\"]+\.[^@\s<>'\"]+$")
_BARE_DOMAIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9-]+)+(?:/[^\s<>'\"]*)?$")
_BARE_DOMAIN_FIELD_KEYS = frozenset({"website", "github", "linkedin", "blog", "portfolio"})


def safe_contact_href(value: Any, field_key: str = "") -> str:
    """将联系方式中的邮箱与安全外链转为 href，拒绝 javascript:/data: 与脱敏掩码。"""
    text = str(value or "").strip()
    if not text or "*" in text or any(ch.isspace() for ch in text):
        return ""
    key = str(field_key or "").strip().lower()
    if key == "email" or (_EMAIL_RE.fullmatch(text) and ":" not in text and "/" not in text):
        return f"mailto:{text}" if _EMAIL_RE.fullmatch(text) else ""
    lower = text.lower()
    if lower.startswith(("http://", "https://")):
        try:
            parsed = urlparse(text)
        except ValueError:
            return ""
        return text if parsed.scheme in {"http", "https"} and parsed.netloc else ""
    if key in _BARE_DOMAIN_FIELD_KEYS and ":" not in text and _BARE_DOMAIN_RE.fullmatch(text):
        candidate = f"https://{text}"
        try:
            parsed = urlparse(candidate)
        except ValueError:
            return ""
        return candidate if parsed.netloc else ""
    return ""


env.filters["safe_contact_href"] = safe_contact_href

BUILT_IN_SECTIONS = ["basics", "summary", "education", "skills", "work", "projects", "awards"]
BUILT_IN_TITLES = {
    "basics": "基本信息",
    "summary": "个人简介",
    "education": "教育经历",
    "skills": "专业技能",
    "work": "工作经历",
    "projects": "项目经历",
    "awards": "荣誉奖项",
}
AVAILABLE_TEMPLATES = {
    "classic", "tech", "modern", "blue_timeline",
    "minimal_light", "minimal_mono", "modern_clean", "elegant_line",
    "editorial_serif", "executive_panel", "portfolio_cards", "compact_matrix",
}


def _has_text(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(_has_text(item) for item in value)
    if isinstance(value, dict):
        return any(_has_text(item) for key, item in value.items() if key not in {"id", "preset_type"})
    return bool(value)


def _prepare_resume_data(
    resume_data: dict[str, Any], language: str = "zh-CN", *, absolute_assets: bool = True
) -> dict[str, Any]:
    data = deepcopy(resume_data or {})
    normalized_language = resolve_resume_language(language, data)
    data["_language"] = normalized_language
    data["_labels"] = resume_locale(normalized_language)
    basics = data.setdefault("basics", {})
    if isinstance(basics, dict) and basics.get("avatar"):
        # 简历里存的是对象名（新版）或完整 URL（旧数据 / 用户填的外链）。渲染前
        # 统一解析成渲染进程能取到的地址；认不出来的外链原样保留，交给
        # pdf_export_service 的资源白名单做 SSRF 校验。
        basics["avatar"] = resolve_for_render(basics["avatar"], absolute=absolute_assets)
    layout = data.setdefault("layout", {})
    skills_options = layout.get("skills_options")
    if not isinstance(skills_options, dict):
        skills_options = {}
    layout["skills_options"] = {
        "show_keywords": skills_options.get("show_keywords") is not False,
        "description_inline": skills_options.get("description_inline") is True,
    }
    custom_sections = [item for item in data.get("custom_sections", []) if isinstance(item, dict) and item.get("id")]
    custom_by_id = {item["id"]: item for item in custom_sections}
    custom_ids = list(custom_by_id.keys())
    order = layout.get("section_order")
    if not isinstance(order, list) or not order:
        order = [*BUILT_IN_SECTIONS, *custom_ids]
    order = [key for key in order if key in BUILT_IN_SECTIONS or key in custom_ids]
    for key in [*BUILT_IN_SECTIONS, *custom_ids]:
        if key not in order:
            order.append(key)
    order = ["basics", *[key for key in order if key != "basics"]]
    layout["section_order"] = order
    hidden = set(layout.setdefault("hidden_sections", []))
    hidden.discard("basics")
    layout["hidden_sections"] = [key for key in layout["hidden_sections"] if key != "basics"]
    titles = layout.setdefault("section_titles", {})
    for key in BUILT_IN_TITLES:
        titles[key] = localized_section_title(key, titles.get(key), normalized_language)
    for item in custom_sections:
        if not titles.get(item["id"]) or titles.get(item["id"]) == item["id"]:
            titles[item["id"]] = item.get("title") or "自定义模块"
    sections = []
    for key in order:
        if key in hidden:
            continue
        title = localized_section_title(key, titles.get(key), normalized_language)
        section_data = custom_by_id.get(key) if key in custom_by_id else data.get(key)
        if key != "basics" and not _has_text(section_data):
            continue
        sections.append(
            {
                "key": key,
                "title": title,
                "data": section_data,
                "field_labels": section_field_labels(
                    layout,
                    key,
                    normalized_language,
                    custom=key in custom_by_id,
                ),
            }
        )
    data["_sections"] = sections
    return data


def render_resume_html(
    resume_data: dict[str, Any],
    template_id: str,
    template_config: dict[str, Any],
    language: str = "zh-CN",
    *,
    absolute_assets: bool = False,
) -> str:
    """渲染简历 HTML。

    ``absolute_assets=False``（默认）给浏览器：预览、分享页、模板预览都是
    ``iframe srcdoc``，相对地址跟随页面源站。``True`` 给服务端渲染（PDF），
    必须锚定到 ``PDF_BASE_URL``，渲染进程才有办法取到图片与字体。
    """
    safe_template = template_id if template_id in AVAILABLE_TEMPLATES else "classic"
    template = env.get_template(f"resume/{safe_template}.html")
    # 渲染前统一收敛：这份 dict 会被直接插进 <style>，也是 PDF（Chromium）
    # 的资源来源，白名单是 CSS 注入与渲染期 SSRF 的唯一防线。
    # 用新 dict，不回写调用方持有的 ORM 字段（否则预览会改到简历本身）。
    config = normalize_template_config(template_config)
    config["template_id"] = safe_template
    return template.render(
        resume=_prepare_resume_data(resume_data, language, absolute_assets=absolute_assets),
        config=config,
        absolute_assets=absolute_assets,
        static_base=str(settings.backend_root / "app" / "static"),
    )
