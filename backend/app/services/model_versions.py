"""模型版本快照与旧版本文件保留策略。

每次内容更新（外链切换或重新上传）都会新增一条版本记录；旧版本数据库记录永久保留，
仅按照后台配置的保留策略清理旧文件并把 file_deleted_at 置位。
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Model, ModelVersion, utcnow
from .platform_policy import VersionRetention
from .storage import remove_stored_file

logger = logging.getLogger(__name__)


def snapshot(model: Model, *, is_current: bool, now=None) -> ModelVersion:
    return ModelVersion(
        model_id=model.id,
        name=model.name,
        description=model.description or "",
        version=model.version or "未标注",
        source_type=model.source_type,
        download_url=model.download_url,
        local_path=model.local_path,
        sha256_hash=model.sha256_hash,
        file_size=model.file_size,
        is_public=bool(model.is_public),
        cover_image_path=model.cover_image_path,
        is_current=is_current,
        file_deleted_at=None,
        created_at=now or utcnow(),
    )


def ensure_current_version(db: Session, model: Model) -> ModelVersion:
    current = db.scalar(
        select(ModelVersion)
        .where(ModelVersion.model_id == model.id, ModelVersion.is_current.is_(True))
        .order_by(ModelVersion.id.desc())
        .limit(1)
    )
    if current is None:
        current = snapshot(model, is_current=True, now=model.updated_at or model.created_at)
        db.add(current)
        db.flush()
    return current


def add_current_version(db: Session, model: Model, now=None) -> ModelVersion:
    """内容更新后：旧 current 标记为非当前，并追加新的当前版本记录。"""

    db.execute(
        ModelVersion.__table__.update()
        .where(ModelVersion.model_id == model.id, ModelVersion.is_current.is_(True))
        .values(is_current=False)
    )
    current = snapshot(model, is_current=True, now=now)
    db.add(current)
    db.flush()
    return current


def sync_current_version_metadata(db: Session, model: Model) -> None:
    """仅元数据变化（简介/版本标签/公开状态/封面）时同步当前版本快照，不新增版本。"""

    current = ensure_current_version(db, model)
    current.name = model.name
    current.description = model.description or ""
    current.version = model.version or "未标注"
    current.is_public = bool(model.is_public)
    current.cover_image_path = model.cover_image_path


def _in_use_paths(db: Session, model: Model) -> set[str]:
    paths: set[str] = set()
    if model.local_path and model.status not in ("deleted", "purged"):
        paths.add(model.local_path)
    for version in db.scalars(
        select(ModelVersion).where(
            ModelVersion.model_id == model.id,
            ModelVersion.file_deleted_at.is_(None),
            ModelVersion.local_path.is_not(None),
        )
    ).all():
        if version.is_current or version.file_deleted_at is None:
            paths.add(version.local_path or "")
    paths.discard("")
    return paths


def apply_version_retention(
    db: Session,
    model: Model,
    retention: VersionRetention,
    storage_root,
    legacy_upload_dir,
    *,
    now=None,
    storage=None,
) -> int:
    """按策略清理旧版本文件；版本记录永久保留，只标记 file_deleted_at。返回清理文件数。"""

    now = now or utcnow()
    old_versions = list(
        db.scalars(
            select(ModelVersion)
            .where(
                ModelVersion.model_id == model.id,
                ModelVersion.is_current.is_(False),
                ModelVersion.local_path.is_not(None),
                ModelVersion.file_deleted_at.is_(None),
            )
            .order_by(ModelVersion.created_at.desc(), ModelVersion.id.desc())
        ).all()
    )
    if retention.mode == "days":
        cutoff = now - timedelta(days=retention.days)
        drop = [
            v
            for v in old_versions
            if (v.created_at.replace(tzinfo=now.tzinfo) if v.created_at.tzinfo is None else v.created_at)
            < cutoff
        ]
    else:
        drop = old_versions[max(0, retention.count) :]
    if not drop:
        return 0
    # 清理前把要删除的路径排除在“仍被使用”的集合之外重新计算
    drop_ids = {v.id for v in drop}
    in_use: set[str] = set()
    if model.local_path and model.status not in ("deleted", "purged"):
        in_use.add(model.local_path)
    for version in db.scalars(
        select(ModelVersion).where(
            ModelVersion.model_id == model.id,
            ModelVersion.file_deleted_at.is_(None),
            ModelVersion.local_path.is_not(None),
        )
    ).all():
        if version.id not in drop_ids:
            in_use.add(version.local_path or "")
    deleted_count = 0
    for version in drop:
        version.file_deleted_at = now
        path = version.local_path or ""
        if path and path not in in_use:
            if storage is not None:
                storage.delete(path)
            elif path.replace("\\", "/").startswith(("models/", "covers/")):
                remove_stored_file(storage_root, path)
            else:
                remove_stored_file(legacy_upload_dir, path)
            deleted_count += 1
    return deleted_count
