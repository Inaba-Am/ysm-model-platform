"""模型 / 授权的软删除生命周期、7 天缓冲、通知与到期清理。"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Authorization, Model, ModelVersion, User, utcnow
from .model_versions import apply_version_retention
from .notifications import notify, notify_authorization
from .object_storage import get_object_storage
from .platform_policy import get_version_retention
from .storage import remove_stored_file

logger = logging.getLogger(__name__)

BUFFER_DAYS = 7
PURGE_DAYS = 7
BUFFER_DELAY = timedelta(days=BUFFER_DAYS)
PURGE_DELAY = timedelta(days=PURGE_DAYS)
MODES = ("immediate", "buffer")


class LifecycleError(Exception):
    def __init__(self, message: str, *, code: str = "lifecycle_error", status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _now(now: datetime | None = None) -> datetime:
    return _aware(now) or utcnow()


def authorization_is_effective(auth: Authorization, now: datetime | None = None) -> bool:
    now = _now(now)
    if auth.status == "active":
        return True
    if auth.status == "pending_revoke":
        deadline = _aware(auth.revoke_after)
        return deadline is not None and deadline > now
    return False


def model_is_downloadable(model: Model, now: datetime | None = None) -> bool:
    """模型当前是否允许既有授权者 / 作者 / 管理员访问（不含已删除/已清理）。"""

    now = _now(now)
    if model.status in ("active", "taken_down"):
        return True
    if model.status == "pending_delete":
        deadline = _aware(model.delete_after)
        return deadline is not None and deadline > now
    return False


def model_is_market_visible(model: Model) -> bool:
    return bool(model.is_public) and model.status == "active"


def _effective_authorizations(db: Session, model_id: int, now: datetime) -> list[Authorization]:
    rows = db.scalars(select(Authorization).where(Authorization.model_id == model_id)).all()
    return [row for row in rows if authorization_is_effective(row, now)]


def _notify_model_auths(
    db: Session,
    model: Model,
    auths: list[Authorization],
    *,
    type: str,
    title: str,
    message: str,
) -> None:
    for auth in auths:
        notify_authorization(
            db,
            authorization_id=auth.id,
            user_id=auth.user_id,
            player_uuid=auth.player_uuid,
            type=type,
            title=title,
            message=message,
            model_id=model.id,
        )


def _mark_authorization_revoked(auth: Authorization, actor_id: int | None, now: datetime) -> None:
    auth.status = "revoked"
    auth.revoked_at = now
    auth.revoke_after = None
    auth.revoked_by_id = actor_id
    auth.purge_after = now + PURGE_DELAY


def request_model_delete(
    db: Session, model: Model, *, actor_id: int | None, mode: str, reason: str = "author_delete"
) -> None:
    """作者/管理员请求删除：立即执行（立即撤权，7 天后清理）或 7 天缓冲。"""

    if mode not in MODES:
        raise LifecycleError("mode 只能是 immediate 或 buffer", code="invalid_mode", status_code=422)
    if model.status == "pending_delete":
        raise LifecycleError("该模型已处于 7 天删除缓冲中", code="model_delete_already_scheduled")
    if model.status not in ("active", "taken_down"):
        raise LifecycleError("模型当前状态不可删除", code="invalid_model_state")
    now = utcnow()
    auths = _effective_authorizations(db, model.id, now)
    if mode == "immediate":
        model.status = "deleted"
        model.deleted_at = now
        model.delete_after = None
        model.purge_after = now + PURGE_DELAY
        model.deleted_by_id = actor_id
        model.delete_reason = reason
        for auth in auths:
            _mark_authorization_revoked(auth, actor_id, now)
        _notify_model_auths(
            db,
            model,
            auths,
            type="model_deleted",
            title=f"模型「{model.name}」已被删除",
            message=f"模型「{model.name}」已被删除，相关下载授权立即撤销。已下载到本地的文件不会被平台远程删除。",
        )
    else:
        model.status = "pending_delete"
        model.delete_after = now + BUFFER_DELAY
        model.purge_after = now + BUFFER_DELAY
        model.deleted_at = None
        model.deleted_by_id = actor_id
        model.delete_reason = reason
        _notify_model_auths(
            db,
            model,
            auths,
            type="model_delete_scheduled",
            title=f"模型「{model.name}」将在 {BUFFER_DAYS} 天后删除",
            message=(
                f"模型「{model.name}」已进入 {BUFFER_DAYS} 天删除缓冲期，到期后将删除并撤销授权。"
                "缓冲期内仍可访问，取消删除后通知自动失效。"
            ),
        )


def cancel_model_delete(db: Session, model: Model, *, actor_id: int | None) -> None:
    if model.status != "pending_delete":
        raise LifecycleError("该模型不在 7 天删除缓冲中", code="model_not_pending_delete")
    now = utcnow()
    deadline = _aware(model.delete_after)
    if deadline is not None and deadline <= now:
        raise LifecycleError("删除缓冲期已到期，无法取消", code="model_delete_expired")
    auths = _effective_authorizations(db, model.id, now)
    model.status = "active"
    model.delete_after = None
    model.purge_after = None
    model.deleted_by_id = None
    model.delete_reason = None
    model.deleted_at = None
    _notify_model_auths(
        db,
        model,
        auths,
        type="model_delete_cancelled",
        title=f"模型「{model.name}」的删除已取消",
        message=f"模型「{model.name}」的删除缓冲已取消，你的下载授权继续有效。",
    )


def request_authorization_revoke(
    db: Session,
    auth: Authorization,
    model: Model,
    *,
    actor_id: int | None,
    mode: str,
    reason: str = "author_revoke",
) -> None:
    if mode not in MODES:
        raise LifecycleError("mode 只能是 immediate 或 buffer", code="invalid_mode", status_code=422)
    now = utcnow()
    if auth.status == "revoked" or auth.status == "pending_revoke" and not authorization_is_effective(auth, now):
        raise LifecycleError("授权已撤销或不存在", code="authorization_not_active", status_code=404)
    if auth.status == "pending_revoke" and mode == "buffer":
        raise LifecycleError("该授权已处于 7 天撤销缓冲中", code="authorization_revoke_already_scheduled")
    if auth.status not in ("active", "pending_revoke"):
        raise LifecycleError("授权当前状态不可撤销", code="invalid_authorization_state")
    if mode == "immediate":
        _mark_authorization_revoked(auth, actor_id, now)
        notify_authorization(
            db,
            authorization_id=auth.id,
            user_id=auth.user_id,
            player_uuid=auth.player_uuid,
            type="authorization_revoked",
            title=f"模型「{model.name}」的授权已被撤销",
            message=f"模型「{model.name}」对你的下载授权已被立即撤销。已下载到本地的文件不会被平台远程删除。",
            model_id=model.id,
        )
    else:
        auth.status = "pending_revoke"
        auth.revoke_after = now + BUFFER_DELAY
        auth.purge_after = now + BUFFER_DELAY
        auth.revoked_by_id = actor_id
        auth.revoked_at = None
        notify_authorization(
            db,
            authorization_id=auth.id,
            user_id=auth.user_id,
            player_uuid=auth.player_uuid,
            type="authorization_revoke_scheduled",
            title=f"模型「{model.name}」的授权将在 {BUFFER_DAYS} 天后撤销",
            message=(
                f"模型「{model.name}」对你的授权已进入 {BUFFER_DAYS} 天撤销缓冲期；"
                "缓冲期内仍可访问，取消撤销后通知自动失效。"
            ),
            model_id=model.id,
        )


def cancel_authorization_revoke(
    db: Session, auth: Authorization, model: Model, *, actor_id: int | None
) -> None:
    if auth.status != "pending_revoke":
        raise LifecycleError("该授权不在 7 天撤销缓冲中", code="authorization_not_pending_revoke")
    now = utcnow()
    deadline = _aware(auth.revoke_after)
    if deadline is not None and deadline <= now:
        raise LifecycleError("撤销缓冲期已到期，无法取消", code="authorization_revoke_expired")
    auth.status = "active"
    auth.revoke_after = None
    auth.purge_after = None
    auth.revoked_at = None
    auth.revoked_by_id = None
    notify_authorization(
        db,
        authorization_id=auth.id,
        user_id=auth.user_id,
        player_uuid=auth.player_uuid,
        type="authorization_revoke_cancelled",
        title=f"模型「{model.name}」的授权撤销已取消",
        message=f"模型「{model.name}」的授权撤销缓冲已取消，你的下载授权继续有效。",
        model_id=model.id,
    )


def takedown_model(
    db: Session,
    model: Model,
    *,
    actor_id: int | None,
    revoke_authorizations: bool = False,
    revoke_mode: str = "immediate",
) -> None:
    if model.status == "pending_delete":
        raise LifecycleError("模型已处于删除缓冲，不能下架", code="model_pending_delete")
    if model.status != "active":
        raise LifecycleError("只有上架中的模型可以下架", code="invalid_model_state")
    now = utcnow()
    auths = _effective_authorizations(db, model.id, now)
    model.status = "taken_down"
    model.is_public = False
    if revoke_authorizations:
        for auth in auths:
            if auth.status == "pending_revoke" and revoke_mode == "buffer":
                continue
            request_authorization_revoke(
                db, auth, model, actor_id=actor_id, mode=revoke_mode, reason="admin_takedown"
            )
    notify(
        db,
        type="model_taken_down",
        title=f"模型「{model.name}」已被管理员下架",
        message=f"模型「{model.name}」已从公开市场下架。",
        user_id=model.author_id,
        model_id=model.id,
    )


def restore_takedown_model(db: Session, model: Model, *, actor_id: int | None) -> None:
    if model.status != "taken_down":
        raise LifecycleError("该模型不处于下架状态", code="invalid_model_state")
    model.status = "active"
    notify(
        db,
        type="model_restored",
        title=f"模型「{model.name}」已恢复",
        message=f"模型「{model.name}」已被管理员恢复（仍保持不公开，可重新编辑公开状态）。",
        user_id=model.author_id,
        model_id=model.id,
    )


def _remove_model_files(model: Model, versions: list[ModelVersion], settings: Settings, storage_root, storage=None) -> int:
    """清理模型本体 / 全部版本文件 / 封面；只清理存储根目录内路径。"""

    removed = 0
    paths: set[str] = set()
    if model.local_path:
        paths.add(model.local_path)
    if model.cover_image_path:
        paths.add(model.cover_image_path)
    for version in versions:
        if version.local_path:
            paths.add(version.local_path)
    for path in paths:
        if storage is not None:
            storage.delete(path)
        else:
            normalized = path.replace("\\", "/")
            if normalized.startswith(("models/", "covers/")):
                remove_stored_file(storage_root, path)
            else:
                remove_stored_file(settings.upload_dir, path)
        removed += 1
    return removed


def run_cleanup(db: Session, settings: Settings, *, now: datetime | None = None) -> dict[str, int]:
    """执行到期缓冲、清理已删除模型/已撤销授权的文件与版本旧文件。

    可由管理员手动触发，也由应用 lifespan 的后台定时任务周期性调用。
    版本记录与模型/授权墓碑行永久保留用于审计；这里只做状态推进与文件清理。
    """

    now = _now(now)
    summary = {
        "authorizations_revoked": 0,
        "models_deleted": 0,
        "models_purged": 0,
        "authorizations_purged": 0,
        "version_files_deleted": 0,
    }

    # 1) 7 天缓冲到期：撤销授权
    for auth in db.scalars(
        select(Authorization).where(Authorization.status == "pending_revoke")
    ).all():
        deadline = _aware(auth.revoke_after)
        if deadline is None or deadline > now:
            continue
        model = db.get(Model, auth.model_id)
        _mark_authorization_revoked(auth, auth.revoked_by_id, now)
        summary["authorizations_revoked"] += 1
        if model is not None:
            notify_authorization(
                db,
                authorization_id=auth.id,
                user_id=auth.user_id,
                player_uuid=auth.player_uuid,
                type="authorization_revoked",
                title=f"模型「{model.name}」的授权已到期撤销",
                message=f"模型「{model.name}」对你的授权已于 {BUFFER_DAYS} 天缓冲期结束后撤销。",
                model_id=model.id,
            )

    # 2) 7 天缓冲到期：删除模型并撤销全部有效授权
    for model in db.scalars(select(Model).where(Model.status == "pending_delete")).all():
        deadline = _aware(model.delete_after)
        if deadline is None or deadline > now:
            continue
        auths = _effective_authorizations(db, model.id, now)
        model.status = "deleted"
        model.deleted_at = now
        model.purge_after = now
        summary["models_deleted"] += 1
        for auth in auths:
            _mark_authorization_revoked(auth, model.deleted_by_id, now)
            auth.purge_after = now
        _notify_model_auths(
            db,
            model,
            auths,
            type="model_deleted",
            title=f"模型「{model.name}」已到期删除",
            message=f"模型「{model.name}」的 {BUFFER_DAYS} 天删除缓冲期已结束，模型已删除且授权已撤销。",
        )

    # 3) 清理已删除模型的文件（立即删除 / 缓冲到期后 7 天）
    storage = get_object_storage(db, settings)
    storage_root = getattr(storage, "storage_root", None)
    retention = get_version_retention(db)
    for model in db.scalars(
        select(Model).where(
            Model.status == "deleted",
            Model.purged_at.is_(None),
            or_(Model.purge_after.is_(None), Model.purge_after <= now),
        )
    ).all():
        versions = list(db.scalars(select(ModelVersion).where(ModelVersion.model_id == model.id)).all())
        for version in versions:
            if version.local_path and version.file_deleted_at is None:
                version.file_deleted_at = now
        _remove_model_files(model, versions, settings, storage_root, storage=storage)
        model.status = "purged"
        model.purged_at = now
        summary["models_purged"] += 1

    # 4) 已撤销授权 7 天后标记清理（保留墓碑行做审计；已失效不可访问）
    for auth in db.scalars(
        select(Authorization).where(
            Authorization.status == "revoked",
            Authorization.purged_at.is_(None),
            or_(Authorization.purge_after.is_(None), Authorization.purge_after <= now),
        )
    ).all():
        auth.purged_at = now
        summary["authorizations_purged"] += 1

    # 5) 旧版本文件保留策略（继续保留的模型）
    for model in db.scalars(
        select(Model).where(Model.status.in_(("active", "taken_down", "pending_delete")))
    ).all():
        summary["version_files_deleted"] += apply_version_retention(
            db, model, retention, storage_root, settings.upload_dir, now=now, storage=storage
        )

    db.commit()
    logger.info(
        "lifecycle cleanup done revoked=%s models_deleted=%s models_purged=%s auth_purged=%s version_files=%s",
        summary["authorizations_revoked"],
        summary["models_deleted"],
        summary["models_purged"],
        summary["authorizations_purged"],
        summary["version_files_deleted"],
    )
    return summary
