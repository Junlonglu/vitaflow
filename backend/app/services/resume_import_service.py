from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi import UploadFile

from app.core.exceptions import AppException
from app.services.resume_locale import normalize_resume_language

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MAX_RESUME_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_JSON_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_IMAGES = 10
MAX_OCR_IMAGE_PIXELS = 25_000_000
_UPLOAD_CHUNK_SIZE = 64 * 1024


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


def _clean_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r", "\n").splitlines()]
    return "\n".join(line for line in lines if line)


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ModuleNotFoundError as exc:
        raise AppException("当前环境未安装 PDF 解析组件，请安装 pypdf 后重试", 503) from exc

    try:
        reader = PdfReader(BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        raise AppException("PDF 简历解析失败，请确认文件未损坏", 400) from exc


def _extract_docx(data: bytes) -> str:
    try:
        from docx import Document
    except ModuleNotFoundError as exc:
        raise AppException("当前环境未安装 Word 解析组件，请安装 python-docx 后重试", 503) from exc

    try:
        document = Document(BytesIO(data))
    except Exception as exc:
        raise AppException("Word 简历解析失败，请确认文件未损坏或改用 PDF 导入", 400) from exc
    parts = [p.text for p in document.paragraphs if p.text and p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _extract_image(data: bytes) -> str:
    try:
        from PIL import Image, ImageFilter, ImageOps
        import pytesseract
    except ModuleNotFoundError as exc:
        raise AppException("当前环境未配置 OCR 组件，暂时无法识别图片简历，请安装 Pillow、pytesseract 和 OCR 语言包后重试", 503) from exc

    try:
        image = Image.open(BytesIO(data))
        if image.width * image.height > MAX_OCR_IMAGE_PIXELS:
            raise AppException("图片像素尺寸过大（上限 2500 万像素），请缩放后重试", 400)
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

    errors: list[str] = []
    for lang in ("chi_sim+eng", "chi_sim", "eng", ""):
        try:
            kwargs = {"config": "--psm 6"}
            if lang:
                kwargs["lang"] = lang
            text = pytesseract.image_to_string(processed, **kwargs)
            if text and text.strip():
                return text
        except Exception as exc:
            errors.append(str(exc))

    detail = "；".join(error for error in errors if error)[:180]
    if "tesseract is not installed" in detail or "not in your PATH" in detail:
        raise AppException("服务器未安装 Tesseract OCR，暂时无法导入图片简历。请安装 tesseract 与中文语言包后重试，或改用 PDF/Word 导入", 503)
    message = "图片简历 OCR 识别失败，请确认图片清晰、文字方向正确，或改用 PDF/Word 导入"
    if detail:
        message = f"{message}（OCR 详情：{detail}）"
    raise AppException(message, 400)


def _file_suffix(file: UploadFile) -> str:
    return Path(file.filename or "resume").suffix.lower()


def extract_resume_text_from_upload(file: UploadFile) -> str:
    filename = file.filename or "resume"
    suffix = _file_suffix(file)
    if suffix not in SUPPORTED_EXTENSIONS:
        raise AppException("仅支持 PDF、Word(.docx)、图片、TXT/Markdown，或 ResumeFlow 导出的 .json 简历导入", 400)

    data = read_limited_upload(file, MAX_RESUME_UPLOAD_BYTES, "单个导入文件不能超过 10 MB")
    if not data:
        raise AppException("上传文件为空", 400)

    if suffix == ".pdf":
        text = _extract_pdf(data)
    elif suffix == ".docx":
        text = _extract_docx(data)
    elif suffix in {".txt", ".md"}:
        text = data.decode("utf-8", "ignore")
    else:
        text = _extract_image(data)

    text = _clean_text(text)
    if len(text) < 20:
        raise AppException("没有识别到可导入的简历内容，请确认文件清晰且包含文本", 400)
    return text[:30000]


def extract_resume_text_from_uploads(files: list[UploadFile]) -> str:
    actual_files = [file for file in files if file and file.filename]
    if not actual_files:
        raise AppException("请上传要导入的简历文件", 400)

    if len(actual_files) == 1:
        return extract_resume_text_from_upload(actual_files[0])

    if len(actual_files) > MAX_IMPORT_IMAGES:
        raise AppException(f"一次最多同时导入 {MAX_IMPORT_IMAGES} 张图片简历", 400)

    invalid_files = [file.filename or "未知文件" for file in actual_files if _file_suffix(file) not in IMAGE_EXTENSIONS]
    if invalid_files:
        raise AppException("多文件导入仅支持多张图片。PDF、Word、TXT/Markdown 请单独上传", 400)

    parts: list[str] = []
    for index, file in enumerate(actual_files, start=1):
        data = read_limited_upload(file, MAX_RESUME_UPLOAD_BYTES, "单张图片不能超过 10 MB")
        if not data:
            continue
        text = _clean_text(_extract_image(data))
        if text:
            parts.append(f"第 {index} 张图片（{file.filename or '未命名图片'}）识别内容：\n{text}")

    merged_text = _clean_text("\n\n".join(parts))
    if len(merged_text) < 20:
        raise AppException("没有识别到可导入的简历内容，请确认图片清晰、文字方向正确，或改用 PDF/Word 导入", 400)
    return merged_text[:30000]
