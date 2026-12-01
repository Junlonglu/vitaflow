from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.response import success
from app.core.security import get_current_user
from app.core.template_config import normalize_template_config
from app.models.ai_chat import AiChatMessage
from app.models.ai_task import AiTask
from app.models.user import User
from app.schemas.resume import (
    ResumeCreate,
    ResumeDuplicateRequest,
    ResumeOut,
    ResumePreviewRequest,
    ResumeShareUpdate,
    ResumeUpdate,
    ResumeVersionCreate,
    ResumeVersionDetailOut,
    ResumeVersionRestoreRequest,
    ResumeVersionSummaryOut,
    default_template_config,
)
from app.schemas.resume_starter import ResumeStarterCreateRequest
from app.services.ai.token_usage import build_token_usage, estimate_tokens
from app.services.ai_config_service import AiRuntimeConfig, get_active_ai_config, resolve_multimodal_import_config
from app.services.ai_service_client import ai_service_task_result_sync
from app.services.resume_normalization import normalize_resume_data
from app.services.flow_points_service import precheck_flow_points, settle_task_flow_points
from app.services.ai_task_service import (
    BILLING_BILLED,
    BILLING_FAILED,
    BILLING_UNBILLED,
    TASK_FAILED,
    TASK_PENDING,
    TASK_SUCCESS,
    finish_ai_task,
    settle_task_billing,
    task_lease_deadline,
)
from app.services.preview_service import render_resume_html
from app.services.pdf_export_service import ResumeRenderSource, get_pdf_path
from app.services.resume_import_service import (
    MAX_JSON_IMPORT_BYTES,
    derive_imported_resume_title,
    prepare_resume_import_input,
    read_limited_upload,
)
from app.services.resume_json_export import import_resume_from_json
from app.services.resume_locale import detect_resume_language, normalize_resume_language
from app.services.resume_service import (
    DEFAULT_RESUME_SORT,
    RESUME_SORTS,
    create_resume,
    create_version,
    delete_resume,
    duplicate_resume,
    get_resume,
    get_version,
    list_resumes,
    list_versions,
    restore_version,
    update_resume,
)
from app.services.resume_starter_render import create_resume_from_starter
from app.services.resume_share_service import (
    format_share_time,
    generate_share_token,
    normalize_custom_share_token,
    normalize_expire_time,
    share_is_expired,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _mark_import_task_failed(db: Session, task: AiTask | None, message: str) -> None:
    if not task:
        return
    if task.status == TASK_SUCCESS:
        # 内容已经交付给用户了，只是后续步骤（如结算）出错：只记「账目待核」，
        # 不改写执行结果，否则看板成功率会把这类回合算成失败（RF-017）。
        task.billing_status = BILLING_FAILED
        task.error_message = message
        db.add(task)
        db.commit()
        return
    finish_ai_task(db, task, TASK_FAILED, error_message=message)


@router.get("")
def list_my_resumes(
    page: int = Query(1, ge=1),
    page_size: int = Query(8, ge=1, le=48),
    keyword: str | None = Query(None, max_length=50),
    sort: str = Query("updated"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resolved_sort = sort if sort in RESUME_SORTS else DEFAULT_RESUME_SORT
    items, total = list_resumes(db, current_user.id, page, page_size, keyword=keyword, sort=resolved_sort)
    return success(
        {
            "items": [ResumeOut.model_validate(item).model_dump() for item in items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "keyword": (keyword or "").strip() or None,
            "sort": resolved_sort,
        }
    )


@router.post("")
def create(payload: ResumeCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # 仅在新建空白/默认简历（调用方未显式传入 resume_data）时预填默认个人信息，
    # 避免 AI 生成或显式提交的数据在撞名（如 Elliot）时被误覆盖。
    prefill_basics = "resume_data" not in payload.model_fields_set
    return success(
        ResumeOut.model_validate(
            create_resume(
                db,
                current_user.id,
                payload,
                request_id=payload.request_id,
                prefill_basics=prefill_basics,
            )
        ).model_dump()
    )


@router.post("/from-starter")
def create_from_starter(
    payload: ResumeStarterCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = create_resume_from_starter(db, current_user.id, payload.starter_id, payload.level_id, payload.template_id)
    return success(ResumeOut.model_validate(resume).model_dump())


@router.post("/import-file")
def import_resume_file(
    files: list[UploadFile] = File(...),
    template_id: str = Form("tech"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task: AiTask | None = None
    try:
        upload_files = files if isinstance(files, list) else [files]
        # 导出的 JSON 本身已是结构化简历，直接回填：不走 AI 解析、不预检积分、不建 AiTask。
        single = upload_files[0] if len(upload_files) == 1 else None
        if single is not None and Path(single.filename or "").suffix.lower() == ".json":
            raw_json = read_limited_upload(single, MAX_JSON_IMPORT_BYTES, "JSON 简历文件不能超过 2 MB")
            resume, warnings = import_resume_from_json(
                db,
                current_user.id,
                raw_json,
                single.filename or "导入简历",
                template_id,
            )
            message = "；".join(["导入成功", *warnings])
            out = ResumeOut.model_validate(resume).model_dump()
            if warnings:
                out["import_warnings"] = warnings
            return success(out, message)

        vision_config_cache: list[AiRuntimeConfig | None] = []

        def _check_multimodal() -> bool:
            if not vision_config_cache:
                try:
                    active = get_active_ai_config(db)
                    vision_config_cache.append(resolve_multimodal_import_config(db, active))
                except AppException:
                    vision_config_cache.append(None)
            return vision_config_cache[0] is not None

        import_input = prepare_resume_import_input(upload_files, supports_multimodal=_check_multimodal)
        text = import_input.text
        images = import_input.images
        filenames = import_input.filenames
        display_filename = import_input.display_filename
        detected_language = detect_resume_language(text) if text else "zh-CN"
        payload: dict[str, Any] = {
            "filename": display_filename,
            "resume_text": text,
            "template_id": template_id,
            "language": detected_language,
        }
        if images:
            payload["has_images"] = True
        request_tokens = estimate_tokens(payload) + len(images) * 1200
        precheck_flow_points(db, current_user, "import_resume", input_tokens=request_tokens)

        ai_config = (vision_config_cache[0] if images and vision_config_cache and vision_config_cache[0] else None) or get_active_ai_config(db)
        task = AiTask(
            user_id=current_user.id,
            task_type="import_resume",
            status=TASK_PENDING,
            billing_status=BILLING_UNBILLED,
            expires_at=task_lease_deadline(),
            model_name=ai_config.model_ref or ai_config.name,
            input_data={
                "source": "import_file",
                "source_mode": import_input.source_mode,
                "filename": display_filename,
                "filenames": filenames,
                "template_id": template_id,
                "text_length": len(text),
                "image_count": len(images),
                "model": ai_config.model_ref or ai_config.name,
                "model_config_id": ai_config.id,
                "model_name": ai_config.name,
                "request_input_tokens": request_tokens,
            },
        )
        db.add(task)
        db.commit()
        task_id = task.id
        model_ref = ai_config.model_ref
        # 释放连接池连接：避免 60-180s AI 导入期间占住数据库连接造成池耗尽。
        db.rollback()

        # One-shot task via the Node AI service (ticket 09): the service parses
        # the model JSON and echoes real token usage on the result, so the task
        # settles synchronously without the LangChain token tracker.
        result, usage_entries = ai_service_task_result_sync(
            "import_resume",
            payload,
            model_ref=model_ref,
            images=images or None,
        )
        task = db.get(AiTask, task_id) or task
        if not isinstance(result.get("resume_data"), dict):
            raise AppException("AI 返回的导入结果缺少 resume_data", 502)
        raw_language = result.get("language")
        if not raw_language:
            raw_language = (
                detected_language
                if text
                else detect_resume_language(json.dumps(result["resume_data"], ensure_ascii=False))
            )
        result_language = normalize_resume_language(raw_language)
        result["resume_data"] = normalize_resume_data(
            result["resume_data"], {**payload, "language": result_language}
        )
        token_usage = build_token_usage(
            sum(int(item.get("input_tokens") or 0) for item in usage_entries),
            sum(int(item.get("output_tokens") or 0) for item in usage_entries),
            usage_entries,
            estimated=False,
        )
        template_id = str(template_id or result.get("template_id") or "tech")
        template_config = default_template_config(template_id)

        resume = create_resume(
            db,
            current_user.id,
            ResumeCreate(
                title=derive_imported_resume_title(result["resume_data"], display_filename or "导入简历", result_language),
                language=result_language,
                template_id=template_id,
                resume_data=result["resume_data"],
                template_config=template_config,
            ),
            prefill_basics=False,
        )
        task.resume_id = resume.id
        task.status = TASK_SUCCESS
        # 终态不再需要租约；结算紧接着做，中间挂掉会由清扫器补账。
        task.expires_at = None
        task.output_data = result
        task.tokens_used = int(token_usage.get("total_tokens") or 0)
        task.input_data = {**(task.input_data or {}), "token_usage": token_usage}
        db.add(task)
        db.commit()
        db.refresh(task)
        # 简历已落库交付：走容错结算 settle_task_billing，结算失败只记 BILLING_FAILED，
        # 不向前端抛错以免用户重试制造重复简历。
        settle_task_billing(db, task)
        db.refresh(resume)
        return success(ResumeOut.model_validate(resume).model_dump(), "导入成功")
    except AppException as exc:
        _mark_import_task_failed(db, task, exc.message)
        raise
    except Exception as exc:
        raw_message = str(exc).strip() or "请稍后重试"
        _mark_import_task_failed(db, task, raw_message)
        public_message = "请稍后重试" if settings.is_production else raw_message
        raise AppException(f"简历导入失败：{public_message}", 400) from exc


@router.get("/{resume_id}")
def detail(resume_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return success(ResumeOut.model_validate(get_resume(db, current_user.id, resume_id)).model_dump())


@router.put("/{resume_id}")
def update(resume_id: int, payload: ResumeUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return success(ResumeOut.model_validate(update_resume(db, current_user.id, resume_id, payload)).model_dump())


@router.delete("/{resume_id}")
def remove(resume_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    delete_resume(db, current_user.id, resume_id)
    return success(True)


@router.post("/{resume_id}/duplicate")
def duplicate(
    resume_id: int,
    payload: ResumeDuplicateRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    title = payload.title if payload else None
    request_id = payload.request_id if payload else None
    return success(
        ResumeOut.model_validate(
            duplicate_resume(db, current_user.id, resume_id, title, request_id=request_id)
        ).model_dump()
    )


def _version_summary(version) -> dict[str, Any]:
    """列表项：template_id 从 template_config 里取，老快照缺这个键时留空。"""
    return ResumeVersionSummaryOut(
        id=version.id,
        reason=version.reason or "版本快照",
        source=version.source or "manual",
        template_id=str((version.template_config or {}).get("template_id") or ""),
        size_bytes=int(version.size_bytes or 0),
        revision=int(getattr(version, "revision", 0) or 0),
        create_time=version.create_time,
    ).model_dump()


@router.get("/{resume_id}/versions")
def list_resume_versions(
    resume_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items, total = list_versions(db, current_user.id, resume_id, page, page_size)
    return success(
        {
            "items": [_version_summary(item) for item in items],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("/{resume_id}/versions")
def version(resume_id: int, payload: ResumeVersionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    item, created = create_version(db, current_user.id, resume_id, payload.reason)
    # created=False：内容与上一版逐字节相同，复用旧快照，前端据此提示「没有变化」。
    return success({"id": item.id, "created": created}, "已保存为版本" if created else "内容与上一版一致，未新增版本")


@router.get("/{resume_id}/versions/{version_id}")
def version_detail(
    resume_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = get_version(db, current_user.id, resume_id, version_id)
    return success(
        ResumeVersionDetailOut(
            **_version_summary(item),
            resume_data=item.resume_data,
            template_config=item.template_config,
        ).model_dump()
    )


@router.get("/{resume_id}/versions/{version_id}/preview-html", response_class=HTMLResponse)
def version_preview_html(
    resume_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = get_resume(db, current_user.id, resume_id)
    version = get_version(db, current_user.id, resume_id, version_id)
    # 用版本自己的模板配置渲染：拿当前简历的 template_id 会串模板，
    # 对比时看到的就不是「当时的简历」。config 会插进 <style>，先过白名单
    # （老快照可能写于规范化上线之前）。
    config = normalize_template_config(version.template_config or {})
    template_id = str(config.get("template_id") or resume.template_id)
    config["template_id"] = template_id
    version_language = getattr(version, "language", None) or resume.language
    html = render_resume_html(version.resume_data, template_id, config, version_language)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.post("/{resume_id}/versions/{version_id}/restore")
def restore_resume_version(
    resume_id: int,
    version_id: int,
    payload: ResumeVersionRestoreRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = restore_version(
        db,
        current_user.id,
        resume_id,
        version_id,
        expected_update_time=payload.expected_update_time if payload else None,
        expected_revision=payload.expected_revision if payload else None,
    )
    return success(ResumeOut.model_validate(resume).model_dump(), "已恢复到该版本")


def _share_data(resume) -> dict[str, Any]:
    active = bool(resume.share_enabled and resume.share_token and not share_is_expired(resume.share_expire_time))
    return {
        "enabled": bool(resume.share_enabled),
        "active": active,
        "token": resume.share_token if resume.share_enabled else None,
        "path": f"/share/{resume.share_token}" if resume.share_enabled and resume.share_token else None,
        "expire_time": format_share_time(resume.share_expire_time),
        "created_time": format_share_time(resume.share_created_time),
        "mask_sensitive": bool(resume.share_mask_sensitive),
    }


@router.get("/{resume_id}/share")
def get_share_settings(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = get_resume(db, current_user.id, resume_id)
    return success(_share_data(resume))


@router.put("/{resume_id}/share")
def update_share_settings(
    resume_id: int,
    payload: ResumeShareUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = get_resume(db, current_user.id, resume_id)
    expire_time = normalize_expire_time(payload.expire_time)
    if payload.enabled and expire_time and expire_time <= datetime.now():
        raise AppException("分享有效期必须晚于当前时间", 400)
    custom_token = normalize_custom_share_token(db, payload.custom_token, resume.id) if payload.custom_token is not None else None
    if payload.enabled and custom_token:
        if custom_token != resume.share_token:
            resume.share_token = custom_token
            resume.share_created_time = datetime.now()
    elif payload.enabled and (not resume.share_token or payload.regenerate_token):
        resume.share_token = generate_share_token(db)
        resume.share_created_time = datetime.now()
    resume.share_enabled = payload.enabled
    resume.share_mask_sensitive = payload.mask_sensitive
    resume.share_expire_time = expire_time if payload.enabled else resume.share_expire_time
    db.add(resume)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppException("该自定义分享链接已被占用，请更换后重试", 409) from exc
    db.refresh(resume)
    return success(_share_data(resume), "分享设置已更新")


@router.get("/{resume_id}/preview-html", response_class=HTMLResponse)
def preview_html(
    resume_id: int,
    message_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = get_resume(db, current_user.id, resume_id)
    data = resume.resume_data
    # 审阅模式：有 pending 提案时渲染「应用后效果」；message 不满足条件则静默回退当前数据
    if message_id is not None:
        message = db.get(AiChatMessage, message_id)
        if (
            message
            and message.user_id == current_user.id
            and message.resume_id == resume.id
            and message.action_status == "pending"
            and message.optimized_resume_data
        ):
            data = message.optimized_resume_data
    # 渲染需要的四个值先取成普通对象，再结束只读事务：模板渲染虽比 Chromium 快，
    # 但它仍在请求事务窗口内，连接池紧张时每一秒都在加重排队（RF-053）。
    template_id, template_config, language = (
        resume.template_id,
        resume.template_config,
        resume.language,
    )
    db.rollback()
    html = render_resume_html(data, template_id, template_config, language)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.post("/{resume_id}/preview-html", response_class=HTMLResponse)
def preview_html_by_data(
    resume_id: int,
    payload: ResumePreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resume = get_resume(db, current_user.id, resume_id)
    # 标题是内容的一部分（翻译后的标题不能被 locale 重置），规范化后原样保留
    data = deepcopy(payload.resume_data)
    titles_in = deepcopy((data.get("layout") or {}).get("section_titles"))
    data = normalize_resume_data(data, {"language": resume.language})
    if isinstance(titles_in, dict) and titles_in:
        data.setdefault("layout", {})["section_titles"] = {**data.get("layout", {}).get("section_titles", {}), **titles_in}
    template_id, template_config, language = (
        resume.template_id,
        resume.template_config,
        resume.language,
    )
    db.rollback()
    html = render_resume_html(data, template_id, template_config, language)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.get("/{resume_id}/preview-pdf")
def preview_pdf(resume_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    resume = get_resume(db, current_user.id, resume_id)
    source = ResumeRenderSource.from_resume(resume)
    # Chromium 首次渲染要 5–60s。先结束只读事务把连接还回池里，否则 15 个并发
    # 预览就能占满整个池，健康检查也跟着排队（RF-053）。
    db.rollback()
    path = get_pdf_path(source)
    return FileResponse(path, media_type="application/pdf", headers={"Cache-Control": "no-store"})
