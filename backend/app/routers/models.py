"""模型上传/登记、授权管理、玩家模型列表与受控下载。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from ..deps import AppSettings, CurrentUser, DbSession, require_author_or_admin
from ..models import Authorization, Model, User
from ..schemas import (
    AuthorizationCreate,
    AuthorizationOut,
    AuthorizedModelOut,
    ModelOut,
    UrlModelCreate,
)
from ..services.storage import (
    EmptyUploadError,
    RemoteHashError,
    StorageError,
    UploadTooLargeError,
    hash_remote_file,
    is_legacy_local_path,
    remove_stored_file,
    resolve_stored_file,
    store_upload,
)
from ..services.storage_config import (
    MODELS_DIR,
    StorageConfigError,
    ensure_storage_layout,
    get_storage_config,
)
from ..utils import clean_model_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/models", tags=["模型"])

ManagerUser = Annotated[User, Depends(require_author_or_admin)]


# ----------------------------- 内部工具 -----------------------------


def _download_url_for(request: Request, model: Model) -> str:
    if model.source_type == "url":
        return model.download_url or ""
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/models/{model.id}/download"


def _to_model_out(request: Request, model: Model) -> ModelOut:
    return ModelOut(
        id=model.id,
        author_id=model.author_id,
        name=model.name,
        source_type=model.source_type,
        download_url=_download_url_for(request, model),
        sha256_hash=model.sha256_hash,
        file_size=model.file_size,
        created_at=model.created_at,
    )


def _get_model(db: DbSession, model_id: int) -> Model:
    model = db.get(Model, model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    return model


def _ensure_owner_or_admin(user: User, model: Model) -> None:
    if user.role == "admin" or model.author_id == user.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能管理自己的模型")


# ----------------------------- 登记外链 / 上传本体 -----------------------------


@router.post("", response_model=ModelOut, status_code=status.HTTP_201_CREATED)
async def register_url_model(
    payload: UrlModelCreate,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> ModelOut:
    sha256 = payload.sha256_hash
    file_size = payload.file_size

    # 只要缺少哈希或大小之一，就由后端流式读取外链自动计算（不落盘）
    if sha256 is None or file_size is None:
        if not settings.remote_hash_enabled:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="服务器已关闭远程哈希计算，请同时提供 sha256_hash 与 file_size",
            )
        try:
            fetched_sha, fetched_size = await hash_remote_file(
                payload.url,
                max_bytes=settings.max_upload_bytes,
                timeout_seconds=settings.remote_hash_timeout_seconds,
            )
        except RemoteHashError as exc:
            logger.warning("remote hash failed author_id=%s url=%s reason=%s", user.id, payload.url, exc)
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        if sha256 is not None and sha256 != fetched_sha:
            logger.warning("remote hash mismatch author_id=%s url=%s", user.id, payload.url)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="提供的 sha256_hash 与远程文件实际内容不一致",
            )
        sha256, file_size = fetched_sha, fetched_size

    model = Model(
        author_id=user.id,
        name=payload.name,
        source_type="url",
        download_url=payload.url,
        local_path=None,
        sha256_hash=sha256,
        file_size=file_size,
    )
    db.add(model)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("保存外链模型失败 author_id=%s", user.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None
    db.refresh(model)
    logger.info(
        "model registered id=%s author_id=%s source=url size=%s sha256=%s",
        model.id,
        user.id,
        model.file_size,
        model.sha256_hash,
    )
    return _to_model_out(request, model)


@router.post("/upload", response_model=ModelOut, status_code=status.HTTP_201_CREATED)
async def upload_model_file(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    name: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> ModelOut:
    try:
        clean_name = clean_model_name(name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    try:
        storage_config = get_storage_config(db, settings)
        ensure_storage_layout(storage_config.effective_root)
    except StorageConfigError as exc:
        await file.close()
        logger.error("upload storage unavailable: %s", exc)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"存储目录不可用：{exc}") from exc

    models_dir = storage_config.effective_root / MODELS_DIR
    try:
        stored = await store_upload(file, models_dir, settings.max_upload_bytes)
    except UploadTooLargeError as exc:
        logger.warning("upload rejected author_id=%s reason=too_large", user.id)
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except EmptyUploadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    finally:
        await file.close()

    relative_path = f"{MODELS_DIR}/{stored.stored_name}"
    model = Model(
        author_id=user.id,
        name=clean_name,
        source_type="upload",
        download_url=None,
        local_path=relative_path,
        sha256_hash=stored.sha256,
        file_size=stored.file_size,
    )
    db.add(model)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("保存上传模型记录失败 author_id=%s stored=%s", user.id, stored.stored_name)
        remove_stored_file(storage_config.effective_root, relative_path)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存模型记录失败") from None
    db.refresh(model)
    logger.info(
        "model uploaded id=%s author_id=%s size=%s stored=%s sha256=%s",
        model.id,
        user.id,
        model.file_size,
        relative_path,
        model.sha256_hash,
    )
    return _to_model_out(request, model)


# ----------------------------- 列表 / 详情 / 删除 -----------------------------


@router.get("", response_model=list[ModelOut])
def list_models(request: Request, db: DbSession, user: ManagerUser) -> list[ModelOut]:
    query = select(Model).order_by(Model.id.desc())
    if user.role != "admin":
        query = query.where(Model.author_id == user.id)
    models = db.scalars(query).all()
    return [_to_model_out(request, model) for model in models]


@router.get("/mine", response_model=list[AuthorizedModelOut])
def my_models(request: Request, db: DbSession, user: CurrentUser) -> list[AuthorizedModelOut]:
    if not user.minecraft_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="请先使用 Microsoft 账号完成正版 Minecraft UUID 验证",
        )
    conditions = [Authorization.user_id == user.id]
    if user.minecraft_uuid:
        conditions.append(Authorization.player_uuid == user.minecraft_uuid)
    models = db.scalars(
        select(Model)
        .join(Authorization, Authorization.model_id == Model.id)
        .where(or_(*conditions))
        .distinct()
        .order_by(Model.id.asc())
    ).all()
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


@router.get("/{model_id}", response_model=ModelOut)
def get_model(model_id: int, request: Request, db: DbSession, user: ManagerUser) -> ModelOut:
    model = _get_model(db, model_id)
    if user.role != "admin" and model.author_id != user.id:
        # 作者不应通过 id 枚举他人的模型元数据
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能查看自己的模型")
    return _to_model_out(request, model)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_model(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
) -> Response:
    model = _get_model(db, model_id)
    if user.role != "admin" and model.author_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能删除自己的模型")
    stored_path = model.local_path
    storage_config = get_storage_config(db, settings)
    try:
        db.delete(model)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("删除模型失败 model_id=%s", model_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="删除模型失败") from None
    if stored_path:
        if is_legacy_local_path(stored_path):
            # 旧版裸文件名仍位于历史 UPLOAD_DIR；迁移成功后的行已是 models/... 相对路径
            remove_stored_file(settings.upload_dir, stored_path)
        else:
            remove_stored_file(storage_config.effective_root, stored_path)
    logger.info("model deleted id=%s operator_id=%s stored=%s", model_id, user.id, stored_path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------- 授权管理 -----------------------------


@router.post(
    "/{model_id}/authorizations",
    response_model=AuthorizationOut,
    status_code=status.HTTP_201_CREATED,
)
def grant_authorization(
    model_id: int,
    payload: AuthorizationCreate,
    db: DbSession,
    user: ManagerUser,
) -> Authorization:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    canonical = payload.minecraft_uuid
    existing = db.scalar(
        select(Authorization.id).where(
            Authorization.model_id == model.id,
            Authorization.player_uuid == canonical,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该模型已授权给此 Minecraft UUID")

    linked_user_id = db.scalar(
        select(User.id)
        .where(User.minecraft_uuid == canonical, User.minecraft_verified_at.is_not(None))
        .order_by(User.id.asc())
        .limit(1)
    )
    authorization = Authorization(model_id=model.id, player_uuid=canonical, user_id=linked_user_id)
    db.add(authorization)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该模型已授权给此 Minecraft UUID") from exc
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
    return list(
        db.scalars(
            select(Authorization).where(Authorization.model_id == model.id).order_by(Authorization.id.asc())
        ).all()
    )


@router.delete("/{model_id}/authorizations/{authorization_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_authorization(
    model_id: int,
    authorization_id: int,
    db: DbSession,
    user: ManagerUser,
) -> Response:
    model = _get_model(db, model_id)
    _ensure_owner_or_admin(user, model)
    authorization = db.get(Authorization, authorization_id)
    if authorization is None or authorization.model_id != model.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="授权记录不存在")
    player_uuid = authorization.player_uuid
    db.delete(authorization)
    db.commit()
    logger.info(
        "authorization revoked id=%s model_id=%s player_uuid=%s operator_id=%s",
        authorization_id,
        model.id,
        player_uuid,
        user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
    hit = db.scalar(
        select(Authorization.id)
        .where(Authorization.model_id == model.id, or_(*conditions))
        .limit(1)
    )
    return hit is not None


@router.get("/{model_id}/download")
def download_model(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    user: CurrentUser,
) -> Response:
    model = _get_model(db, model_id)
    if not _is_authorized_for_download(db, user, model):
        logger.warning("download denied model_id=%s user_id=%s", model.id, user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="未获授权下载该模型")

    if model.source_type == "url":
        if not model.download_url:
            logger.error("external model missing download_url model_id=%s", model.id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型外链缺失")
        return RedirectResponse(url=model.download_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

    stored = model.local_path or ""
    storage_config = get_storage_config(db, settings)
    target = resolve_stored_file(stored, storage_config.effective_root, settings.upload_dir)
    if target is None:
        logger.error("uploaded model file missing model_id=%s stored=%r", model.id, stored)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型文件不存在或已被移除")
    suffix = Path(stored).suffix
    return FileResponse(
        path=target,
        media_type="application/octet-stream",
        filename=f"{model.name}{suffix}",
    )
