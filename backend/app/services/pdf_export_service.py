from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import json
import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock, Semaphore
from typing import Iterator, Union
from urllib.parse import unquote, urlparse
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import metrics
from app.core.config import settings
from app.core.url_guard import probe_public_url
from app.models.export_record import ExportRecord
from app.models.resume import Resume
from app.services.preview_service import ALLOWED_FONT_FILES, render_resume_html
from app.services.storage.storage_service import (
    is_allowed_object_name,
    is_private_object_name,
    read_uploaded_file,
)


logger = logging.getLogger(__name__)

PDF_DEPENDENCY_MESSAGE = (
    "PDF preview/export requires WeasyPrint system libraries. "
    "Please install pango, cairo, gdk-pixbuf and related font libraries on the server."
)
PDF_CACHE_VERSION = "2026-06-27-1"
PDF_RESOURCE_TIMEOUT = 3


# 每份简历一把渲染锁：两个人同时导出同一份简历时只渲染一次。
# 记账用 (锁, 持有+等待人数)，归零就把条目删掉——只放一个 Lock 的话，每份
# 被导出过的简历都会在进程里永久留一条，长期运行只增不减。
_pdf_locks: dict[str, tuple[Lock, int]] = {}
_pdf_locks_guard = Lock()
# 全局 Chromium 并发渲染上限：避免不同简历同时导出把容器内存打爆。
_CHROMIUM_RENDER_SEMAPHORE = Semaphore(3)


@contextmanager
def _pdf_lock(key: str) -> Iterator[None]:
    with _pdf_locks_guard:
        lock, users = _pdf_locks.get(key, (Lock(), 0))
        _pdf_locks[key] = (lock, users + 1)
    # 队列深度只在这里能看见：同一份简历并发导出会串行，排队长度直接决定
    # 「点导出没反应」的时长，而日志里什么都看不出来。
    metrics.pdf_render_waiting()
    pending_since = time.perf_counter()
    lock.acquire()
    metrics.pdf_wait.record(time.perf_counter() - pending_since)
    metrics.pdf_render_started()
    try:
        yield
    finally:
        metrics.pdf_render_finished()
        lock.release()
        # 计数包含还在等待的人，所以这里读到 1 才代表「没人持有也没人排队」。
        with _pdf_locks_guard:
            current, users = _pdf_locks.get(key, (lock, 1))
            if users <= 1:
                _pdf_locks.pop(key, None)
            else:
                _pdf_locks[key] = (current, users - 1)

# 被拒绝的资源返回 1x1 透明 PNG，而不是抛异常：一张外链头像被挡不该让整份
# 简历导出失败。WeasyPrint 的 url_fetcher 抛错会中止整个渲染。
_BLANK_IMAGE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
# 不需要走网络的内部 scheme：data URI 是内联内容，about/blob 由浏览器自处理。
_OFFLINE_SCHEMES = frozenset({"data", "about", "blob"})

PAGINATION_SCRIPT = r"""
() => {
  function pageHeightPx() {
    const marker = document.createElement('div');
    marker.style.cssText = 'position:absolute;left:-9999px;top:0;height:297mm;width:1px;';
    document.body.appendChild(marker);
    const height = marker.getBoundingClientRect().height;
    marker.remove();
    return height || 1123;
  }

  function cssLengthToPx(value, mmPx, fallbackPx) {
    const raw = String(value || '').trim();
    if (!raw) return fallbackPx || 0;
    const number = parseFloat(raw);
    if (!Number.isFinite(number)) return fallbackPx || 0;
    if (raw.includes('px')) return number;
    if (raw.includes('mm')) return number * mmPx;
    return number * mmPx;
  }

  function clampMargin(value, pageHeight) {
    if (!Number.isFinite(value) || value < 0) return 0;
    return Math.min(value, pageHeight * 0.35);
  }

  function pageMetrics(page, pageHeight) {
    const style = getComputedStyle(page);
    const mmPx = pageHeight / 297;
    let firstTop = cssLengthToPx(style.getPropertyValue('--page-margin-top'), mmPx, parseFloat(style.paddingTop));
    let firstBottom = cssLengthToPx(style.getPropertyValue('--page-margin-bottom'), mmPx, parseFloat(style.paddingBottom));
    firstTop = clampMargin(firstTop, pageHeight);
    firstBottom = clampMargin(firstBottom, pageHeight);
    const nextTop = clampMargin(cssLengthToPx(style.getPropertyValue('--page-margin-next-top'), mmPx, firstTop), pageHeight);
    const nextBottom = clampMargin(cssLengthToPx(style.getPropertyValue('--page-margin-next-bottom'), mmPx, firstBottom), pageHeight);
    const nextContentHeight = Math.max(pageHeight - nextTop - nextBottom, pageHeight * 0.35);
    return {
      pageHeight,
      firstContentEnd: pageHeight - firstBottom,
      contentHeight: nextContentHeight,
    };
  }

  function distanceToContentBottom(top, metrics) {
    if (top < metrics.firstContentEnd) return metrics.firstContentEnd - top;
    const offset = top - metrics.firstContentEnd;
    const rest = metrics.contentHeight - (offset % metrics.contentHeight);
    return rest || metrics.contentHeight;
  }

  function settlePageBreaks() {
    const page = document.querySelector('.resume-page');
    if (!page) return;
    const pageHeight = pageHeightPx();
    const metrics = pageMetrics(page, pageHeight);
    const selector = [
      '.section-title',
      '.item-head',
      '.timeline-section-title',
      '.timeline-item-head',
      '.timeline-sub',
      '.timeline-tech',
      '.tag-row',
      '.rich-text-body p',
      '.rich-text-body li'
    ].join(',');
    const targets = Array.prototype.slice.call(document.querySelectorAll(selector));
    targets.forEach((el) => { el.style.marginTop = ''; });
    targets.forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (!rect.height || rect.height > pageHeight * 0.65) return;
      const pageRect = page.getBoundingClientRect();
      const top = rect.top - pageRect.top;
      if (top < 0) return;
      const rest = distanceToContentBottom(top, metrics);
      const guardHeight = Math.min(rect.height, 72);
      if (rest > 0 && rest < guardHeight + 8) el.style.marginTop = `${rest + 1}px`;
    });
  }

  settlePageBreaks();
  settlePageBreaks();
}
"""
PAGED_EXPORT_SCRIPT = r"""
() => {
  function pageHeightPx() {
    const marker = document.createElement('div');
    marker.style.cssText = 'position:absolute;left:-9999px;top:0;height:297mm;width:1px;';
    document.body.appendChild(marker);
    const height = marker.getBoundingClientRect().height;
    marker.remove();
    return height || 1123;
  }

  function cssLengthToPx(value, mmPx, fallbackPx) {
    const raw = String(value || '').trim();
    if (!raw) return fallbackPx || 0;
    const number = parseFloat(raw);
    if (!Number.isFinite(number)) return fallbackPx || 0;
    if (raw.includes('px')) return number;
    if (raw.includes('mm')) return number * mmPx;
    return number * mmPx;
  }

  function clampMargin(value, pageHeight) {
    if (!Number.isFinite(value) || value < 0) return 0;
    return Math.min(value, pageHeight * 0.35);
  }

  function pageMetrics(page, pageHeight) {
    const style = getComputedStyle(page);
    const mmPx = pageHeight / 297;
    let firstTop = cssLengthToPx(style.getPropertyValue('--page-margin-top'), mmPx, parseFloat(style.paddingTop));
    let firstBottom = cssLengthToPx(style.getPropertyValue('--page-margin-bottom'), mmPx, parseFloat(style.paddingBottom));
    firstTop = clampMargin(firstTop, pageHeight);
    firstBottom = clampMargin(firstBottom, pageHeight);
    const nextTop = clampMargin(cssLengthToPx(style.getPropertyValue('--page-margin-next-top'), mmPx, firstTop), pageHeight);
    const nextBottom = clampMargin(cssLengthToPx(style.getPropertyValue('--page-margin-next-bottom'), mmPx, firstBottom), pageHeight);
    const nextContentHeight = Math.max(pageHeight - nextTop - nextBottom, pageHeight * 0.35);
    return {
      pageHeight,
      firstBottom,
      nextTop,
      nextBottom,
      firstContentEnd: pageHeight - firstBottom,
      contentHeight: nextContentHeight,
    };
  }

  function buildSlices(contentHeight, metrics) {
    const effectiveHeight = Math.max(contentHeight - metrics.firstBottom, 0);
    // Keep this threshold aligned with the editor preview. Browser millimetre
    // conversion and font rounding may otherwise create a blank final page.
    const overflowTolerance = (metrics.pageHeight / 297) * 2;
    const slices = [{
      sourceTop: 0,
      viewportTop: 0,
      viewportHeight: metrics.firstContentEnd,
    }];
    if (effectiveHeight <= metrics.firstContentEnd + overflowTolerance) return slices;

    let sourceTop = metrics.firstContentEnd;
    let guard = 0;
    while (sourceTop < effectiveHeight - overflowTolerance && guard < 80) {
      slices.push({
        sourceTop,
        viewportTop: metrics.nextTop,
        viewportHeight: metrics.contentHeight,
      });
      sourceTop += metrics.contentHeight;
      guard += 1;
    }
    return slices;
  }

  function measuredContentHeight(page, metrics) {
    const pageRect = page.getBoundingClientRect();
    let contentBottom = 0;
    page.querySelectorAll('*').forEach((element) => {
      // Containers can include page padding; leaf nodes represent the actual
      // visible content and avoid reserving that padding twice.
      if (element.children.length > 0) return;
      const rect = element.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const style = getComputedStyle(element);
      if (style.display === 'none' || style.visibility === 'hidden') return;
      contentBottom = Math.max(contentBottom, rect.bottom - pageRect.top);
    });

    // Capture direct rich-text nodes without treating grid borders, wrapper
    // padding or other structural overflow as printable page content.
    const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
    let textNode = walker.nextNode();
    while (textNode) {
      if (textNode.textContent && textNode.textContent.trim()) {
        const parent = textNode.parentElement;
        const style = parent ? getComputedStyle(parent) : null;
        if (!style || (style.display !== 'none' && style.visibility !== 'hidden')) {
          const range = document.createRange();
          range.selectNodeContents(textNode);
          Array.from(range.getClientRects()).forEach((rect) => {
            if (rect.width > 0 && rect.height > 0) {
              contentBottom = Math.max(contentBottom, rect.bottom - pageRect.top);
            }
          });
          range.detach();
        }
      }
      textNode = walker.nextNode();
    }

    return Math.max(contentBottom, 0) + metrics.firstBottom;
  }

  const page = document.querySelector('.resume-page');
  if (!page) return;

  const pageHeight = pageHeightPx();
  const metrics = pageMetrics(page, pageHeight);
  const contentHeight = measuredContentHeight(page, metrics);
  const slices = buildSlices(contentHeight, metrics);
  const pageHtml = page.outerHTML;

  const style = document.createElement('style');
  style.textContent = `
    @page { size: A4; margin: 0; }
    html, body {
      width: 210mm !important;
      margin: 0 !important;
      padding: 0 !important;
      background: white !important;
    }
    .vitaflow-export-page {
      position: relative;
      width: 210mm;
      height: 297mm;
      overflow: hidden;
      background: white;
      page-break-after: always;
      break-after: page;
    }
    .vitaflow-export-page:last-child {
      page-break-after: auto;
      break-after: auto;
    }
    .vitaflow-export-window {
      position: absolute;
      left: 0;
      width: 210mm;
      overflow: hidden;
    }
    .vitaflow-export-window > .resume-page {
      width: 210mm !important;
      min-height: 297mm !important;
      margin: 0 !important;
      box-shadow: none !important;
      transform-origin: top left !important;
    }
  `;
  document.head.appendChild(style);
  document.body.innerHTML = '';

  slices.forEach((slice) => {
    const shell = document.createElement('section');
    shell.className = 'vitaflow-export-page';
    const viewport = document.createElement('div');
    viewport.className = 'vitaflow-export-window';
    viewport.style.top = `${slice.viewportTop}px`;
    viewport.style.height = `${slice.viewportHeight}px`;
    viewport.innerHTML = pageHtml;
    const clonedPage = viewport.querySelector('.resume-page');
    if (clonedPage) {
      clonedPage.style.transform = `translateY(-${slice.sourceTop}px)`;
    }
    shell.appendChild(viewport);
    document.body.appendChild(shell);
  });
}
"""


@lru_cache(maxsize=16)
def _package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return ""


def _get_weasyprint():
    try:
        from weasyprint import HTML, default_url_fetcher
    except OSError as exc:
        raise HTTPException(status_code=503, detail=PDF_DEPENDENCY_MESSAGE) from exc
    return HTML, default_url_fetcher


def _object_name_from_base_url(url: str, base_url: str, path_prefix: str = "") -> str | None:
    if not base_url:
        return None
    base = urlparse(base_url.rstrip("/"))
    current = urlparse(url)
    if current.scheme != base.scheme or current.netloc != base.netloc:
        return None
    prefix = f"{base.path.rstrip('/')}/{path_prefix.strip('/')}".rstrip("/")
    if not current.path.startswith(f"{prefix}/"):
        return None
    return unquote(current.path.removeprefix(f"{prefix}/"))


def _get_uploaded_object_name(url: str) -> str | None:
    for base_url, path_prefix in [
        (settings.pdf_base_url, "api/files"),
        (settings.minio_public_url, ""),
        (settings.aliyun_oss_public_url, ""),
    ]:
        object_name = _object_name_from_base_url(url, base_url, path_prefix)
        if object_name:
            return object_name
    return None


def _fetch_external_url(url: str, default_url_fetcher):
    try:
        return default_url_fetcher(url, timeout=PDF_RESOURCE_TIMEOUT)
    except TypeError:
        return default_url_fetcher(url)


def _is_renderable_asset(url: str) -> bool:
    """PDF 渲染允许取哪些 URL。

    简历里的 ``basics.avatar`` 是用户可写字段（schema 只限了长度），渲染时后端
    会替用户发请求，等于把出站能力开放给简历内容。这里只放行三类：

    * 内联 scheme（``data:`` / ``about:`` / ``blob:``）——不走网络；
    * 我们自己的上传对象——由存储直读，见 ``_get_uploaded_object_name``；
    * 公网 http(s) 地址——过 DNS 校验，且**不受** ``BYOK_ALLOW_PRIVATE_NETWORK``
      影响（那个开关是给自建网关用的，不该顺带放开简历外链）。
    """
    try:
        scheme = urlparse((url or "").strip()).scheme
    except ValueError:
        # 畸形 URL（如未闭合的 IPv6 括号）在 urlparse 里就会抛，按不可渲染处理。
        return False
    if scheme in _OFFLINE_SCHEMES:
        return True
    if scheme not in ("http", "https"):
        return False
    try:
        allowed, _ = probe_public_url(url, allow_private=False)
    except ValueError:
        return False
    return allowed


def _reject_asset(url: str) -> None:
    try:
        parsed = urlparse(url)
        logger.warning("PDF 渲染拒绝外部资源：%s://%s", parsed.scheme, parsed.hostname or "")
    except ValueError:
        logger.warning("PDF 渲染拒绝外部资源（URL 无法解析）")


def _blank_image(url: str) -> dict:
    _reject_asset(url)
    return {"string": _BLANK_IMAGE, "mime_type": "image/png", "redirected_url": url}


_MAX_EXTERNAL_ASSET_BYTES = 5 * 1024 * 1024
_ALLOWED_EXTERNAL_MIME_PREFIXES = ("image/", "font/", "application/font-", "application/octet-stream")


def _local_font_asset_path(url: str) -> Path | None:
    """识别本服务的白名单字体资源 URL，直接从本地 static/fonts 读取，避免误打对象存储。"""
    file_name = _object_name_from_base_url(url, settings.pdf_base_url, "api/files/font-assets")
    if not file_name or "/" in file_name or "\\" in file_name or ".." in file_name:
        return None
    if file_name not in ALLOWED_FONT_FILES:
        return None
    fonts_dir = (settings.backend_root / "app" / "static" / "fonts").resolve()
    file_path = (fonts_dir / file_name).resolve()
    if not file_path.is_relative_to(fonts_dir) or not file_path.is_file():
        return None
    return file_path


def _fetch_public_asset_bytes(url: str) -> tuple[bytes, str] | None:
    """在 Python 侧受控拉取公网静态资源：禁 302 跳转、限大小与类型，防重定向 SSRF。"""
    if not _is_renderable_asset(url):
        return None
    try:
        with httpx.Client(timeout=PDF_RESOURCE_TIMEOUT, follow_redirects=False) as client:
            with client.stream("GET", url) as response:
                if response.status_code != 200:
                    return None
                content_type = (response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                if content_type and not content_type.startswith(_ALLOWED_EXTERNAL_MIME_PREFIXES):
                    return None
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > _MAX_EXTERNAL_ASSET_BYTES:
                        return None
                    chunks.append(chunk)
                return b"".join(chunks), content_type or "application/octet-stream"
    except Exception:
        logger.warning("PDF 渲染拉取外部资源失败", exc_info=True)
        return None


def _pdf_url_fetcher(url: str):
    font_path = _local_font_asset_path(url)
    if font_path is not None:
        return {"string": font_path.read_bytes(), "mime_type": "font/woff2", "redirected_url": url}
    object_name = _get_uploaded_object_name(url)
    if object_name:
        if not is_allowed_object_name(object_name) or is_private_object_name(object_name):
            logger.warning("PDF 渲染拒绝读取非公开或非法对象：%s", object_name)
            return _blank_image(url)
        try:
            content, content_type = read_uploaded_file(object_name)
            return {"string": content, "mime_type": content_type, "redirected_url": url}
        except Exception:
            # 这里不能再兜回真实请求：pdf_base_url 常是内网地址，读失败就发请求
            # 等于把 SSRF 从另一个口子放回来。
            logger.warning("PDF 渲染读取上传对象失败：%s", object_name, exc_info=True)
            return _blank_image(url)
    scheme = urlparse((url or "").strip()).scheme
    if scheme in _OFFLINE_SCHEMES:
        _, default_url_fetcher = _get_weasyprint()
        return _fetch_external_url(url, default_url_fetcher)
    fetched = _fetch_public_asset_bytes(url)
    if fetched is None:
        return _blank_image(url)
    content, content_type = fetched
    return {"string": content, "mime_type": content_type, "redirected_url": url}


def _fulfill_uploaded_file_route(route) -> None:
    url = route.request.url
    font_path = _local_font_asset_path(url)
    if font_path is not None:
        route.fulfill(status=200, body=font_path.read_bytes(), content_type="font/woff2")
        return
    object_name = _get_uploaded_object_name(url)
    if not object_name:
        scheme = urlparse((url or "").strip()).scheme
        if scheme in _OFFLINE_SCHEMES:
            route.continue_()
            return
        fetched = _fetch_public_asset_bytes(url)
        if fetched is not None:
            content, content_type = fetched
            route.fulfill(status=200, body=content, content_type=content_type)
        else:
            _reject_asset(url)
            route.abort()
        return
    if not is_allowed_object_name(object_name) or is_private_object_name(object_name):
        logger.warning("PDF 渲染拒绝读取非公开或非法对象：%s", object_name)
        route.abort()
        return
    try:
        content, content_type = read_uploaded_file(object_name)
        route.fulfill(status=200, body=content, content_type=content_type)
    except Exception:
        logger.warning("PDF 渲染读取上传对象失败：%s", object_name, exc_info=True)
        route.abort()


def _hash_directory(path: Path) -> str:
    digest = hashlib.sha256()
    if not path.exists():
        return ""
    for file_path in sorted(item for item in path.rglob("*") if item.is_file()):
        digest.update(str(file_path.relative_to(path)).encode("utf-8"))
        digest.update(file_path.read_bytes())
    return digest.hexdigest()


@lru_cache(maxsize=1)
def _renderer_signature() -> str:
    digest = hashlib.sha256()
    for path in [
        settings.backend_root / "app" / "templates" / "resume",
        settings.backend_root / "app" / "static" / "resume",
    ]:
        digest.update(str(path).encode("utf-8"))
        digest.update(_hash_directory(path).encode("utf-8"))
    return digest.hexdigest()


def _pdf_fingerprint(resume: Union[Resume, ResumeRenderSource], renderer: str) -> str:
    payload = {
        "cache_version": PDF_CACHE_VERSION,
        "pdf_base_url": settings.pdf_base_url,
        "renderer_name": renderer,
        "renderer": _renderer_signature(),
        "resume_data": resume.resume_data,
        "language": resume.language,
        "template_config": resume.template_config,
        "template_id": resume.template_id,
        "weasyprint_version": _package_version("weasyprint"),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _cache_dir() -> Path:
    path = settings.export_path / "pdf_cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def delete_cached_pdfs(resume_id: int) -> None:
    for path in _cache_dir().glob(f"resume_{resume_id}_*.pdf"):
        path.unlink(missing_ok=True)


def _renderer_order() -> list[str]:
    renderer = (settings.pdf_renderer or "chromium").strip().lower()
    if renderer == "auto":
        return ["chromium", "weasyprint"]
    if renderer == "weasyprint":
        return ["weasyprint"]
    return ["chromium"]


def _cache_path(resume: Union[Resume, ResumeRenderSource], renderer: str) -> Path:
    fingerprint = _pdf_fingerprint(resume, renderer)
    return _cache_dir() / f"resume_{resume.id}_{renderer}_{fingerprint}.pdf"


def _cleanup_old_cached_pdfs(resume_id: int, keep_path: Path) -> None:
    for path in _cache_dir().glob(f"resume_{resume_id}_*.pdf"):
        if path != keep_path:
            path.unlink(missing_ok=True)


def _render_pdf_with_weasyprint(html: str, file_path: Path) -> None:
    HTML, _ = _get_weasyprint()
    HTML(string=html, base_url=settings.pdf_base_url, url_fetcher=_pdf_url_fetcher).write_pdf(str(file_path))


def _render_pdf_with_chromium(html: str, file_path: Path) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright is not installed") from exc

    launch_options = {
        "headless": True,
        "args": [
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
        ],
        "timeout": settings.pdf_render_timeout_ms,
    }
    if settings.pdf_chromium_executable_path:
        launch_options["executable_path"] = settings.pdf_chromium_executable_path

    with _CHROMIUM_RENDER_SEMAPHORE:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(**launch_options)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 1800})
                page.route("**/*", _fulfill_uploaded_file_route)
                page.emulate_media(media="screen")
                page.set_content(html, wait_until="load", timeout=settings.pdf_render_timeout_ms)
                page.wait_for_load_state("networkidle", timeout=settings.pdf_render_timeout_ms)
                page.evaluate("() => document.fonts ? document.fonts.ready.then(() => true) : true")
                page.evaluate(PAGINATION_SCRIPT)
                page.evaluate(PAGED_EXPORT_SCRIPT)
                page.emulate_media(media="print")
                page.pdf(
                    path=str(file_path),
                    format="A4",
                    print_background=True,
                    prefer_css_page_size=True,
                    margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                )
            finally:
                browser.close()


def _render_pdf_file(renderer: str, html: str, file_path: Path) -> None:
    if renderer == "chromium":
        _render_pdf_with_chromium(html, file_path)
    else:
        _render_pdf_with_weasyprint(html, file_path)


@dataclass(frozen=True)
class ResumeRenderSource:
    """渲染所需的最小字段快照。

    渲染（Chromium 5–60s）期间不能占着数据库连接：请求级 Session 的只读事务
    会一直持有连接直到请求结束，15 个并发导出就能把连接池占满、全站排队
    （RF-053）。调用方先用 ``from_resume`` 取快照，再 ``db.rollback()`` 结束
    只读事务把连接还回池里，渲染阶段就与连接无关了。
    """

    id: int
    resume_data: dict
    template_id: str
    template_config: dict | None
    language: str

    @classmethod
    def from_resume(cls, resume: Resume) -> "ResumeRenderSource":
        return cls(
            id=resume.id,
            resume_data=resume.resume_data,
            template_id=resume.template_id,
            template_config=resume.template_config,
            language=resume.language,
        )


def _render_source(resume: Union[Resume, ResumeRenderSource]) -> ResumeRenderSource:
    if isinstance(resume, ResumeRenderSource):
        return resume
    return ResumeRenderSource.from_resume(resume)


def get_pdf_path(resume: Union[Resume, ResumeRenderSource]) -> Path:
    # 只读快照字段：渲染期间不再回表，也就不再释放/重借连接。
    source = _render_source(resume)
    candidates = [(renderer, _cache_path(source, renderer)) for renderer in _renderer_order()]
    for _, file_path in candidates:
        if file_path.exists() and file_path.stat().st_size > 0:
            return file_path

    lock_key = f"resume-{source.id}"
    with _pdf_lock(lock_key):
        for _, file_path in candidates:
            if file_path.exists() and file_path.stat().st_size > 0:
                return file_path

        html = render_resume_html(
            source.resume_data,
            source.template_id,
            source.template_config,
            source.language,
            # PDF 由服务端 Chromium/WeasyPrint 打开，图片与字体必须是绝对地址。
            absolute_assets=True,
        )
        errors = []
        rendered_path: Path | None = None
        for renderer, file_path in candidates:
            tmp_path = file_path.with_suffix(f".{uuid4().hex}.tmp")
            try:
                _render_pdf_file(renderer, html, tmp_path)
                tmp_path.replace(file_path)
                rendered_path = file_path
                break
            except Exception as exc:
                logger.warning("PDF 渲染器 %s 执行失败", renderer, exc_info=True)
                errors.append(f"{renderer}: {exc}")
            finally:
                tmp_path.unlink(missing_ok=True)

        if rendered_path is not None:
            try:
                _cleanup_old_cached_pdfs(source.id, rendered_path)
            except OSError:
                logger.warning("清理旧 PDF 缓存失败：resume_id=%s", source.id, exc_info=True)
            return rendered_path

    detail = "PDF 生成失败，请稍后重试" if settings.is_production else f"PDF 生成失败：{'；'.join(errors)}"
    raise HTTPException(status_code=500, detail=detail)


def export_pdf(db: Session, user_id: int, resume: Resume) -> Path:
    # 渲染前先结束只读事务：`get_resume` 的 SELECT 已经把连接借出来了，而
    # Chromium 渲染要 5–60s。这段时间里连接一直挂在池外，并发导出会把池打满、
    # 全站接口跟着排队（RF-053）。快照到手后立刻 rollback 归还连接，渲染完
    # 再用一条短事务写导出流水。
    source = _render_source(resume)
    db.rollback()
    file_path = get_pdf_path(source)
    db.add(
        ExportRecord(
            user_id=user_id,
            resume_id=source.id,
            file_type="pdf",
            file_name=file_path.name,
            file_path=str(file_path),
            status="success",
        )
    )
    db.commit()
    return file_path
