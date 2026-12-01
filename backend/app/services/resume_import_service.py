from __future__ import annotations

import base64
from collections.abc import Callable
from dataclasses import dataclass, field
import hashlib
from io import BytesIO
from pathlib import Path
import re
import shutil
from typing import Any
import zipfile
import zlib

from fastapi import UploadFile

from app.core.exceptions import AppException
from app.services.resume_locale import normalize_resume_language

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MAX_RESUME_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_JSON_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_IMAGES = 10
MAX_SCANNED_PDF_IMAGES = 6
MAX_PDF_PAGES = 30
MAX_PDF_IMAGES_PER_PAGE = 20
MAX_PDF_IMAGE_RAW_BYTES = 15 * 1024 * 1024
MAX_DOCX_ENTRIES = 300
MAX_DOCX_UNCOMPRESSED_BYTES = 30 * 1024 * 1024
MAX_EXTRACTED_CHARS = 35_000
MAX_VISION_TOTAL_PAYLOAD_BYTES = 24 * 1024 * 1024
MAX_OCR_IMAGE_PIXELS = 25_000_000
MAX_VISION_IMAGE_SIDE = 2048
MIN_SCANNED_PDF_IMAGE_SIDE = 120
OCR_TIMEOUT_SECONDS = 15
_UPLOAD_CHUNK_SIZE = 64 * 1024

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC_NS = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_RESUME_TEXT_CLOSING_TAG_RE = re.compile(r"</\s*resume_text\s*>", re.IGNORECASE)
_CONTROL_OR_TAG_CHARS_RE = re.compile(r"[\x00-\x1f\x7f<>]+")

FRIENDLY_IMAGE_UNSUPPORTED_MESSAGE = (
    "当前模型暂不支持直接识别图片简历，请上传可复制文字的 PDF / Word(.docx) 文件，"
    "或在编辑器内使用支持识图的 AI 对话上传简历图片导入"
)
FRIENDLY_SCANNED_PDF_MESSAGE = (
    "未能从该 PDF 中提取到可编辑文字（可能是扫描件、纯图片或加密 PDF）。"
    "请导出为可复制文字的 PDF / Word(.docx) 后重试，或在编辑器内使用支持识图的 AI 对话上传简历截图导入"
)


@dataclass
class ResumeImportInput:
    """导入文件解析后的统一输入载体：文本、视觉图片块或二者结合。"""

    text: str
    images: list[dict[str, str]] = field(default_factory=list)
    display_filename: str = "resume"
    filenames: list[str] = field(default_factory=list)
    source_mode: str = "text"


def read_limited_upload(file: UploadFile, max_bytes: int, message: str) -> bytes:
    """分块读取上传内容，防止大文件在校验前打爆进程内存。"""
    declared = getattr(file, "size", None)
    if isinstance(declared, int) and declared > max_bytes:
        raise AppException(message, 400)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(_UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppException(message, 400)
        chunks.append(chunk)
    return b"".join(chunks)


def derive_imported_resume_title(resume_data: dict, filename: str = "", language: str = "zh-CN") -> str:
    """导入后没给标题时的兜底：优先「姓名 - 目标岗位」，其次姓名，最后文件名。

    PDF/Word 导入（抽文本 → AI 结构化）和 JSON 导入（原样回填）共用一个实现，
    避免两条链路各自拼标题。
    """
    basics = resume_data.get("basics") if isinstance(resume_data, dict) else {}
    basics = basics if isinstance(basics, dict) else {}
    name = str(basics.get("name") or "").strip()
    title = str(basics.get("title") or "").strip()
    if name and title:
        return f"{name} - {title}"[:80]
    if name:
        return (f"{name}'s Resume" if normalize_resume_language(language) == "en" else f"{name}的简历")[:80]
    stem = Path(filename or "导入简历").stem.strip() or "导入简历"
    return stem[:80]


@dataclass
class _TextBudget:
    """文本抽取早停预算：防止异常超大文档在截断前消耗无界 CPU 与内存。"""

    remaining: int = MAX_EXTRACTED_CHARS

    @property
    def exhausted(self) -> bool:
        return self.remaining <= 0

    def consume(self, text: str) -> None:
        self.remaining -= len(text)


def _clean_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r", "\n").splitlines()]
    return "\n".join(line for line in lines if line)


def _sanitize_filename(name: str | None) -> str:
    """仅保留安全 basename，清除控制字符/换行与标签尖括号并限长，防提示词注入。"""
    raw = str(name or "").replace("\\", "/")
    base = Path(raw).name if raw else ""
    cleaned = _CONTROL_OR_TAG_CHARS_RE.sub("", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        return "resume"
    if len(cleaned) <= 80:
        return cleaned
    suffix = Path(cleaned).suffix
    if suffix and len(suffix) <= 10:
        stem = cleaned[: 80 - len(suffix)].rstrip()
        return f"{stem}{suffix}" if stem else cleaned[:80]
    return cleaned[:80]


def _sanitize_extracted_text(text: str) -> str:
    """清洗抽取文本并中和 </resume_text> 闭合标签，防止闭合上游提示词定界符。"""
    cleaned = _clean_text(text)
    neutralized = _RESUME_TEXT_CLOSING_TAG_RE.sub("[/resume_text]", cleaned)
    return neutralized[:30000]


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError as exc:
        raise AppException("PDF 解析服务暂不可用，请稍后重试或改用 Word(.docx) 导入", 503) from exc

    try:
        reader = PdfReader(BytesIO(data))
        chunks: list[str] = []
        total_chars = 0
        for page in reader.pages[:MAX_PDF_PAGES]:
            page_text = page.extract_text() or ""
            if page_text:
                chunks.append(page_text)
                total_chars += len(page_text)
                if total_chars > MAX_EXTRACTED_CHARS:
                    break
        return "\n".join(chunks)
    except Exception as exc:
        raise AppException("PDF 简历解析失败，请确认文件未损坏且未设置打开密码", 400) from exc


def _extract_pdf_images(data: bytes, max_images: int = MAX_SCANNED_PDF_IMAGES) -> list[bytes]:
    """从扫描件/图片型 PDF 提取页面内嵌图像，过滤装饰小图并按内容去重。"""
    try:
        from PIL import Image
        from pypdf import PdfReader
    except ModuleNotFoundError:
        return []

    try:
        reader = PdfReader(BytesIO(data))
    except Exception:
        return []

    results: list[bytes] = []
    seen_hashes: set[str] = set()
    for page in reader.pages[:max_images]:
        try:
            page_images = getattr(page, "images", None)
            if not page_images:
                continue
            inspected = 0
            for image_file in page_images:
                inspected += 1
                if inspected > MAX_PDF_IMAGES_PER_PAGE:
                    break
                raw = getattr(image_file, "data", None)
                if not isinstance(raw, (bytes, bytearray)) or not raw:
                    continue
                if len(raw) > MAX_PDF_IMAGE_RAW_BYTES:
                    continue
                digest = hashlib.sha256(raw).hexdigest()
                if digest in seen_hashes:
                    continue
                try:
                    with Image.open(BytesIO(raw)) as img:
                        if img.width < MIN_SCANNED_PDF_IMAGE_SIDE or img.height < MIN_SCANNED_PDF_IMAGE_SIDE:
                            continue
                        if img.width * img.height > MAX_OCR_IMAGE_PIXELS:
                            continue
                except Exception:
                    continue
                seen_hashes.add(digest)
                results.append(bytes(raw))
                if len(results) >= max_images:
                    return results
        except Exception:
            continue
    return results


def _iter_effective_children(element: Any):
    """展开 mc:AlternateContent（优先 Choice，避免 WPS/Word 文本框双份重复）。"""
    for child in element:
        if child.tag == f"{_MC_NS}AlternateContent":
            choice = child.find(f"{_MC_NS}Choice")
            branch = choice if choice is not None else child.find(f"{_MC_NS}Fallback")
            if branch is not None:
                yield from _iter_effective_children(branch)
        else:
            yield child


def _collect_textboxes_from_subtree(
    element: Any, out: list[str], budget: _TextBudget | None = None
) -> None:
    if budget is not None and budget.exhausted:
        return
    for child in _iter_effective_children(element):
        if budget is not None and budget.exhausted:
            return
        if child.tag == f"{_W_NS}txbxContent":
            out.extend(_extract_docx_container_lines(child, budget))
        else:
            _collect_textboxes_from_subtree(child, out, budget)


def _extract_docx_paragraph(
    p_elem: Any, budget: _TextBudget | None = None
) -> tuple[str, list[str]]:
    """提取单个 <w:p> 的直接正文与其中嵌套的文本框内容（不混拼、不重复）。"""
    chunks: list[str] = []
    textbox_lines: list[str] = []

    def walk_inline(node: Any) -> None:
        if budget is not None and budget.exhausted:
            return
        for child in _iter_effective_children(node):
            if budget is not None and budget.exhausted:
                return
            tag = child.tag
            if tag == f"{_W_NS}txbxContent":
                textbox_lines.extend(_extract_docx_container_lines(child, budget))
            elif tag in {f"{_W_NS}drawing", f"{_W_NS}pict"}:
                _collect_textboxes_from_subtree(child, textbox_lines, budget)
            elif tag == f"{_W_NS}t":
                if child.text:
                    chunks.append(child.text)
                    if budget is not None:
                        budget.consume(child.text)
            elif tag == f"{_W_NS}tab":
                chunks.append(" ")
            elif tag in {f"{_W_NS}br", f"{_W_NS}cr"}:
                chunks.append("\n")
            elif tag != f"{_W_NS}pPr":
                walk_inline(child)

    walk_inline(p_elem)
    return _clean_text("".join(chunks)), textbox_lines


def _extract_docx_container_lines(
    container: Any, budget: _TextBudget | None = None
) -> list[str]:
    """按文档顺序提取 Word XML 容器内的段落、表格、内容控件与文本框内容。"""
    lines: list[str] = []
    for child in _iter_effective_children(container):
        if budget is not None and budget.exhausted:
            break
        tag = child.tag
        if tag == f"{_W_NS}p":
            text, boxes = _extract_docx_paragraph(child, budget)
            if text:
                lines.append(text)
            lines.extend(boxes)
        elif tag == f"{_W_NS}tbl":
            for row in child.findall(f"{_W_NS}tr"):
                if budget is not None and budget.exhausted:
                    break
                cells: list[str] = []
                for cell in row.findall(f"{_W_NS}tc"):
                    if budget is not None and budget.exhausted:
                        break
                    cell_text = " ".join(_extract_docx_container_lines(cell, budget)).strip()
                    if cell_text:
                        cells.append(cell_text)
                if cells:
                    lines.append(" | ".join(cells))
        elif tag == f"{_W_NS}sdt":
            sdt_content = child.find(f"{_W_NS}sdtContent")
            if sdt_content is not None:
                lines.extend(_extract_docx_container_lines(sdt_content, budget))
        elif tag == f"{_W_NS}txbxContent":
            lines.extend(_extract_docx_container_lines(child, budget))
    return lines


def _validate_docx_archive(data: bytes) -> None:
    """在交给 python-docx 解析前流式校验 ZIP 结构，拦截 ZIP 炸弹与畸形包。"""
    try:
        archive = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise AppException("Word 简历解析失败，请确认文件未损坏（仅支持 .docx）或改用 PDF 导入", 400) from exc

    total_uncompressed = 0
    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_DOCX_ENTRIES:
            raise AppException("Word 文件内部结构异常（条目数量过多），请重新另存为 .docx 后重试", 400)
        declared_total = sum(max(0, int(item.file_size)) for item in entries)
        if declared_total > MAX_DOCX_UNCOMPRESSED_BYTES:
            raise AppException("Word 文件解压后内容过大（上限 30 MB），请精简或压缩图片后重试", 400)
        for info in entries:
            if info.is_dir():
                continue
            try:
                with archive.open(info, "r") as stream:
                    while True:
                        chunk = stream.read(_UPLOAD_CHUNK_SIZE)
                        if not chunk:
                            break
                        total_uncompressed += len(chunk)
                        if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                            raise AppException("Word 文件解压后内容过大（上限 30 MB），请精简或压缩图片后重试", 400)
            except AppException:
                raise
            except (RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, OSError) as exc:
                raise AppException("Word 简历解析失败，请确认文件未损坏且未设置打开密码（仅支持 .docx）", 400) from exc


def _extract_docx(data: bytes) -> str:
    try:
        from docx import Document
    except ModuleNotFoundError as exc:
        raise AppException("Word 解析服务暂不可用，请稍后重试或改用 PDF 导入", 503) from exc

    _validate_docx_archive(data)

    try:
        document = Document(BytesIO(data))
        budget = _TextBudget(MAX_EXTRACTED_CHARS)
        header_lines: list[str] = []
        footer_lines: list[str] = []
        seen_hf: set[str] = set()

        for section_index, section in enumerate(document.sections):
            if budget.exhausted:
                break
            for attr_name, target in (
                ("first_page_header", header_lines),
                ("header", header_lines),
                ("even_page_header", header_lines),
                ("first_page_footer", footer_lines),
                ("footer", footer_lines),
                ("even_page_footer", footer_lines),
            ):
                if budget.exhausted:
                    break
                hf = getattr(section, attr_name, None)
                if hf is None:
                    continue
                if section_index > 0 and getattr(hf, "is_linked_to_previous", False):
                    continue
                extracted = _extract_docx_container_lines(hf._element, budget)
                if not extracted:
                    continue
                block_key = "\n".join(extracted)
                if block_key in seen_hf:
                    continue
                seen_hf.add(block_key)
                target.extend(extracted)

        body_lines = [] if budget.exhausted else _extract_docx_container_lines(document.element.body, budget)
        return "\n".join([*header_lines, *body_lines, *footer_lines])
    except AppException:
        raise
    except Exception as exc:
        raise AppException("Word 简历解析失败，请确认文件未损坏（仅支持 .docx）或改用 PDF 导入", 400) from exc


def _encode_image_for_vision(data: bytes) -> dict[str, str]:
    """校验并压缩上传图片为多模态模型可用的 base64 ImageContent 块。"""
    try:
        from PIL import Image, ImageOps
    except ModuleNotFoundError as exc:
        raise AppException(FRIENDLY_IMAGE_UNSUPPORTED_MESSAGE, 400) from exc

    try:
        with Image.open(BytesIO(data)) as raw_image:
            if raw_image.width * raw_image.height > MAX_OCR_IMAGE_PIXELS:
                raise AppException("图片像素尺寸过大（上限 2500 万像素），请压缩后重试", 400)
            image = ImageOps.exif_transpose(raw_image)
            image.load()
            if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                image = background
            else:
                image = image.convert("RGB")
            max_side = max(image.size)
            if max_side > MAX_VISION_IMAGE_SIDE:
                scale = MAX_VISION_IMAGE_SIDE / max_side
                resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
                image = image.resize(
                    (max(1, int(image.width * scale)), max(1, int(image.height * scale))),
                    resampling,
                )
            buf = BytesIO()
            image.save(buf, format="JPEG", quality=86, optimize=True)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")
            return {"type": "image", "data": encoded, "mimeType": "image/jpeg"}
    except AppException:
        raise
    except Exception as exc:
        raise AppException("图片文件读取失败，请确认文件未损坏或改用 PDF/Word 导入", 400) from exc


def _extract_image(data: bytes) -> str:
    try:
        from PIL import Image, ImageFilter, ImageOps
        import pytesseract
    except ModuleNotFoundError as exc:
        raise AppException(FRIENDLY_IMAGE_UNSUPPORTED_MESSAGE, 400) from exc

    try:
        image = Image.open(BytesIO(data))
        if image.width * image.height > MAX_OCR_IMAGE_PIXELS:
            raise AppException("图片像素尺寸过大（上限 2500 万像素），请缩放后重试", 400)
        image = ImageOps.exif_transpose(image)
        image.load()
    except AppException:
        raise
    except Exception as exc:
        raise AppException("图片文件读取失败，请确认文件未损坏或改用 PDF/Word 导入", 400) from exc

    image = image.convert("RGB")
    max_side = max(image.size)
    if max_side and max_side < 1800:
        scale = min(3, 1800 / max_side)
        resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
        image = image.resize((int(image.width * scale), int(image.height * scale)), resampling)

    processed = ImageOps.grayscale(image)
    processed = ImageOps.autocontrast(processed)
    processed = processed.filter(ImageFilter.SHARPEN)

    missing_engine = False
    for lang in ("chi_sim+eng", "chi_sim", "eng", ""):
        try:
            kwargs: dict[str, Any] = {"config": "--psm 6", "timeout": OCR_TIMEOUT_SECONDS}
            if lang:
                kwargs["lang"] = lang
            text = pytesseract.image_to_string(processed, **kwargs)
            if text and text.strip():
                return text
        except Exception as exc:
            err = str(exc).lower()
            if "tesseract is not installed" in err or "not in your path" in err or "no such file" in err:
                missing_engine = True
                break

    if missing_engine:
        raise AppException(FRIENDLY_IMAGE_UNSUPPORTED_MESSAGE, 400)
    raise AppException("未能从图片中识别到清晰的简历文字，请确认图片清晰、文字方向正确，或改用 PDF / Word(.docx) 导入", 400)


def _file_suffix(file: UploadFile) -> str:
    return Path(str(file.filename or "resume").replace("\\", "/")).suffix.lower()


def _resolve_multimodal_flag(supports_multimodal: bool | Callable[[], bool]) -> bool:
    return bool(supports_multimodal()) if callable(supports_multimodal) else bool(supports_multimodal)


def _encode_scanned_pdf_images(pdf_images: list[bytes]) -> list[dict[str, str]]:
    """逐张编码扫描件 PDF 图像，跳过单个损坏/不支持的 XObject 并控制总 base64 体积。"""
    blocks: list[dict[str, str]] = []
    total_encoded_bytes = 0
    for raw in pdf_images:
        try:
            block = _encode_image_for_vision(raw)
        except AppException:
            continue
        next_total = total_encoded_bytes + len(block["data"])
        if next_total > MAX_VISION_TOTAL_PAYLOAD_BYTES:
            if blocks:
                break
            raise AppException("PDF 图像编码后总大小超过 24 MB 上限，请降低分辨率或转为文本 PDF 后重试", 400)
        total_encoded_bytes = next_total
        blocks.append(block)
    return blocks


def _ocr_scanned_pdf_images(pdf_images: list[bytes]) -> str:
    """对扫描件 PDF 图像做兜底 OCR；缺少 tesseract 可执行文件时立即短路，避免逐页空转。"""
    if shutil.which("tesseract") is None:
        return ""
    ocr_parts: list[str] = []
    for raw in pdf_images:
        try:
            chunk = _clean_text(_extract_image(raw))
        except AppException as exc:
            if exc.message == FRIENDLY_IMAGE_UNSUPPORTED_MESSAGE:
                break
            chunk = ""
        if chunk:
            ocr_parts.append(chunk)
    return _sanitize_extracted_text("\n\n".join(ocr_parts))


def _prepare_image_list_input(
    files: list[UploadFile],
    *,
    filenames: list[str],
    display_filename: str,
    supports_multimodal: bool | Callable[[], bool],
) -> ResumeImportInput:
    """流式处理单张或多张图片简历：逐张编码/识别并控制总载荷，避免同时缓存全部原图。"""
    size_message = "单张图片不能超过 10 MB" if len(files) > 1 else "单个导入文件不能超过 10 MB"
    use_multimodal: bool | None = None
    blocks: list[dict[str, str]] = []
    total_encoded_bytes = 0
    ocr_parts: list[str] = []
    non_empty_count = 0

    for file, fname in zip(files, filenames):
        data = read_limited_upload(file, MAX_RESUME_UPLOAD_BYTES, size_message)
        if not data:
            continue
        non_empty_count += 1
        if use_multimodal is None:
            use_multimodal = _resolve_multimodal_flag(supports_multimodal)
        if use_multimodal:
            block = _encode_image_for_vision(data)
            total_encoded_bytes += len(block["data"])
            if total_encoded_bytes > MAX_VISION_TOTAL_PAYLOAD_BYTES:
                raise AppException("上传图片编码后总大小超过 24 MB 上限，请减少图片数量或降低分辨率后重试", 400)
            blocks.append(block)
        else:
            text = _clean_text(_extract_image(data))
            if text:
                if len(files) > 1:
                    ocr_parts.append(f"第 {non_empty_count} 张图片（{fname}）识别内容：\n{text}")
                else:
                    ocr_parts.append(text)

    if non_empty_count == 0:
        raise AppException("上传文件为空", 400)

    if use_multimodal:
        return ResumeImportInput(
            text="",
            images=blocks,
            display_filename=display_filename,
            filenames=filenames,
            source_mode="multimodal_image",
        )

    merged_text = _sanitize_extracted_text("\n\n".join(ocr_parts))
    if len(merged_text) < 20:
        raise AppException("未能从图片中识别到有效简历内容，请确认图片清晰、文字方向正确，或改用 PDF/Word 导入", 400)
    return ResumeImportInput(
        text=merged_text,
        images=[],
        display_filename=display_filename,
        filenames=filenames,
        source_mode="ocr",
    )


def _prepare_pdf_input(
    data: bytes,
    *,
    filenames: list[str],
    display_filename: str,
    supports_multimodal: bool | Callable[[], bool],
) -> ResumeImportInput:
    """解析 PDF：文本足够直接走文本链路；扫描件/纯图 PDF 优先走多模态识图，再降级 OCR。"""
    text = _sanitize_extracted_text(_extract_pdf(data))
    if len(text) >= 20:
        return ResumeImportInput(
            text=text,
            images=[],
            display_filename=display_filename,
            filenames=filenames,
            source_mode="text",
        )
    pdf_images = _extract_pdf_images(data)
    if pdf_images:
        if _resolve_multimodal_flag(supports_multimodal):
            blocks = _encode_scanned_pdf_images(pdf_images)
            if blocks:
                return ResumeImportInput(
                    text=text,
                    images=blocks,
                    display_filename=display_filename,
                    filenames=filenames,
                    source_mode="multimodal_scanned_pdf",
                )
        else:
            ocr_text = _ocr_scanned_pdf_images(pdf_images)
            if len(ocr_text) >= 20:
                return ResumeImportInput(
                    text=ocr_text,
                    images=[],
                    display_filename=display_filename,
                    filenames=filenames,
                    source_mode="ocr",
                )
    raise AppException(FRIENDLY_SCANNED_PDF_MESSAGE, 400)


def prepare_resume_import_input(
    files: list[UploadFile],
    *,
    supports_multimodal: bool | Callable[[], bool] = False,
) -> ResumeImportInput:
    """将上传的简历文件解析为统一输入：文本优先，图片与扫描件 PDF 优先走平台多模态识图。"""
    actual_files = [file for file in files if file and file.filename]
    if not actual_files:
        raise AppException("请上传要导入的简历文件", 400)

    filenames = [_sanitize_filename(item.filename) for item in actual_files]
    display_filename = filenames[0] if len(filenames) == 1 else f"{filenames[0]} 等 {len(filenames)} 张图片"

    if len(actual_files) > 1:
        if len(actual_files) > MAX_IMPORT_IMAGES:
            raise AppException(f"一次最多同时导入 {MAX_IMPORT_IMAGES} 张图片简历", 400)
        if any(_file_suffix(file) not in IMAGE_EXTENSIONS for file in actual_files):
            raise AppException("多文件导入仅支持多张图片。PDF、Word、TXT/Markdown 请单独上传", 400)
        return _prepare_image_list_input(
            actual_files,
            filenames=filenames,
            display_filename=display_filename,
            supports_multimodal=supports_multimodal,
        )

    file = actual_files[0]
    suffix = _file_suffix(file)
    if suffix == ".doc":
        raise AppException("暂不支持旧版 .doc 格式，请先另存为 .docx 或 PDF 后再导入", 400)
    if suffix not in SUPPORTED_EXTENSIONS:
        raise AppException("仅支持 PDF、Word(.docx)、图片、TXT/Markdown，或 ResumeFlow 导出的 .json 简历导入", 400)

    if suffix in IMAGE_EXTENSIONS:
        return _prepare_image_list_input(
            [file],
            filenames=filenames,
            display_filename=display_filename,
            supports_multimodal=supports_multimodal,
        )

    data = read_limited_upload(file, MAX_RESUME_UPLOAD_BYTES, "单个导入文件不能超过 10 MB")
    if not data:
        raise AppException("上传文件为空", 400)

    if suffix == ".pdf":
        return _prepare_pdf_input(
            data,
            filenames=filenames,
            display_filename=display_filename,
            supports_multimodal=supports_multimodal,
        )

    if suffix == ".docx":
        text = _sanitize_extracted_text(_extract_docx(data))
    else:
        text = _sanitize_extracted_text(data.decode("utf-8", "ignore"))

    if len(text) < 20:
        raise AppException("没有识别到可导入的简历内容，请确认文件包含可编辑文本", 400)
    return ResumeImportInput(
        text=text,
        images=[],
        display_filename=display_filename,
        filenames=filenames,
        source_mode="text",
    )
