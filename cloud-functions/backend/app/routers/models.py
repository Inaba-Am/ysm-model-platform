"""模型登记/更新、版本、封面、授权管理、玩家模型列表与受控下载。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError

from ..deps import AppSettings, CurrentUser, DbSession, OptionalUser, require_author_or_admin
from ..models import (
    DEFAULT_MODEL_VERSION,
    Authorization,
    Model,
    ModelVersion,
    User,
    utcnow,
)
from ..schemas import (
    AuthorizationCreate,
    AuthorizationOut,
    AuthorizedModelCardOut,
    AuthorizedModelOut,
    ConfirmationRequest,
    DirectUploadCancelIn,
    DirectUploadCompleteIn,
    DirectUploadUrlIn,
    DirectUploadUrlOut,
    MessageOut,
    ModelOut,
    ModelUpdate,
    ModelVersionOut,
    UrlModelCreate,
)
from ..services.lifecycle import (
    LifecycleError,
    authorization_is_effective,
    cancel_authorization_revoke,
    cancel_model_delete,
    model_is_downloadable,
    request_authorization_revoke,
    request_model_delete,
)
from ..services.authorization_limits import (
    authorization_limit_detail,
    authorization_limit_guard,
    count_active_authorizations,
    get_max_authorizations_per_player,
)
from ..services.confirmation import ensure_confirmation
from ..services.duplicates import (
    duplicate_error_detail,
    duplicate_fields_for_admin,
    duplicate_fields_for_author,
)
from ..services.model_versions import (
    add_current_version,
    apply_version_retention,
    ensure_current_version,
    sync_current_version_metadata,
)
from ..services.object_storage import (
    R2ObjectStorage,
    generate_model_upload_key,
    get_object_storage,
    is_valid_model_upload_key,
)
from ..services.notifications import notify, notify_authorization
from ..services.platform_policy import (
    get_cover_upload_limit,
    get_model_upload_limit,
    get_version_retention,
)
from ..services.profiles import user_display_name
from ..services.settings_service import DUPLICATE_SHA256_BLOCK_UPLOAD, get_bool_setting
from ..services.storage import (
    COVER_MEDIA_TYPES,
    EmptyUploadError,
    InvalidUploadError,
    RemoteHashError,
    StorageError,
    UploadedObjectNotFoundError,
    UploadTooLargeError,
    hash_remote_file,
    validate_model_filename,
)
from ..services.storage_config import (
    COVERS_DIR,
    MODELS_DIR,
    StorageConfigError,
)
from ..utils import (
    clean_model_creator,
    clean_model_description,
    clean_model_name,
    clean_model_source,
    clean_model_version,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models", tags=["模型"])

ManagerUser = Annotated[User, Depends(require_author_or_admin)]

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
PLACEHOLDER_COVER_PATH = "/admin/cover-placeholder.svg"


# ----------------------------- 内部工具 -----------------------------


def _display_name(user: User | None) -> str | None:
    if user is None:
        return None
    return user_display_name(user)


def _author_name(db: DbSession, model: Model) -> str | None:
    return _display_name(db.get(User, model.author_id))


def _download_url_for(request: Request, model: Model) -> str:
    if model.source_type == "url":
        return model.download_url or ""
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/models/{model.id}/download"


def _cover_url_for(request: Request, model: Model) -> str:
    # 统一返回同源相对地址，避免云函数 / 反向代理下生成错误主机的绝对 URL。
    if model.cover_image_path:
        return f"/api/models/{model.id}/cover"
    return PLACEHOLDER_COVER_PATH


def _effective_auth_count(db: DbSession, model_id: int) -> int:
    now = utcnow()
    rows = db.scalars(select(Authorization).where(Authorization.model_id == model_id)).all()
    return sum(1 for row in rows if authorization_is_effective(row, now))


def _to_model_out(
    request: Request, db: DbSession, model: Model, *, duplicate_data: dict | None = None
) -> ModelOut:
    author = db.get(User, model.author_id)
    duplicate_data = duplicate_data or {}
    return ModelOut(
        id=model.id,
        author_id=model.author_id,
        author_name=user_display_name(author) if author else None,
        author_display_name=user_display_name(author) if author else None,
        author_minecraft_name=author.minecraft_name if author else None,
        author_verified_badge=author.verified_badge if author else None,
        author_bio=author.bio if author else None,
        author_avatar_url=author.avatar_url if author else None,
        name=model.name,
        description=model.description or "",
        version=model.version or DEFAULT_MODEL_VERSION,
        model_creator=model.model_creator,
        model_source=model.model_source,
        source_type=model.source_type,
        download_url=_download_url_for(request, model),
        sha256_hash=model.sha256_hash,
        file_size=model.file_size,
        is_public=bool(model.is_public),
        cover_image_path=model.cover_image_path,
        cover_image_url=_cover_url_for(request, model),
        status=model.status,
        delete_after=model.delete_after,
        purge_after=model.purge_after,
        created_at=model.created_at,
        updated_at=model.updated_at or model.created_at,
        authorization_count=_effective_auth_count(db, model.id),
        duplicate_sha256=bool(duplicate_data.get("duplicate_sha256", False)),
        duplicate_warning=duplicate_data.get("duplicate_warning"),
        duplicate_count=int(duplicate_data.get("duplicate_count", 0)),
        duplicate_models=duplicate_data.get("duplicate_models", []),
    )


def _get_model(db: DbSession, model_id: int) -> Model:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    return model


def _ensure_owner_or_admin(user: User, model: Model) -> None:
    if user.role == "admin" or model.author_id == user.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能管理自己的模型")


def _raise_lifecycle(exc: LifecycleError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    ) from exc


def _parse_form_metadata(
    *,
    name: str | None,
    description: str | None,
    version: str | None,
    model_creator: str | None = None,
    model_source: str | None = None,
) -> dict[str, str | None]:
    cleaned: dict[str, str | None] = {}
    try:
        if name is not None:
            cleaned["name"] = clean_model_name(name)
        if description is not None:
            cleaned["description"] = clean_model_description(description)
        if version is not None:
            cleaned["version"] = clean_model_version(version)
        if model_creator is not None:
            cleaned["model_creator"] = clean_model_creator(model_creator)
        if model_source is not None:
            cleaned["model_source"] = clean_model_source(model_source)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return cleaned


async def _resolve_remote_hash(
    *, url: str, sha256: str | None, file_size: int | None, db: DbSession, settings: AppSettings
) -> tuple[str, int]:
    """与阶段一一致：哈希或大小缺一时流式读取外链（上限使用后台配置的模型上限）。"""

    if sha256 is not None and file_size is not None:
        return sha256, file_size
    if not settings.remote_hash_enabled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="服务器已关闭远程哈希计算，请同时提供 sha256_hash 与 file_size",
        )
    try:
        fetched_sha, fetched_size = await hash_remote_file(
            url,
            max_bytes=get_model_upload_limit(db, settings),
            timeout_seconds=settings.remote_hash_timeout_seconds,
        )
    except RemoteHashError as exc:
        logger.warning("remote hash failed url=%s reason=%s", url, exc)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if sha256 is not None and sha256 != fetched_sha:
        logger.warning("remote hash mismatch url=%s", url)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="提供的 sha256_hash 与远程文件实际内容不一致",
        )
    return fetched_sha, fetched_size


def _apply_unpublish_choice(
    db: DbSession,
    model: Model,
    *,
    was_public: bool,
    action: str | None,
    mode: str,
    actor_id: int,
) -> None:
    """公开 → 不公开时必须选择 keep（保留已有授权）或 revoke（撤销已有授权）。"""

    if not was_public or model.is_public:
        return
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="取消公开时必须选择保留已有授权（keep）或撤销已有授权（revoke）",
        )
    if action != "revoke":
        return
    now = utcnow()
    for auth in db.scalars(select(Authorization).where(Authorization.model_id == model.id)).all():
        if not authorization_is_effective(auth, now):
            continue
        if auth.status == "pending_revoke" and mode == "buffer":
            continue
        try:
            request_authorization_revoke(
                db, auth, model, actor_id=actor_id, mode=mode, reason="unpublish"
            )
        except LifecycleError:
            if mode == "buffer" and auth.status == "pending_revoke":
                continue
            raise


def _commit_with_lifecycle(db: DbSession, *, action: str) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("模型写入失败 action=%s", action)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None


def _run_retention(db: DbSession, model: Model, settings: AppSettings) -> None:
    storage = get_object_storage(db, settings)
    apply_version_retention(
        db,
        model,
        get_version_retention(db),
        getattr(storage, "storage_root", None),
        settings.upload_dir,
        storage=storage,
    )
    db.commit()


# ----------------------------- 登记外链 / 上传本体 -----------------------------


@router.post("", response_model=ModelOut, status_code=status.HTTP_201_CREATED)
async def register_url_model(
    payload: UrlModelCreate,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> ModelOut:
    sha256, file_size = await _resolve_remote_hash(
        url=payload.url,
        sha256=payload.sha256_hash,
        file_size=payload.file_size,
        db=db,
        settings=settings,
    )
    duplicate_data = duplicate_fields_for_author(db, sha256)
    duplicate_blocked = get_bool_setting(db, DUPLICATE_SHA256_BLOCK_UPLOAD, False)
    if duplicate_data["duplicate_sha256"] and (duplicate_blocked or not payload.confirm_duplicate):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=duplicate_error_detail(duplicate_data["duplicate_models"], blocked=duplicate_blocked),
        )
    now = utcnow()
    model = Model(
        author_id=user.id,
        name=payload.name,
        description=payload.description,
        version=payload.version,
        model_creator=payload.model_creator,
        model_source=payload.model_source,
        is_public=payload.is_public,
        source_type="url",
        download_url=payload.url,
        local_path=None,
        sha256_hash=sha256,
        file_size=file_size,
        status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(model)
    try:
        db.flush()
        ensure_current_version(db, model)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("保存外链模型失败 author_id=%s", user.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None
    db.refresh(model)
    logger.info(
        "model registered id=%s author_id=%s source=url public=%s size=%s",
        model.id,
        user.id,
        model.is_public,
        model.file_size,
    )
    return _to_model_out(request, db, model, duplicate_data=duplicate_data)


@router.post("/upload", response_model=ModelOut, status_code=status.HTTP_201_CREATED)
async def upload_model_file(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    name: Annotated[str, Form()],
    is_public: Annotated[bool, Form()],
    file: Annotated[UploadFile, File()],
    description: Annotated[str, Form()] = "",
    version: Annotated[str, Form()] = DEFAULT_MODEL_VERSION,
    model_creator: Annotated[str | None, Form()] = None,
    model_source: Annotated[str | None, Form()] = None,
    confirm_duplicate: Annotated[bool, Form()] = False,
) -> ModelOut:
    cleaned = _parse_form_metadata(
        name=name,
        description=description,
        version=version,
        model_creator=model_creator,
        model_source=model_source,
    )
    try:
        storage = get_object_storage(db, settings)
        storage.prepare()
    except StorageConfigError as exc:
        await file.close()
        logger.error("upload storage unavailable: %s", exc)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"存储不可用：{exc}") from exc

    limit = get_model_upload_limit(db, settings)
    try:
        stored = await storage.store_model(file, limit)
    except UploadTooLargeError as exc:
        logger.warning("upload rejected author_id=%s reason=too_large", user.id)
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidUploadError as exc:
        logger.warning("upload rejected author_id=%s reason=invalid_format", user.id)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except EmptyUploadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    finally:
        await file.close()

    relative_path = f"{MODELS_DIR}/{stored.stored_name}"
    duplicate_data = duplicate_fields_for_author(db, stored.sha256)
    duplicate_blocked = get_bool_setting(db, DUPLICATE_SHA256_BLOCK_UPLOAD, False)
    if duplicate_data["duplicate_sha256"] and (duplicate_blocked or not confirm_duplicate):
        try:
            storage.delete(relative_path)
        except Exception:
            logger.exception("清理重复上传被拒的新对象失败 stored=%s", relative_path)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=duplicate_error_detail(duplicate_data["duplicate_models"], blocked=duplicate_blocked),
        )
    now = utcnow()
    model = Model(
        author_id=user.id,
        name=cleaned["name"],
        description=cleaned.get("description", ""),
        version=cleaned.get("version", DEFAULT_MODEL_VERSION),
        model_creator=cleaned.get("model_creator"),
        model_source=cleaned.get("model_source"),
        is_public=is_public,
        source_type="upload",
        download_url=None,
        local_path=relative_path,
        sha256_hash=stored.sha256,
        file_size=stored.file_size,
        status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(model)
    try:
        db.flush()
        ensure_current_version(db, model)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("保存上传模型记录失败 author_id=%s stored=%s", user.id, stored.stored_name)
        storage.delete(relative_path)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None
    db.refresh(model)
    logger.info(
        "model uploaded id=%s author_id=%s public=%s size=%s stored=%s",
        model.id,
        user.id,
        model.is_public,
        model.file_size,
        relative_path,
    )
    return _to_model_out(request, db, model, duplicate_data=duplicate_data)


# ----------------------------- R2 预签名直传（大文件） -----------------------------


def _direct_upload_storage(db: DbSession, settings: AppSettings) -> R2ObjectStorage:
    try:
        storage = get_object_storage(db, settings)
    except StorageConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "storage_unavailable", "message": f"存储不可用：{exc}"},
        ) from exc
    if not isinstance(storage, R2ObjectStorage):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "direct_upload_unavailable",
                "message": "当前存储未启用 R2 预签名直传，请使用普通上传入口",
            },
        )
    return storage


@router.post("/upload-url", response_model=DirectUploadUrlOut)
def create_direct_upload_url(
    payload: DirectUploadUrlIn,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> DirectUploadUrlOut:
    """申请 R2 短时预签名 PUT；模型文件本体不经过云函数。"""

    try:
        validate_model_filename(payload.filename)
    except InvalidUploadError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    limit = get_model_upload_limit(db, settings)
    if payload.file_size > limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"模型文件超过大小上限 {limit} 字节（{limit / (1024 * 1024):g} MB）",
        )
    if payload.model_id is not None:
        model = _get_model(db, payload.model_id)
        _ensure_owner_or_admin(user, model)
    storage = _direct_upload_storage(db, settings)
    key = generate_model_upload_key()
    upload_url = storage.presigned_upload_url(key)
    if not upload_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "upload_url_unavailable", "message": "生成 R2 直传地址失败，请稍后重试"},
        )
    return DirectUploadUrlOut(
        upload_url=upload_url,
        upload_key=key,
        key=key,
        expires_in=storage.upload_presign_ttl_seconds,
        method="PUT",
        max_upload_bytes=limit,
    )


@router.post("/upload-complete", response_model=ModelOut)
def complete_direct_upload(
    payload: DirectUploadCompleteIn,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> ModelOut:
    """校验 R2 中直传对象的大小 / SHA-256 / YSGP 文件头，然后登记新模型或更新文件。"""

    key = payload.upload_key
    if not is_valid_model_upload_key(key):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="上传对象 key 不合法")

    model: Model | None = None
    creating = payload.model_id is None
    if creating:
        if payload.name is None or payload.is_public is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="直接上传登记模型必须提供 name 与 is_public",
            )
        cleaned = _parse_form_metadata(
            name=payload.name,
            description=payload.description,
            version=payload.version,
            model_creator=payload.model_creator,
            model_source=payload.model_source,
        )
        was_public = False
        new_is_public = bool(payload.is_public)
    else:
        model = _get_model(db, payload.model_id)
        _ensure_owner_or_admin(user, model)
        if model.status == "taken_down" and payload.is_public is True:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "model_taken_down", "message": "模型已被管理员下架，不能自行重新公开"},
            )
        cleaned = _parse_form_metadata(
            name=payload.name,
            description=payload.description,
            version=payload.version,
        )
        for field in ("model_creator", "model_source"):
            if field in payload.model_fields_set:
                cleaned[field] = getattr(payload, field)
        was_public = bool(model.is_public)
        new_is_public = was_public if payload.is_public is None else payload.is_public
        if was_public and not new_is_public and payload.unpublish_authorization_action is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="取消公开时必须选择保留已有授权（keep）或撤销已有授权（revoke）",
            )
        if was_public and not new_is_public and payload.unpublish_authorization_action == "revoke":
            ensure_confirmation(
                payload.confirmation,
                action="取消公开并撤销已有授权",
                object_names=(model.name, model.id),
                require_name=True,
                require_immediate=payload.unpublish_revoke_mode == "immediate",
                name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
            )

    # 一个对象 key 只能绑定一个模型，避免删除 / 版本清理时互相影响
    in_use_query = select(Model.id).where(Model.local_path == key)
    if model is not None:
        in_use_query = in_use_query.where(Model.id != model.id)
    if db.scalar(in_use_query.limit(1)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "upload_key_in_use", "message": "上传对象已被其他模型占用，请重新上传"},
        )

    storage = _direct_upload_storage(db, settings)
    limit = get_model_upload_limit(db, settings)
    try:
        stored = storage.verify_uploaded_model(
            key,
            max_bytes=limit,
            expected_sha256=payload.sha256,
            expected_size=payload.file_size,
        )
    except UploadedObjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "upload_not_found", "message": str(exc)},
        ) from exc
    except UploadTooLargeError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc
    except InvalidUploadError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except StorageError as exc:
        logger.error("direct upload verification failed key=%s error=%s", key, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="校验上传对象失败，请稍后重试",
        ) from exc

    duplicate_data = duplicate_fields_for_author(
        db, stored.sha256, exclude_model_id=model.id if model is not None else None
    )
    duplicate_blocked = get_bool_setting(db, DUPLICATE_SHA256_BLOCK_UPLOAD, False)
    if duplicate_data["duplicate_sha256"] and (duplicate_blocked or not payload.confirm_duplicate):
        # 保留对象：前端确认重复后可对同一个 upload_key 重试 complete，无需再次上传
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=duplicate_error_detail(duplicate_data["duplicate_models"], blocked=duplicate_blocked),
        )

    now = utcnow()
    if creating:
        model = Model(
            author_id=user.id,
            name=cleaned["name"],
            description=cleaned.get("description", ""),
            version=cleaned.get("version", DEFAULT_MODEL_VERSION),
            model_creator=cleaned.get("model_creator"),
            model_source=cleaned.get("model_source"),
            is_public=new_is_public,
            source_type="upload",
            download_url=None,
            local_path=key,
            sha256_hash=stored.sha256,
            file_size=stored.file_size,
            status="active",
            created_at=now,
            updated_at=now,
        )
        db.add(model)
        try:
            db.flush()
            ensure_current_version(db, model)
            db.commit()
        except Exception:
            db.rollback()
            storage.delete(key)
            logger.exception("保存直传模型记录失败 author_id=%s key=%s", user.id, key)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败"
            ) from None
        db.refresh(model)
        logger.info(
            "model direct upload registered id=%s author_id=%s public=%s size=%s",
            model.id,
            user.id,
            model.is_public,
            model.file_size,
        )
        return _to_model_out(request, db, model, duplicate_data=duplicate_data)

    try:
        ensure_current_version(db, model)
        if "name" in cleaned:
            model.name = cleaned["name"]
        if "description" in cleaned:
            model.description = cleaned["description"]
        if "version" in cleaned:
            model.version = cleaned["version"]
        if "model_creator" in cleaned:
            model.model_creator = cleaned["model_creator"]
        if "model_source" in cleaned:
            model.model_source = cleaned["model_source"]
        model.is_public = new_is_public
        model.source_type = "upload"
        model.download_url = None
        model.local_path = key
        model.sha256_hash = stored.sha256
        model.file_size = stored.file_size
        model.updated_at = now
        add_current_version(db, model, now)
        _apply_unpublish_choice(
            db,
            model,
            was_public=was_public,
            action=payload.unpublish_authorization_action,
            mode=payload.unpublish_revoke_mode,
            actor_id=user.id,
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        storage.delete(key)
        _raise_lifecycle(exc)
    except Exception:
        db.rollback()
        storage.delete(key)
        logger.exception("保存直传模型文件更新失败 model_id=%s key=%s", model.id, key)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败"
        ) from None
    db.refresh(model)
    _run_retention(db, model, settings)
    logger.info(
        "model file direct upload updated id=%s operator_id=%s size=%s",
        model.id,
        user.id,
        model.file_size,
    )
    return _to_model_out(request, db, model, duplicate_data=duplicate_data)


@router.post("/upload-cancel", response_model=MessageOut)
def cancel_direct_upload(
    payload: DirectUploadCancelIn,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> MessageOut:
    """清理尚未登记的直传对象；已被任何模型引用的 key 绝不删除。"""

    key = payload.upload_key
    if not is_valid_model_upload_key(key):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="上传对象 key 不合法")
    if db.scalar(select(Model.id).where(Model.local_path == key).limit(1)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "upload_key_in_use", "message": "上传对象已被模型使用，不能清理"},
        )
    storage = _direct_upload_storage(db, settings)
    storage.delete(key)
    return MessageOut(detail="已清理未完成的上传对象")


# ----------------------------- 列表 / 详情 / 更新 / 删除 -----------------------------


@router.get("", response_model=list[ModelOut])
def list_models(request: Request, db: DbSession, user: ManagerUser) -> list[ModelOut]:
    query = (
        select(Model)
        .where(Model.status.notin_(("deleted", "purged")))
        .order_by(Model.id.desc())
    )
    if user.role != "admin":
        query = query.where(Model.author_id == user.id)
    models = db.scalars(query).all()
    if user.role == "admin":
        return [
            _to_model_out(
                request,
                db,
                model,
                duplicate_data=duplicate_fields_for_admin(db, model.sha256_hash, exclude_model_id=model.id),
            )
            for model in models
        ]
    return [_to_model_out(request, db, model) for model in models]


def _authorized_models_for(db: DbSession, user: User) -> list[Model]:
    if not user.minecraft_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="请先使用 Microsoft 账号完成正版 Minecraft UUID 验证",
        )
    now = utcnow()
    auth_available = or_(
        Authorization.status == "active",
        and_(
            Authorization.status == "pending_revoke",
            or_(Authorization.revoke_after.is_(None), Authorization.revoke_after > now),
        ),
    )
    model_available = or_(
        Model.status.in_(("active", "taken_down")),
        and_(
            Model.status == "pending_delete",
            or_(Model.delete_after.is_(None), Model.delete_after > now),
        ),
    )
    conditions = [Authorization.user_id == user.id]
    if user.minecraft_uuid:
        conditions.append(Authorization.player_uuid == user.minecraft_uuid)
    return list(db.scalars(
        select(Model)
        .join(Authorization, Authorization.model_id == Model.id)
        .where(or_(*conditions), auth_available, model_available)
        .distinct()
        .order_by(Model.id.asc())
    ).all())


@router.get("/mine", response_model=list[AuthorizedModelOut])
def my_models(request: Request, db: DbSession, user: CurrentUser) -> list[AuthorizedModelOut]:
    models = _authorized_models_for(db, user)
    return [
        AuthorizedModelOut(
            id=model.id,
            name=model.name,
            source_type=model.source_type,
            download_url=_download_url_for(request, model),
            sha256_hash=model.sha256_hash,
            file_size=model.file_size,
        )
        for model in models
    ]


@router.get("/mine/cards", response_model=list[AuthorizedModelCardOut])
def my_model_cards(
    request: Request, db: DbSession, user: CurrentUser
) -> list[AuthorizedModelCardOut]:
    """「我的授权」卡片数据：仍只返回有效授权模型，额外附作者公开展示信息（不改变 /mine 精确契约）。"""

    models = _authorized_models_for(db, user)
    result: list[AuthorizedModelCardOut] = []
    for model in models:
        author = db.get(User, model.author_id)
        result.append(
            AuthorizedModelCardOut(
                id=model.id,
                name=model.name,
                source_type=model.source_type,
                download_url=_download_url_for(request, model),
                sha256_hash=model.sha256_hash,
                file_size=model.file_size,
                author_id=model.author_id,
                author_display_name=user_display_name(author) if author else None,
                author_verified_badge=author.verified_badge if author else None,
            )
        )
    return result


@router.get("/{model_id}", response_model=ModelOut)
def get_model(model_id: int, request: Request, db: DbSession, user: ManagerUser) -> ModelOut:
    model = _get_model(db, model_id)
    if user.role != "admin" and model.author_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能查看自己的模型")
    duplicate_data = (
        duplicate_fields_for_admin(db, model.sha256_hash, exclude_model_id=model.id)
        if user.role == "admin"
        else None
    )
    return _to_model_out(request, db, model, duplicate_data=duplicate_data)


@router.patch("/{model_id}", response_model=ModelOut)
async def update_model(
    model_id: int,
    payload: ModelUpdate,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> ModelOut:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    if model.status == "taken_down" and payload.is_public:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "model_taken_down", "message": "模型已被管理员下架，不能自行重新公开"},
        )
    if payload.url is None and (payload.sha256_hash is not None or payload.file_size is not None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="更新 SHA-256 / 文件大小必须同时提供 url",
        )
    was_public = bool(model.is_public)
    new_is_public = was_public if payload.is_public is None else payload.is_public
    # 先校验取消公开选择，避免产生半更新（同一个事务内仍会回滚）
    if was_public and not new_is_public and payload.unpublish_authorization_action is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="取消公开时必须选择保留已有授权（keep）或撤销已有授权（revoke）",
        )
    if was_public and not new_is_public and payload.unpublish_authorization_action == "revoke":
        ensure_confirmation(
            payload.confirmation,
            action="取消公开并撤销已有授权",
            object_names=(model.name, model.id),
            require_name=True,
            require_immediate=payload.unpublish_revoke_mode == "immediate",
            name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
        )

    content_changed = payload.url is not None
    new_sha = model.sha256_hash
    new_size = model.file_size
    duplicate_data: dict = {}
    if content_changed:
        new_sha, new_size = await _resolve_remote_hash(
            url=payload.url,
            sha256=payload.sha256_hash,
            file_size=payload.file_size,
            db=db,
            settings=settings,
        )
        duplicate_data = duplicate_fields_for_author(db, new_sha, exclude_model_id=model.id)
        duplicate_blocked = get_bool_setting(db, DUPLICATE_SHA256_BLOCK_UPLOAD, False)
        if duplicate_data["duplicate_sha256"] and (
            duplicate_blocked or not payload.confirm_duplicate
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=duplicate_error_detail(duplicate_data["duplicate_models"], blocked=duplicate_blocked),
            )
    now = utcnow()
    try:
        ensure_current_version(db, model)
        if payload.name is not None:
            model.name = payload.name
        if payload.description is not None:
            model.description = payload.description
        if payload.version is not None:
            model.version = payload.version
        # PATCH 语义：只有显式提交的字段才更新；空字符串 / null 可清空为 None
        if "model_creator" in payload.model_fields_set:
            model.model_creator = payload.model_creator
        if "model_source" in payload.model_fields_set:
            model.model_source = payload.model_source
        model.is_public = new_is_public
        if content_changed:
            model.source_type = "url"
            model.download_url = payload.url
            model.local_path = None
            model.sha256_hash = new_sha
            model.file_size = new_size
            model.updated_at = now
            add_current_version(db, model, now)
        else:
            model.updated_at = now
            sync_current_version_metadata(db, model)
        _apply_unpublish_choice(
            db,
            model,
            was_public=was_public,
            action=payload.unpublish_authorization_action,
            mode=payload.unpublish_revoke_mode,
            actor_id=user.id,
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        _raise_lifecycle(exc)
    except Exception:
        db.rollback()
        logger.exception("更新模型失败 model_id=%s", model_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None
    db.refresh(model)
    if content_changed:
        _run_retention(db, model, settings)
    logger.info(
        "model updated id=%s operator_id=%s content_changed=%s public=%s",
        model.id,
        user.id,
        content_changed,
        model.is_public,
    )
    return _to_model_out(request, db, model, duplicate_data=duplicate_data)


@router.post("/{model_id}/file", response_model=ModelOut)
async def update_model_file(
    model_id: int,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    file: Annotated[UploadFile, File()],
    name: Annotated[str | None, Form()] = None,
    description: Annotated[str | None, Form()] = None,
    version: Annotated[str | None, Form()] = None,
    model_creator: Annotated[str | None, Form()] = None,
    model_source: Annotated[str | None, Form()] = None,
    is_public: Annotated[bool | None, Form()] = None,
    unpublish_authorization_action: Annotated[str | None, Form()] = None,
    unpublish_revoke_mode: Annotated[str, Form()] = "immediate",
    confirm: Annotated[bool, Form()] = False,
    confirm_text: Annotated[str | None, Form()] = None,
    acknowledge_immediate: Annotated[bool, Form()] = False,
    confirm_duplicate: Annotated[bool, Form()] = False,
) -> ModelOut:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    cleaned = _parse_form_metadata(
        name=name,
        description=description,
        version=version,
        model_creator=model_creator,
        model_source=model_source,
    )
    if unpublish_authorization_action not in (None, "keep", "revoke"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="unpublish_authorization_action 只能是 keep 或 revoke")
    if unpublish_revoke_mode not in ("immediate", "buffer"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="unpublish_revoke_mode 只能是 immediate 或 buffer")
    if model.status == "taken_down" and is_public:
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "model_taken_down", "message": "模型已被管理员下架，不能自行重新公开"},
        )
    was_public = bool(model.is_public)
    new_is_public = was_public if is_public is None else is_public
    if was_public and not new_is_public and unpublish_authorization_action is None:
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="取消公开时必须选择保留已有授权（keep）或撤销已有授权（revoke）",
        )
    if was_public and not new_is_public and unpublish_authorization_action == "revoke":
        try:
            ensure_confirmation(
                ConfirmationRequest(
                    confirm=confirm,
                    confirm_text=confirm_text,
                    acknowledge_immediate=acknowledge_immediate,
                ),
                action="取消公开并撤销已有授权",
                object_names=(model.name, model.id),
                require_name=True,
                require_immediate=unpublish_revoke_mode == "immediate",
                name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
            )
        except HTTPException:
            await file.close()
            raise
    try:
        storage = get_object_storage(db, settings)
        storage.prepare()
    except StorageConfigError as exc:
        await file.close()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"存储不可用：{exc}") from exc

    try:
        stored = await storage.store_model(file, get_model_upload_limit(db, settings))
    except UploadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidUploadError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except EmptyUploadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    finally:
        await file.close()

    relative_path = f"{MODELS_DIR}/{stored.stored_name}"
    duplicate_data = duplicate_fields_for_author(db, stored.sha256, exclude_model_id=model.id)
    duplicate_blocked = get_bool_setting(db, DUPLICATE_SHA256_BLOCK_UPLOAD, False)
    if duplicate_data["duplicate_sha256"] and (duplicate_blocked or not confirm_duplicate):
        try:
            storage.delete(relative_path)
        except Exception:
            logger.exception("清理重复更新被拒的新对象失败 stored=%s", relative_path)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=duplicate_error_detail(duplicate_data["duplicate_models"], blocked=duplicate_blocked),
        )
    now = utcnow()
    try:
        ensure_current_version(db, model)
        if "name" in cleaned:
            model.name = cleaned["name"]
        if "description" in cleaned:
            model.description = cleaned["description"]
        if "version" in cleaned:
            model.version = cleaned["version"]
        if "model_creator" in cleaned:
            model.model_creator = cleaned["model_creator"]
        if "model_source" in cleaned:
            model.model_source = cleaned["model_source"]
        model.is_public = new_is_public
        model.source_type = "upload"
        model.download_url = None
        model.local_path = relative_path
        model.sha256_hash = stored.sha256
        model.file_size = stored.file_size
        model.updated_at = now
        add_current_version(db, model, now)
        _apply_unpublish_choice(
            db,
            model,
            was_public=was_public,
            action=unpublish_authorization_action,
            mode=unpublish_revoke_mode,
            actor_id=user.id,
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        storage.delete(relative_path)
        _raise_lifecycle(exc)
    except Exception:
        db.rollback()
        storage.delete(relative_path)
        logger.exception("更新模型文件失败 model_id=%s", model_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None
    db.refresh(model)
    _run_retention(db, model, settings)
    logger.info("model file updated id=%s operator_id=%s size=%s", model.id, user.id, model.file_size)
    return _to_model_out(request, db, model, duplicate_data=duplicate_data)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_model(
    model_id: int,
    db: DbSession,
    user: ManagerUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
    mode: Annotated[Literal["immediate", "buffer"], Query()] = "immediate",
) -> Response:
    model = _get_model(db, model_id)
    if user.role != "admin" and model.author_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能删除自己的模型")
    ensure_confirmation(
        confirmation,
        action="删除模型",
        object_names=(model.name, model.id),
        require_name=True,
        require_immediate=mode == "immediate",
        name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
    )
    try:
        request_model_delete(
            db, model, actor_id=user.id, mode=mode, reason="admin_delete" if user.role == "admin" else "author_delete"
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        _raise_lifecycle(exc)
    logger.info("model delete requested id=%s operator_id=%s mode=%s", model.id, user.id, mode)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{model_id}/cancel-delete", response_model=ModelOut)
def cancel_model_delete_route(
    model_id: int, request: Request, db: DbSession, user: ManagerUser
) -> ModelOut:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    try:
        cancel_model_delete(db, model, actor_id=user.id)
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        _raise_lifecycle(exc)
    db.refresh(model)
    logger.info("model delete cancelled id=%s operator_id=%s", model.id, user.id)
    return _to_model_out(request, db, model)


# ----------------------------- 版本记录 -----------------------------


@router.get("/{model_id}/versions", response_model=list[ModelVersionOut])
def list_model_versions(
    model_id: int, db: DbSession, settings: AppSettings, user: ManagerUser
) -> list[ModelVersionOut]:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    storage = get_object_storage(db, settings)
    versions = db.scalars(
        select(ModelVersion).where(ModelVersion.model_id == model.id).order_by(ModelVersion.id.desc())
    ).all()
    out: list[ModelVersionOut] = []
    for version in versions:
        if version.source_type == "url":
            available = bool(version.download_url)
        else:
            available = bool(
                version.local_path
                and version.file_deleted_at is None
                and storage.exists(version.local_path)
            )
        out.append(
            ModelVersionOut(
                id=version.id,
                model_id=version.model_id,
                name=version.name,
                description=version.description or "",
                version=version.version or DEFAULT_MODEL_VERSION,
                source_type=version.source_type,
                download_url=version.download_url,
                sha256_hash=version.sha256_hash,
                file_size=version.file_size,
                is_public=bool(version.is_public),
                is_current=bool(version.is_current),
                file_available=available,
                file_deleted_at=version.file_deleted_at,
                created_at=version.created_at,
            )
        )
    return out


@router.get("/{model_id}/versions/{version_id}/download")
def download_model_version(
    model_id: int,
    version_id: int,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> Response:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    version = db.get(ModelVersion, version_id)
    if version is None or version.model_id != model.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="版本记录不存在")
    if version.source_type == "url":
        if not version.download_url:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该旧版本外链缺失")
        return RedirectResponse(url=version.download_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    if version.file_deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该旧版本文件已按保留策略清理")
    storage = get_object_storage(db, settings)
    suffix = Path(version.local_path or "").suffix or ".ysm"
    try:
        response = storage.download_response(
            version.local_path or "",
            media_type="application/octet-stream",
            filename=f"{version.name}-{version.version}{suffix}",
        )
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from None
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="旧版本文件不存在或已被移除")
    return response


# ----------------------------- 封面 -----------------------------


@router.post("/{model_id}/cover", response_model=ModelOut)
async def upload_model_cover(
    model_id: int,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    file: Annotated[UploadFile, File()],
) -> ModelOut:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    try:
        storage = get_object_storage(db, settings)
        storage.prepare()
    except StorageConfigError as exc:
        await file.close()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"存储不可用：{exc}") from exc
    try:
        stored = await storage.store_cover(file, get_cover_upload_limit(db, settings))
    except UploadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidUploadError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except EmptyUploadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    finally:
        await file.close()

    relative_path = f"{COVERS_DIR}/{stored.stored_name}"
    old_cover = model.cover_image_path
    now = utcnow()
    try:
        ensure_current_version(db, model)
        model.cover_image_path = relative_path
        model.updated_at = now
        sync_current_version_metadata(db, model)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(relative_path)
        logger.exception("保存模型封面失败 model_id=%s", model_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型封面失败") from None
    if old_cover and old_cover != relative_path:
        storage.delete(old_cover)
    db.refresh(model)
    logger.info("model cover updated id=%s operator_id=%s", model.id, user.id)
    return _to_model_out(request, db, model)


@router.delete("/{model_id}/cover", status_code=status.HTTP_204_NO_CONTENT)
def delete_model_cover(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> Response:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    ensure_confirmation(
        confirmation,
        action="删除封面图片（物理删除封面文件）",
        object_names=(model.name, model.id),
        require_immediate=True,
    )
    old_cover = model.cover_image_path
    if old_cover:
        ensure_current_version(db, model)
        model.cover_image_path = None
        model.updated_at = utcnow()
        sync_current_version_metadata(db, model)
        db.commit()
        storage = get_object_storage(db, settings)
        storage.delete(old_cover)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{model_id}/cover")
def get_model_cover(
    model_id: int, db: DbSession, settings: AppSettings, user: OptionalUser
) -> Response:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="封面不存在")
    is_public_cover = bool(model.is_public) and model.status == "active"
    is_owner = bool(user is not None and (user.role == "admin" or model.author_id == user.id))
    if not (is_public_cover or is_owner):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="封面不存在")
    if not model.cover_image_path:
        placeholder = STATIC_DIR / "cover-placeholder.svg"
        if not placeholder.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="暂无封面")
        return FileResponse(placeholder, media_type="image/svg+xml")
    storage = get_object_storage(db, settings)
    suffix = Path(model.cover_image_path or "").suffix.lower()
    try:
        response = storage.download_response(
            model.cover_image_path,
            media_type=COVER_MEDIA_TYPES.get(suffix, "application/octet-stream"),
            headers={"Cache-Control": "private, max-age=60"},
        )
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from None
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="封面文件不存在或已被移除")
    return response


# ----------------------------- 授权管理 -----------------------------


@router.post(
    "/{model_id}/authorizations",
    response_model=AuthorizationOut,
    status_code=status.HTTP_201_CREATED,
)
def grant_authorization(
    model_id: int,
    payload: AuthorizationCreate,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> Authorization:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    canonical = payload.minecraft_uuid
    now = utcnow()
    with authorization_limit_guard(db, canonical):
        existing = db.scalar(
            select(Authorization).where(
                Authorization.model_id == model.id,
                Authorization.player_uuid == canonical,
            )
        )
        if existing is not None and authorization_is_effective(existing, now):
            # 同一 UUID 已拥有当前模型有效授权：幂等成功，不新增、不占额外名额、不发通知
            response.status_code = status.HTTP_200_OK
            return existing
        max_allowed = get_max_authorizations_per_player(db, settings)
        if max_allowed > 0 and count_active_authorizations(db, canonical) >= max_allowed:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=authorization_limit_detail(max_allowed, manual=True),
            )
        linked_user_id = db.scalar(
            select(User.id)
            .where(User.minecraft_uuid == canonical, User.minecraft_verified_at.is_not(None))
            .order_by(User.id.asc())
            .limit(1)
        )
        if existing is not None:
            # 已撤销 / 已到期缓冲的旧授权重新授予：复用同一行，保留唯一约束与审计
            existing.status = "active"
            existing.revoke_after = None
            existing.revoked_at = None
            existing.purge_after = None
            existing.purged_at = None
            existing.revoked_by_id = None
            existing.created_at = now
            existing.source = "manual_uuid"
            if existing.user_id is None:
                existing.user_id = linked_user_id
            authorization = existing
        else:
            authorization = Authorization(
                model_id=model.id,
                player_uuid=canonical,
                user_id=linked_user_id,
                source="manual_uuid",
                status="active",
                created_at=now,
            )
            db.add(authorization)
        try:
            db.flush()
            notify_authorization(
                db,
                authorization_id=authorization.id,
                user_id=authorization.user_id,
                player_uuid=authorization.player_uuid,
                type="authorization_granted",
                title=f"你已获得模型「{model.name}」的授权",
                message=f"模型「{model.name}」已授权给你的 Minecraft UUID，可在「我的授权」中查看。",
                model_id=model.id,
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raced = db.scalar(
                select(Authorization).where(
                    Authorization.model_id == model.id,
                    Authorization.player_uuid == canonical,
                )
            )
            if raced is not None and authorization_is_effective(raced, utcnow()):
                response.status_code = status.HTTP_200_OK
                return raced
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="授权冲突，请重试") from exc
    db.refresh(authorization)
    logger.info(
        "authorization granted id=%s model_id=%s player_uuid=%s operator_id=%s",
        authorization.id,
        model.id,
        canonical,
        user.id,
    )
    return authorization


@router.get("/{model_id}/authorizations", response_model=list[AuthorizationOut])
def list_authorizations(model_id: int, db: DbSession, user: ManagerUser) -> list[Authorization]:
    model = _get_model(db, model_id)
    if user.role != "admin" and model.author_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能查看自己模型的授权")
    now = utcnow()
    rows = db.scalars(
        select(Authorization)
        .where(
            Authorization.model_id == model.id,
            Authorization.status.in_(("active", "pending_revoke")),
        )
        .order_by(Authorization.id.asc())
    ).all()
    # 只返回当前有效授权：active 与未到期的 pending_revoke；revoked / 已过期 / 待清理历史行不进入弹窗
    return [row for row in rows if authorization_is_effective(row, now)]


@router.delete("/{model_id}/authorizations/{authorization_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_authorization(
    model_id: int,
    authorization_id: int,
    db: DbSession,
    user: ManagerUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
    mode: Annotated[Literal["immediate", "buffer"], Query()] = "immediate",
) -> Response:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    authorization = db.get(Authorization, authorization_id)
    if authorization is None or authorization.model_id != model.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="授权记录不存在")
    ensure_confirmation(
        confirmation,
        action="撤销模型授权",
        object_names=(model.name, model.id, authorization.player_uuid, authorization.id),
        require_immediate=mode == "immediate",
    )
    try:
        request_authorization_revoke(
            db, authorization, model, actor_id=user.id, mode=mode, reason="author_revoke"
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        _raise_lifecycle(exc)
    logger.info(
        "authorization revoke requested id=%s model_id=%s player_uuid=%s operator_id=%s mode=%s",
        authorization_id,
        model.id,
        authorization.player_uuid,
        user.id,
        mode,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{model_id}/authorizations/{authorization_id}/cancel-revoke",
    response_model=AuthorizationOut,
)
def cancel_authorization_revoke_route(
    model_id: int, authorization_id: int, db: DbSession, user: ManagerUser
) -> Authorization:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    authorization = db.get(Authorization, authorization_id)
    if authorization is None or authorization.model_id != model.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="授权记录不存在")
    try:
        cancel_authorization_revoke(db, authorization, model, actor_id=user.id)
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        _raise_lifecycle(exc)
    db.refresh(authorization)
    logger.info("authorization revoke cancelled id=%s operator_id=%s", authorization.id, user.id)
    return authorization


# ----------------------------- 受控下载 -----------------------------


def _is_authorized_for_download(db: DbSession, user: User, model: Model) -> bool:
    if user.role == "admin" or model.author_id == user.id:
        return True
    # 只有经过微软认证链验证的账号才能以玩家身份使用授权；历史上手填 UUID 的账号不算
    if not user.minecraft_verified:
        return False
    conditions = [Authorization.user_id == user.id]
    if user.minecraft_uuid:
        conditions.append(Authorization.player_uuid == user.minecraft_uuid)
    rows = db.scalars(
        select(Authorization).where(Authorization.model_id == model.id, or_(*conditions))
    ).all()
    now = utcnow()
    return any(authorization_is_effective(row, now) for row in rows)


@router.get("/{model_id}/download")
def download_model(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    user: CurrentUser,
) -> Response:
    model = _get_model(db, model_id)
    if not model_is_downloadable(model) and not (user.role == "admin" or model.author_id == user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="模型已删除或授权已到期")
    if not _is_authorized_for_download(db, user, model):
        logger.warning("download denied model_id=%s user_id=%s", model.id, user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="未获授权下载该模型")
    if not model_is_downloadable(model):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="模型已删除或授权已到期")

    if model.source_type == "url":
        if not model.download_url:
            logger.error("external model missing download_url model_id=%s", model.id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型外链缺失")
        return RedirectResponse(url=model.download_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

    stored = model.local_path or ""
    storage = get_object_storage(db, settings)
    suffix = Path(stored).suffix
    try:
        response = storage.download_response(
            stored,
            media_type="application/octet-stream",
            filename=f"{model.name}{suffix}",
        )
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from None
    if response is None:
        logger.error("uploaded model file missing model_id=%s stored=%r", model.id, stored)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型文件不存在或已被移除")
    return response
