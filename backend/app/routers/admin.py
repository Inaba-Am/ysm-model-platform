"""管理员后台接口：审批开关、作者审批、API Key 生命周期。"""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select

from ..deps import AppSettings, DbSession, require_admin
from ..models import ApiKey, User
from ..schemas import (
    ApiKeyCreate,
    ApiKeyCreatedOut,
    ApiKeyOut,
    ApiKeyUpdate,
    SettingsOut,
    SettingsUpdate,
    StorageMigrationOut,
    StorageMigrateRequest,
    UserOut,
)
from ..security import generate_api_key, hash_api_key
from ..services.oauth_config import (
    MicrosoftOAuthConfig,
    get_microsoft_oauth_config,
    missing_fields,
    normalize_client_id,
    normalize_client_secret,
    normalize_redirect_uri,
    normalize_tenant_id,
)
from ..services.secret_box import encrypt_secret
from ..services.settings_service import (
    AUTO_APPROVE_AUTHORS,
    MICROSOFT_CLIENT_ID,
    MICROSOFT_CLIENT_SECRET_ENCRYPTED,
    MICROSOFT_OAUTH_ENABLED,
    MICROSOFT_REDIRECT_URI,
    MICROSOFT_TENANT_ID,
    STORAGE_ROOT,
    get_bool_setting,
    set_text_setting,
)
from ..services.storage_config import (
    StorageConfigError,
    get_storage_config,
    validate_and_prepare_storage_root,
)
from ..services.storage_migration import (
    StorageMigrationError,
    count_legacy_upload_models,
    count_upload_models,
    migrate_storage,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["管理后台"])

AdminUser = Annotated[User, Depends(require_admin)]


# ----------------------------- 系统设置 -----------------------------


@router.get("/settings", response_model=SettingsOut)
def read_settings(db: DbSession, _admin: AdminUser, settings: AppSettings) -> SettingsOut:
    return _settings_out(db, settings)


def _settings_out(db: DbSession, settings: AppSettings) -> SettingsOut:
    config = get_microsoft_oauth_config(db)
    storage = get_storage_config(db, settings)
    return SettingsOut(
        auto_approve_authors=get_bool_setting(db, AUTO_APPROVE_AUTHORS, False),
        microsoft_oauth_enabled=config.enabled,
        microsoft_client_id=config.client_id,
        microsoft_tenant_id=config.tenant_id,
        microsoft_redirect_uri=config.redirect_uri,
        microsoft_has_client_secret=config.has_client_secret,
        microsoft_oauth_ready=config.ready,
        storage_root=storage.configured_root,
        storage_root_effective=str(storage.effective_root),
        storage_available_bytes=storage.available_bytes,
        storage_used_bytes=storage.used_bytes,
        storage_legacy_file_count=count_legacy_upload_models(db),
    )


def _apply_settings_update(payload: SettingsUpdate, db: DbSession, admin: User, settings: AppSettings) -> SettingsOut:
    current = get_microsoft_oauth_config(db)
    changed: list[str] = []

    new_auto = payload.auto_approve_authors
    if new_auto is None:
        new_auto = get_bool_setting(db, AUTO_APPROVE_AUTHORS, False)
    else:
        changed.append(AUTO_APPROVE_AUTHORS)

    try:
        new_client_id = current.client_id if payload.microsoft_client_id is None else normalize_client_id(payload.microsoft_client_id)
        new_tenant_id = current.tenant_id if payload.microsoft_tenant_id is None else normalize_tenant_id(payload.microsoft_tenant_id)
        new_redirect_uri = current.redirect_uri if payload.microsoft_redirect_uri is None else normalize_redirect_uri(payload.microsoft_redirect_uri)
        new_secret_encrypted = current.client_secret_encrypted
        if payload.microsoft_clear_client_secret and payload.microsoft_client_secret:
            raise ValueError("不能同时提交新的 Client Secret 并选择清除已保存的 Secret")
        if payload.microsoft_clear_client_secret or payload.microsoft_client_secret == "":
            new_secret_encrypted = ""
            changed.append(MICROSOFT_CLIENT_SECRET_ENCRYPTED)
        elif payload.microsoft_client_secret is not None:
            normalized_secret = normalize_client_secret(payload.microsoft_client_secret)
            if normalized_secret:
                new_secret_encrypted = encrypt_secret(settings.secret_key, normalized_secret)
                changed.append(MICROSOFT_CLIENT_SECRET_ENCRYPTED)
            else:
                new_secret_encrypted = ""
                changed.append(MICROSOFT_CLIENT_SECRET_ENCRYPTED)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    new_enabled = current.enabled if payload.microsoft_oauth_enabled is None else payload.microsoft_oauth_enabled
    merged = MicrosoftOAuthConfig(
        enabled=new_enabled,
        client_id=new_client_id,
        tenant_id=new_tenant_id,
        redirect_uri=new_redirect_uri,
        client_secret_encrypted=new_secret_encrypted,
    )
    if new_enabled:
        missing = missing_fields(merged)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="启用 Microsoft OAuth 前必须完整填写：" + "、".join(missing),
            )

    if payload.microsoft_oauth_enabled is not None:
        changed.append(MICROSOFT_OAUTH_ENABLED)
    if payload.microsoft_client_id is not None:
        changed.append(MICROSOFT_CLIENT_ID)
    if payload.microsoft_tenant_id is not None:
        changed.append(MICROSOFT_TENANT_ID)
    if payload.microsoft_redirect_uri is not None:
        changed.append(MICROSOFT_REDIRECT_URI)

    storage_value_to_store: str | None = None
    if payload.storage_root is not None:
        try:
            target_root = validate_and_prepare_storage_root(payload.storage_root, settings)
        except StorageConfigError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        current_storage = get_storage_config(db, settings)
        if target_root != current_storage.effective_root:
            upload_count, upload_bytes = count_upload_models(db)
            if upload_count > 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "storage_migration_required",
                        "message": (
                            f"检测到 {upload_count} 个已上传模型文件。修改 storage_root 前必须迁移："
                            "请确认迁移到新目录并校验后再切换；旧配置与旧文件不会被改动。"
                        ),
                        "current_root": str(current_storage.effective_root),
                        "target_root": str(target_root),
                        "file_count": upload_count,
                        "total_bytes": upload_bytes,
                    },
                )
        storage_value_to_store = str(target_root)
        changed.append(STORAGE_ROOT)

    set_text_setting(db, AUTO_APPROVE_AUTHORS, "true" if new_auto else "false")
    set_text_setting(db, MICROSOFT_OAUTH_ENABLED, "true" if new_enabled else "false")
    set_text_setting(db, MICROSOFT_CLIENT_ID, new_client_id)
    set_text_setting(db, MICROSOFT_TENANT_ID, new_tenant_id)
    set_text_setting(db, MICROSOFT_REDIRECT_URI, new_redirect_uri)
    set_text_setting(db, MICROSOFT_CLIENT_SECRET_ENCRYPTED, new_secret_encrypted)
    if storage_value_to_store is not None:
        set_text_setting(db, STORAGE_ROOT, storage_value_to_store)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to persist system settings operator_id=%s", admin.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="保存系统设置失败") from None
    # 只记录配置键名，绝不记录任何 Secret 值
    logger.info("settings updated keys=%s operator_id=%s", ",".join(dict.fromkeys(changed)) or "none", admin.id)
    return _settings_out(db, settings)


@router.put("/settings", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, db: DbSession, admin: AdminUser, settings: AppSettings) -> SettingsOut:
    return _apply_settings_update(payload, db, admin, settings)


@router.patch("/settings", response_model=SettingsOut, include_in_schema=False)
def patch_settings(payload: SettingsUpdate, db: DbSession, admin: AdminUser, settings: AppSettings) -> SettingsOut:
    return _apply_settings_update(payload, db, admin, settings)


@router.post("/storage/migrate", response_model=StorageMigrationOut)
def migrate_storage_root(
    payload: StorageMigrateRequest,
    db: DbSession,
    admin: AdminUser,
    settings: AppSettings,
) -> StorageMigrationOut:
    try:
        result = migrate_storage(db, settings, payload.storage_root)
    except StorageConfigError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except StorageMigrationError as exc:
        logger.warning("storage migration failed operator_id=%s reason=%s", admin.id, exc)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    logger.info(
        "storage migration succeeded operator_id=%s new_root=%s copied=%s reused=%s",
        admin.id,
        result.new_root,
        result.files_copied,
        result.files_reused,
    )
    return StorageMigrationOut(
        previous_root=result.previous_root,
        new_root=result.new_root,
        files_total=result.files_total,
        files_copied=result.files_copied,
        files_reused=result.files_reused,
        legacy_migrated=result.legacy_migrated,
        bytes_copied=result.bytes_copied,
        old_files_retained=result.old_files_retained,
        message=result.message,
    )


# ----------------------------- 作者审批 -----------------------------


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: DbSession,
    _admin: AdminUser,
    role: Annotated[Literal["player", "author", "admin"] | None, Query()] = None,
    status_filter: Annotated[Literal["active", "pending"] | None, Query(alias="status")] = None,
) -> list[User]:
    query = select(User).order_by(User.id.asc())
    if role is not None:
        query = query.where(User.role == role)
    if status_filter is not None:
        query = query.where(User.status == status_filter)
    return list(db.scalars(query).all())


@router.post("/users/{user_id}/approve", response_model=UserOut)
def approve_author(user_id: int, db: DbSession, admin: AdminUser) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    if user.role != "author":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="只有作者账号需要审批")
    if user.status == "active":
        return user
    user.status = "active"
    db.commit()
    db.refresh(user)
    logger.info("author approved user_id=%s operator_id=%s", user.id, admin.id)
    return user


@router.post("/users/{user_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_pending_author(user_id: int, db: DbSession, admin: AdminUser) -> Response:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    if user.role != "author" or user.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="只能拒绝待审批的作者账号")
    db.delete(user)
    db.commit()
    logger.info("pending author rejected user_id=%s operator_id=%s", user_id, admin.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------- API Key -----------------------------


@router.get("/api-keys", response_model=list[ApiKeyOut])
def list_api_keys(db: DbSession, _admin: AdminUser) -> list[ApiKey]:
    return list(db.scalars(select(ApiKey).order_by(ApiKey.id.desc())).all())


@router.post("/api-keys", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
def create_api_key(payload: ApiKeyCreate, db: DbSession, admin: AdminUser) -> ApiKeyCreatedOut:
    plain_key = generate_api_key()
    record = ApiKey(
        name=payload.name,
        key_hash=hash_api_key(plain_key),
        prefix=plain_key[:12],
        enabled=True,
    )
    db.add(record)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("创建 API Key 失败 operator_id=%s", admin.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="创建 API Key 失败") from None
    db.refresh(record)
    logger.info("api key created id=%s name=%s operator_id=%s", record.id, record.name, admin.id)
    return ApiKeyCreatedOut(
        id=record.id,
        name=record.name,
        prefix=record.prefix,
        enabled=record.enabled,
        created_at=record.created_at,
        api_key=plain_key,
    )


@router.patch("/api-keys/{key_id}", response_model=ApiKeyOut)
def update_api_key(key_id: int, payload: ApiKeyUpdate, db: DbSession, admin: AdminUser) -> ApiKey:
    record = db.get(ApiKey, key_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API Key 不存在")
    record.enabled = payload.enabled
    db.commit()
    db.refresh(record)
    logger.info(
        "api key updated id=%s enabled=%s operator_id=%s", record.id, record.enabled, admin.id
    )
    return record
