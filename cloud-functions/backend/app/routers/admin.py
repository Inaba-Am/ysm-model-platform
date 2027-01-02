"""管理员后台接口：设置、用户/作者/模型管理、队列、通知与 API Key。"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select

from ..deps import AppSettings, DbSession, require_admin
from ..models import (
    DEFAULT_MODEL_VERSION,
    ApiKey,
    Authorization,
    Model,
    Notification,
    User,
    utcnow,
)
from ..schemas import (
    AdminModelOut,
    AdminModelPageOut,
    AdminNotificationListOut,
    AdminNotificationOut,
    AdminUserAuthorizationOut,
    AdminUserOut,
    AdminUserUpdate,
    ApiKeyCreate,
    ApiKeyCreatedOut,
    ApiKeyOut,
    ApiKeyUpdate,
    CleanupResultOut,
    ConfirmationRequest,
    DeletionQueueOut,
    ModelTakedownRequest,
    ModelTransferRequest,
    QueueItemOut,
    ResetPasswordOut,
    ResetPasswordRequest,
    SettingsOut,
    SettingsUpdate,
    StorageMigrationOut,
    StorageMigrateRequest,
    UserOut,
)
from ..security import generate_api_key, hash_api_key, hash_password
from ..services.lifecycle import (
    LifecycleError,
    authorization_is_effective,
    cancel_authorization_revoke,
    cancel_model_delete,
    model_is_downloadable,
    request_authorization_revoke,
    request_model_delete,
    restore_takedown_model,
    run_cleanup,
    takedown_model,
)
from ..services.confirmation import ensure_confirmation
from ..services.authorization_limits import get_max_authorizations_per_player
from ..services.duplicates import duplicate_fields_for_admin
from ..services.share_links import get_public_base_url, normalize_public_base_url
from ..services.notifications import notify
from ..services.oauth_config import (
    MicrosoftOAuthConfig,
    get_microsoft_oauth_config,
    missing_fields,
    normalize_client_id,
    normalize_client_secret,
    normalize_redirect_uri,
    normalize_tenant_id,
)
from ..services.platform_policy import (
    get_cover_upload_limit,
    get_model_upload_limit,
    get_version_retention,
)
from ..services.profiles import display_name_taken
from ..services.secret_box import encrypt_secret
from ..services.settings_service import (
    AUTO_APPROVE_AUTHORS,
    DUPLICATE_SHA256_BLOCK_UPLOAD,
    MAX_COVER_UPLOAD_BYTES,
    MAX_AUTHORIZATIONS_PER_PLAYER,
    MAX_MODEL_UPLOAD_BYTES,
    MICROSOFT_CLIENT_ID,
    MICROSOFT_CLIENT_SECRET_ENCRYPTED,
    MICROSOFT_OAUTH_ENABLED,
    MICROSOFT_REDIRECT_URI,
    MICROSOFT_TENANT_ID,
    MODEL_VERSION_RETENTION_COUNT,
    MODEL_VERSION_RETENTION_DAYS,
    MODEL_VERSION_RETENTION_MODE,
    PUBLIC_BASE_URL,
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
from ..services.accounts import (
    AccountHardDeleteError,
    AccountRestoreError,
    assert_hard_delete_allowed,
    hard_delete_user,
    restore_soft_deleted_user,
)
from .models import _to_model_out as _base_model_out
from ..utils import clean_display_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["管理后台"])

AdminUser = Annotated[User, Depends(require_admin)]


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ----------------------------- 系统设置 -----------------------------


@router.get("/settings", response_model=SettingsOut)
def read_settings(db: DbSession, _admin: AdminUser, settings: AppSettings) -> SettingsOut:
    return _settings_out(db, settings)


def _settings_out(db: DbSession, settings: AppSettings) -> SettingsOut:
    config = get_microsoft_oauth_config(db)
    retention = get_version_retention(db)
    if settings.r2_enabled:
        storage_bucket: str | None = settings.r2_bucket.strip()
        storage_root = "r2"
        storage_root_effective = f"r2://{storage_bucket}"
        storage_available_bytes: int | None = None
        storage_used_bytes = 0
    else:
        storage = get_storage_config(db, settings)
        storage_root = storage.configured_root
        storage_root_effective = str(storage.effective_root)
        storage_available_bytes = storage.available_bytes
        storage_used_bytes = storage.used_bytes
    public_base_url = get_public_base_url(db, settings) or ""
    return SettingsOut(
        auto_approve_authors=get_bool_setting(db, AUTO_APPROVE_AUTHORS, False),
        microsoft_oauth_enabled=config.enabled,
        microsoft_client_id=config.client_id,
        microsoft_tenant_id=config.tenant_id,
        microsoft_redirect_uri=config.redirect_uri,
        microsoft_has_client_secret=config.has_client_secret,
        microsoft_oauth_ready=config.ready,
        storage_root=storage_root,
        storage_root_effective=storage_root_effective,
        storage_available_bytes=storage_available_bytes,
        storage_used_bytes=storage_used_bytes,
        storage_legacy_file_count=count_legacy_upload_models(db),
        max_model_upload_bytes=get_model_upload_limit(db, settings),
        max_cover_upload_bytes=get_cover_upload_limit(db, settings),
        max_authorizations_per_player=get_max_authorizations_per_player(db, settings),
        model_version_retention_mode=retention.mode,
        model_version_retention_count=retention.count,
        model_version_retention_days=retention.days,
        duplicate_sha256_block_upload=get_bool_setting(db, DUPLICATE_SHA256_BLOCK_UPLOAD, False),
        public_base_url=public_base_url,
        PUBLIC_BASE_URL=public_base_url,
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
        if settings.r2_enabled:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="当前为 Cloudflare R2 存储模式（由 R2_* 环境变量管理），不支持修改本地 storage_root",
            )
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

    # 阶段一增量：上传上限与版本保留策略（只保存提交的字段）
    for key, value in (
        (MAX_MODEL_UPLOAD_BYTES, payload.max_model_upload_bytes),
        (MAX_COVER_UPLOAD_BYTES, payload.max_cover_upload_bytes),
        (MAX_AUTHORIZATIONS_PER_PLAYER, payload.max_authorizations_per_player),
        (MODEL_VERSION_RETENTION_MODE, payload.model_version_retention_mode),
        (MODEL_VERSION_RETENTION_COUNT, payload.model_version_retention_count),
        (MODEL_VERSION_RETENTION_DAYS, payload.model_version_retention_days),
    ):
        if value is not None:
            set_text_setting(db, key, str(value))
            changed.append(key)
    if payload.duplicate_sha256_block_upload is not None:
        set_text_setting(
            db,
            DUPLICATE_SHA256_BLOCK_UPLOAD,
            "true" if payload.duplicate_sha256_block_upload else "false",
        )
        changed.append(DUPLICATE_SHA256_BLOCK_UPLOAD)
    if payload.public_base_url is not None:
        try:
            normalized_public_base = normalize_public_base_url(payload.public_base_url) or ""
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        set_text_setting(db, PUBLIC_BASE_URL, normalized_public_base)
        changed.append(PUBLIC_BASE_URL)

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
    if settings.r2_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="当前为 Cloudflare R2 存储模式，不支持迁移本地 storage_root；外链模型仍保持原始 URL",
        )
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


# ----------------------------- 用户 / 作者管理 -----------------------------


def _admin_user_out(db: DbSession, user: User) -> AdminUserOut:
    model_count = db.scalar(
        select(func.count())
        .select_from(Model)
        .where(
            Model.author_id == user.id,
            Model.status.in_(("active", "taken_down", "pending_delete")),
        )
    ) or 0
    total_model_count = db.scalar(
        select(func.count()).select_from(Model).where(Model.author_id == user.id)
    ) or 0
    conditions = [Authorization.user_id == user.id]
    if user.minecraft_uuid:
        conditions.append(Authorization.player_uuid == user.minecraft_uuid)
    auth_rows = db.execute(
        select(Authorization, Model.name)
        .join(Model, Model.id == Authorization.model_id)
        .where(or_(*conditions), Authorization.status.in_(("active", "pending_revoke")))
        .order_by(Authorization.id.desc())
    ).all()
    now = utcnow()
    authorized_models = [
        AdminUserAuthorizationOut(
            id=auth.id,
            model_id=auth.model_id,
            model_name=model_name,
            status=auth.status,
            created_at=auth.created_at,
            revoke_after=auth.revoke_after,
        )
        for auth, model_name in auth_rows
        if authorization_is_effective(auth, now) and model_name is not None
    ]
    return AdminUserOut(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        bio=user.bio,
        minecraft_uuid=user.minecraft_uuid,
        minecraft_name=user.minecraft_name,
        minecraft_verified=user.minecraft_verified,
        minecraft_uuid_suffix=user.minecraft_uuid_suffix,
        verified_badge=user.verified_badge,
        avatar_url=user.avatar_url,
        role=user.role,
        status=user.status,
        created_at=user.created_at,
        deleted_at=user.deleted_at,
        model_count=model_count,
        total_model_count=total_model_count,
        authorized_models=authorized_models,
    )


@router.get("/users", response_model=list[AdminUserOut])
def list_users(
    db: DbSession,
    _admin: AdminUser,
    role: Annotated[Literal["player", "author", "admin"] | None, Query()] = None,
    status_filter: Annotated[
        Literal["active", "pending", "disabled", "deleted"] | None, Query(alias="status")
    ] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_deleted: bool = False,
) -> list[AdminUserOut]:
    query = select(User).order_by(User.id.asc())
    if role is not None:
        query = query.where(User.role == role)
    if status_filter is not None:
        query = query.where(User.status == status_filter)
    if not include_deleted and status_filter != "deleted":
        query = query.where(User.deleted_at.is_(None))
    if q is not None and q.strip():
        pattern = f"%{q.strip().lower()}%"
        query = query.where(
            or_(
                func.lower(User.username).like(pattern),
                func.lower(func.coalesce(User.minecraft_name, "")).like(pattern),
                func.lower(func.coalesce(User.minecraft_uuid, "")).like(pattern),
            )
        )
    users = db.scalars(query).all()
    return [_admin_user_out(db, user) for user in users]


def _active_admin_count(db: DbSession, *, exclude_id: int | None = None) -> int:
    query = select(func.count()).select_from(User).where(
        User.role == "admin",
        User.status == "active",
        User.deleted_at.is_(None),
    )
    if exclude_id is not None:
        query = query.where(User.id != exclude_id)
    return db.scalar(query) or 0


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: int, payload: AdminUserUpdate, db: DbSession, admin: AdminUser
) -> AdminUserOut:
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在或已删除")
    new_role = user.role if payload.role is None else payload.role
    new_status = user.status if payload.status is None else payload.status
    if user.role == "admin" and (new_role != "admin" or new_status != "active"):
        if _active_admin_count(db, exclude_id=user.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "last_admin", "message": "不能禁用、降级或删除最后一个管理员"},
            )
    new_display_name: str | None = None
    if payload.display_name is not None:
        try:
            display_name = clean_display_name(payload.display_name)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        if display_name_taken(db, display_name, exclude_user_id=user.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "display_name_taken", "message": "该显示名称已被占用"},
            )
        new_display_name = display_name
    if payload.role is not None:
        user.role = new_role
    if payload.status is not None:
        user.status = new_status
    if new_display_name is not None:
        user.display_name = new_display_name
    db.commit()
    db.refresh(user)
    logger.info("admin updated user user_id=%s operator_id=%s", user.id, admin.id)
    return _admin_user_out(db, user)


@router.post("/users/{user_id}/reset-password", response_model=ResetPasswordOut)
def admin_reset_password(
    user_id: int,
    payload: ResetPasswordRequest,
    db: DbSession,
    admin: AdminUser,
    settings: AppSettings,
    response: Response,
) -> ResetPasswordOut:
    if not settings.dev_test_login_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "password_login_disabled",
                "message": "本地密码登录已停用；生产环境账号只使用 Microsoft OAuth，不需要设置本地密码",
            },
        )
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在或已删除")
    if payload.new_password is not None:
        if len(payload.new_password) < 8:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="密码至少 8 个字符")
        if len(payload.new_password.encode("utf-8")) > 72:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="密码 UTF-8 编码后不能超过 72 字节")
        temp_password = payload.new_password
    else:
        temp_password = secrets.token_urlsafe(15)
    user.password_hash = hash_password(temp_password, settings.bcrypt_rounds)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    logger.info("admin reset password user_id=%s operator_id=%s", user.id, admin.id)
    return ResetPasswordOut(
        user_id=user.id, username=user.username, temporary_password=temp_password
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_user(
    user_id: int,
    db: DbSession,
    admin: AdminUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> Response:
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在或已删除")
    if user.role == "admin" and _active_admin_count(db, exclude_id=user.id) == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "last_admin", "message": "不能删除最后一个管理员"},
        )
    if user.role == "author":
        remaining = db.scalar(
            select(func.count())
            .select_from(Model)
            .where(
                Model.author_id == user.id,
                Model.status.notin_(("taken_down", "deleted", "purged")),
            )
        ) or 0
        if remaining > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "author_has_models",
                    "message": f"该作者仍有 {remaining} 个未处理模型，请先转移作者或下架模型",
                    "count": remaining,
                },
            )
    ensure_confirmation(
        confirmation,
        action="软删除账号",
        object_names=(user.username, user.minecraft_name, user.id),
        require_name=True,
        require_immediate=True,
        name_hint=f"用户名「{user.username}」或用户 ID「{user.id}」",
    )
    now = utcnow()
    user.deleted_at = now
    user.status = "deleted"
    db.commit()
    logger.info("admin soft deleted user user_id=%s operator_id=%s", user.id, admin.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
def permanently_delete_user(
    user_id: int,
    db: DbSession,
    admin: AdminUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> Response:
    """永久删除（硬删除）账号：物理删除 users 行并清理关联个人数据，不可恢复。

    仅管理员可执行；必须同时提交名称 / ID 确认与即时操作勾选。最后一个活跃管理员、
    名下仍有模型（含受 RESTRICT 外键保护的历史模型行）都会被拒绝；允许管理员在仍有
    其他活跃管理员时删除自己（前端会额外警告并在成功后退出登录）。
    """

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在或已永久删除")
    try:
        assert_hard_delete_allowed(db, user)
    except AccountHardDeleteError as exc:
        detail = {"code": exc.code, "message": exc.message}
        detail.update(exc.extra)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail) from None
    ensure_confirmation(
        confirmation,
        action="永久删除账号（不可恢复）",
        object_names=(user.username, user.minecraft_name, user.id),
        require_name=True,
        require_immediate=True,
        name_hint=f"用户名「{user.username}」或用户 ID「{user.id}」",
    )
    try:
        summary = hard_delete_user(db, user)
    except AccountHardDeleteError as exc:
        detail = {"code": exc.code, "message": exc.message}
        detail.update(exc.extra)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail) from None
    logger.info(
        "admin permanently deleted user user_id=%s operator_id=%s self_delete=%s "
        "client_tokens=%s notifications=%s oauth_codes=%s authorizations_unlinked=%s",
        user_id,
        admin.id,
        user_id == admin.id,
        summary["client_tokens_deleted"],
        summary["notifications_deleted"],
        summary["oauth_codes_deleted"],
        summary["authorizations_unlinked"],
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/restore", response_model=AdminUserOut)
def restore_user(user_id: int, db: DbSession, admin: AdminUser) -> AdminUserOut:
    """恢复被软删除的账号（幂等；非破坏性操作，无需删除确认）。"""

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    was_deleted = user.deleted_at is not None or user.status == "deleted"
    try:
        restored = restore_soft_deleted_user(db, user)
    except AccountRestoreError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    if was_deleted:
        logger.info("admin restored user user_id=%s operator_id=%s", user.id, admin.id)
    return _admin_user_out(db, restored)


@router.get("/users/{user_id}/authorizations")
def admin_list_user_authorizations(
    user_id: int, db: DbSession, _admin: AdminUser
) -> list[dict]:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    conditions = [Authorization.user_id == user.id]
    if user.minecraft_uuid:
        conditions.append(Authorization.player_uuid == user.minecraft_uuid)
    rows = db.execute(
        select(Authorization, Model.name)
        .join(Model, Model.id == Authorization.model_id)
        .where(or_(*conditions))
        .order_by(Authorization.id.desc())
    ).all()
    return [
        {
            "id": auth.id,
            "model_id": auth.model_id,
            "model_name": model_name,
            "player_uuid": auth.player_uuid,
            "user_id": auth.user_id,
            "status": auth.status,
            "created_at": auth.created_at.isoformat(),
            "revoke_after": auth.revoke_after.isoformat() if auth.revoke_after else None,
        }
        for auth, model_name in rows
    ]


# ----------------------------- 作者审批（保留阶段一接口） -----------------------------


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
def reject_pending_author(
    user_id: int,
    db: DbSession,
    admin: AdminUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> Response:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    if user.role != "author" or user.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="只能拒绝待审批的作者账号")
    ensure_confirmation(
        confirmation,
        action="拒绝并删除待审批作者账号",
        object_names=(user.username, user.minecraft_name, user.id),
        require_name=True,
        require_immediate=True,
        name_hint=f"用户名「{user.username}」或用户 ID「{user.id}」",
    )
    db.delete(user)
    db.commit()
    logger.info("pending author rejected user_id=%s operator_id=%s", user_id, admin.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------- 管理员：模型管理 -----------------------------


def _admin_model_out(request: Request, db: DbSession, model: Model) -> AdminModelOut:
    author = db.get(User, model.author_id)
    base = _base_model_out(request, db, model)
    duplicate_data = duplicate_fields_for_admin(db, model.sha256_hash, exclude_model_id=model.id)
    total_auths = db.scalar(
        select(func.count()).select_from(Authorization).where(Authorization.model_id == model.id)
    ) or 0
    return AdminModelOut(
        **base.model_dump(
            exclude={"duplicate_sha256", "duplicate_warning", "duplicate_count", "duplicate_models"}
        ),
        duplicate_sha256=bool(duplicate_data["duplicate_sha256"]),
        duplicate_warning=duplicate_data["duplicate_warning"],
        duplicate_count=int(duplicate_data["duplicate_count"]),
        duplicate_models=duplicate_data["duplicate_models"],
        author_username=author.username if author else None,
        author_deleted=bool(author and author.deleted_at is not None),
        total_authorization_count=total_auths,
    )


@router.get("/models", response_model=AdminModelPageOut)
def admin_list_models(
    request: Request,
    db: DbSession,
    _admin: AdminUser,
    status_filter: Annotated[
        Literal["active", "taken_down", "pending_delete", "deleted", "purged"] | None,
        Query(alias="status"),
    ] = None,
    is_public: bool | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AdminModelPageOut:
    base = select(Model, User).join(User, User.id == Model.author_id)
    if status_filter is not None:
        base = base.where(Model.status == status_filter)
    else:
        base = base.where(Model.status != "purged")
    if is_public is not None:
        base = base.where(Model.is_public.is_(is_public))
    if q is not None and q.strip():
        pattern = f"%{q.strip().lower()}%"
        base = base.where(
            or_(
                func.lower(Model.name).like(pattern),
                func.lower(Model.description).like(pattern),
                func.lower(Model.version).like(pattern),
                func.lower(User.username).like(pattern),
                func.lower(func.coalesce(User.minecraft_name, "")).like(pattern),
            )
        )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(base.order_by(Model.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    pages = (total + page_size - 1) // page_size if total else 0
    return AdminModelPageOut(
        items=[_admin_model_out(request, db, model) for model, _author in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/models/{model_id}", response_model=AdminModelOut)
def admin_get_model(
    model_id: int, request: Request, db: DbSession, _admin: AdminUser
) -> AdminModelOut:
    model = db.get(Model, model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    return _admin_model_out(request, db, model)


@router.post("/models/{model_id}/transfer", response_model=AdminModelOut)
def admin_transfer_model(
    model_id: int,
    payload: ModelTransferRequest,
    request: Request,
    db: DbSession,
    admin: AdminUser,
) -> AdminModelOut:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    target = db.get(User, payload.author_id)
    if target is None or target.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标作者不存在或已删除")
    if target.role not in ("author", "admin"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="目标用户不是作者或管理员")
    if target.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="目标作者账号未激活")
    old_author_id = model.author_id
    model.author_id = target.id
    model.updated_at = utcnow()
    notify(
        db,
        type="model_transferred",
        title=f"模型「{model.name}」已转移给你",
        message=f"管理员已将模型「{model.name}」的作者转移给你。",
        user_id=target.id,
        model_id=model.id,
    )
    notify(
        db,
        type="model_transferred_away",
        title=f"模型「{model.name}」已转移给其他作者",
        message=f"管理员已将模型「{model.name}」转移给其他作者。",
        user_id=old_author_id,
        model_id=model.id,
    )
    db.commit()
    db.refresh(model)
    logger.info(
        "model transferred model_id=%s from=%s to=%s operator_id=%s",
        model.id,
        old_author_id,
        target.id,
        admin.id,
    )
    return _admin_model_out(request, db, model)


@router.post("/models/{model_id}/takedown", response_model=AdminModelOut)
def admin_takedown_model(
    model_id: int,
    payload: ModelTakedownRequest,
    request: Request,
    db: DbSession,
    admin: AdminUser,
) -> AdminModelOut:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    ensure_confirmation(
        payload.confirmation,
        action="下架模型",
        object_names=(model.name, model.id),
        require_name=True,
        require_immediate=payload.revoke_authorizations and payload.revoke_mode == "immediate",
        name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
    )
    try:
        takedown_model(
            db,
            model,
            actor_id=admin.id,
            revoke_authorizations=payload.revoke_authorizations,
            revoke_mode=payload.revoke_mode,
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    db.refresh(model)
    logger.info("model taken down model_id=%s operator_id=%s", model.id, admin.id)
    return _admin_model_out(request, db, model)


@router.post("/models/{model_id}/restore-takedown", response_model=AdminModelOut)
def admin_restore_takedown(
    model_id: int, request: Request, db: DbSession, admin: AdminUser
) -> AdminModelOut:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    try:
        restore_takedown_model(db, model, actor_id=admin.id)
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    db.refresh(model)
    return _admin_model_out(request, db, model)


@router.post("/models/{model_id}/cancel-delete", response_model=AdminModelOut)
def admin_cancel_model_delete(
    model_id: int, request: Request, db: DbSession, admin: AdminUser
) -> AdminModelOut:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    try:
        cancel_model_delete(db, model, actor_id=admin.id)
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    db.refresh(model)
    return _admin_model_out(request, db, model)


@router.delete("/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_model(
    model_id: int,
    db: DbSession,
    admin: AdminUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
    mode: Annotated[Literal["immediate", "buffer"], Query()] = "immediate",
) -> Response:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    ensure_confirmation(
        confirmation,
        action="删除模型",
        object_names=(model.name, model.id),
        require_name=True,
        require_immediate=mode == "immediate",
        name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
    )
    try:
        request_model_delete(db, model, actor_id=admin.id, mode=mode, reason="admin_delete")
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------- 管理员：授权撤销 -----------------------------


@router.delete("/authorizations/{authorization_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_revoke_authorization(
    authorization_id: int,
    db: DbSession,
    admin: AdminUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
    mode: Annotated[Literal["immediate", "buffer"], Query()] = "immediate",
) -> Response:
    auth = db.get(Authorization, authorization_id)
    if auth is None or auth.status not in ("active", "pending_revoke"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="授权记录不存在或已撤销")
    model = db.get(Model, auth.model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    ensure_confirmation(
        confirmation,
        action="撤销模型授权",
        object_names=(model.name, model.id, auth.player_uuid, auth.id),
        require_immediate=mode == "immediate",
    )
    try:
        request_authorization_revoke(
            db, auth, model, actor_id=admin.id, mode=mode, reason="admin_revoke"
        )
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    logger.info("admin revoked authorization id=%s operator_id=%s mode=%s", auth.id, admin.id, mode)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/authorizations/{authorization_id}/cancel-revoke")
def admin_cancel_authorization_revoke(
    authorization_id: int, db: DbSession, admin: AdminUser
) -> dict:
    auth = db.get(Authorization, authorization_id)
    if auth is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="授权记录不存在")
    model = db.get(Model, auth.model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    try:
        cancel_authorization_revoke(db, auth, model, actor_id=admin.id)
        db.commit()
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    return {"id": auth.id, "status": auth.status}


# ----------------------------- 删除 / 撤销队列与通知记录 -----------------------------


@router.get("/queues", response_model=DeletionQueueOut)
def get_deletion_queues(db: DbSession, _admin: AdminUser) -> DeletionQueueOut:
    now = utcnow()
    pending_models_rows = db.execute(
        select(Model, User).join(User, User.id == Model.author_id).where(Model.status == "pending_delete")
    ).all()
    pending_auths_rows = db.execute(
        select(Authorization, Model.name)
        .join(Model, Model.id == Authorization.model_id)
        .where(Authorization.status == "pending_revoke")
    ).all()
    awaiting_models_rows = db.execute(
        select(Model, User)
        .join(User, User.id == Model.author_id)
        .where(Model.status == "deleted", Model.purged_at.is_(None))
    ).all()
    awaiting_auths_rows = db.execute(
        select(Authorization, Model.name)
        .join(Model, Model.id == Authorization.model_id)
        .where(Authorization.status == "revoked", Authorization.purged_at.is_(None))
    ).all()

    def model_item(model: Model, author: User) -> QueueItemOut:
        return QueueItemOut(
            kind="model_delete",
            id=model.id,
            model_id=model.id,
            model_name=model.name,
            target=author.minecraft_name or author.username,
            status=model.status,
            execute_after=model.delete_after,
            purge_after=model.purge_after,
            created_at=model.deleted_at or model.created_at,
            mode="buffer" if model.delete_after is not None else "immediate",
        )

    def auth_item(auth: Authorization, model_name: str) -> QueueItemOut:
        return QueueItemOut(
            kind="authorization_revoke",
            id=auth.id,
            model_id=auth.model_id,
            model_name=model_name,
            target=auth.player_uuid,
            status=auth.status,
            execute_after=auth.revoke_after,
            purge_after=auth.purge_after,
            created_at=auth.revoked_at or auth.created_at,
            mode="buffer" if auth.revoke_after is not None else "immediate",
        )

    pending_models = [model_item(m, a) for m, a in pending_models_rows]
    pending_auths = [auth_item(a, name) for a, name in pending_auths_rows]
    awaiting_models = [model_item(m, a) for m, a in awaiting_models_rows]
    awaiting_auths = [auth_item(a, name) for a, name in awaiting_auths_rows]

    def sort_key(item: QueueItemOut):
        return _aware(item.execute_after or item.purge_after or item.created_at) or datetime.min.replace(
            tzinfo=timezone.utc
        )

    pending_models.sort(key=sort_key)
    pending_auths.sort(key=sort_key)
    awaiting_models.sort(key=sort_key)
    awaiting_auths.sort(key=sort_key)
    history = pending_models + pending_auths + awaiting_models + awaiting_auths
    return DeletionQueueOut(
        pending_model_deletions=pending_models,
        pending_authorization_revocations=pending_auths,
        awaiting_purge_models=awaiting_models,
        awaiting_purge_authorizations=awaiting_auths,
        history=history[:100],
    )


@router.post("/cleanup/run", response_model=CleanupResultOut)
def admin_run_cleanup(
    db: DbSession,
    _admin: AdminUser,
    settings: AppSettings,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> CleanupResultOut:
    ensure_confirmation(
        confirmation,
        action="立即执行到期清理（物理删除文件与旧版本）",
        require_immediate=True,
        allowed_phrases=("清理", "立即清理", "cleanup"),
    )
    summary = run_cleanup(db, settings)
    return CleanupResultOut(**summary)


@router.get("/notifications", response_model=AdminNotificationListOut)
def admin_list_notifications(
    db: DbSession,
    _admin: AdminUser,
    user_id: int | None = None,
    type: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminNotificationListOut:
    conditions = []
    if user_id is not None:
        conditions.append(Notification.user_id == user_id)
    if type:
        conditions.append(Notification.type == type)
    total = db.scalar(select(func.count()).select_from(Notification).where(*conditions)) or 0
    rows = db.execute(
        select(Notification, User.username)
        .outerjoin(User, User.id == Notification.user_id)
        .where(*conditions)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return AdminNotificationListOut(
        items=[
            AdminNotificationOut(
                id=record.id,
                type=record.type,
                title=record.title,
                message=record.message,
                model_id=record.model_id,
                authorization_id=record.authorization_id,
                created_at=record.created_at,
                read_at=record.read_at,
                is_read=record.read_at is not None,
                user_id=record.user_id,
                username=username,
                player_uuid=record.player_uuid,
            )
            for record, username in rows
        ],
        total=total,
    )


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


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api_key(
    key_id: int,
    db: DbSession,
    admin: AdminUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> Response:
    """永久删除 API Key（启用中或已禁用均可）：数据库仅存哈希，删除后立即失效且不可恢复。"""

    record = db.get(ApiKey, key_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API Key 不存在")
    ensure_confirmation(
        confirmation,
        action="永久删除 API Key（不可恢复）",
        object_names=(record.name, record.prefix, record.id),
        require_name=True,
        require_immediate=True,
        name_hint=f"Key 名称「{record.name}」或 ID「{record.id}」",
    )
    record_id = record.id
    record_name = record.name
    was_enabled = record.enabled
    db.delete(record)
    db.commit()
    logger.info(
        "api key permanently deleted id=%s name=%s was_enabled=%s operator_id=%s",
        record_id,
        record_name,
        was_enabled,
        admin.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
