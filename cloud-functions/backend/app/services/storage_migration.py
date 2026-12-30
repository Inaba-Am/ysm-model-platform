"""上传模型文件存储迁移：复制 → 校验 → 单事务更新相对路径与配置 → 切换。

安全原则：
- 外链模型（source_type=url，local_path=NULL）不参与迁移；
- 任一预检 / 复制 / 校验失败都发生在数据库提交之前，旧 storage_root 与 local_path 保持不变；
- 旧目录文件只复制不删除，迁移成功或失败都不会丢失原文件；
- 新 local_path 统一为相对 storage_root 的 POSIX 风格路径（models/<文件名>）。
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Model
from .settings_service import STORAGE_ROOT, set_text_setting
from .storage import is_legacy_local_path
from .storage_config import (
    MANAGED_PREFIXES,
    MODELS_DIR,
    TMP_DIR,
    StorageConfigError,
    get_storage_config,
    validate_and_prepare_storage_root,
)

logger = logging.getLogger(__name__)
COPY_CHUNK = 1024 * 1024


class StorageMigrationError(Exception):
    """迁移失败，可安全展示给管理员。"""


@dataclass(frozen=True)
class MigrationEntry:
    model_id: int
    model_name: str
    old_local_path: str
    new_local_path: str
    source: Path
    target: Path
    expected_sha256: str
    expected_size: int
    legacy: bool


@dataclass(frozen=True)
class MigrationResult:
    previous_root: str
    new_root: str
    files_total: int
    files_copied: int
    files_reused: int
    legacy_migrated: int
    bytes_copied: int
    old_files_retained: bool
    message: str


def count_upload_models(db: Session) -> tuple[int, int]:
    """返回 (上传模型记录数, 声明的总字节数)。外链模型与已软删除墓碑不计入。"""

    row = db.execute(
        select(func.count(Model.id), func.coalesce(func.sum(Model.file_size), 0)).where(
            Model.source_type == "upload", Model.status.notin_(("deleted", "purged"))
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0)


def count_legacy_upload_models(db: Session) -> int:
    count = 0
    for model in db.scalars(
        select(Model).where(
            Model.source_type == "upload", Model.status.notin_(("deleted", "purged"))
        )
    ):
        if is_legacy_local_path(model.local_path):
            count += 1
    return count


def _file_digest(path: Path) -> tuple[str, int]:
    hasher = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(COPY_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            hasher.update(chunk)
    return hasher.hexdigest(), size


def _matches_expected(path: Path, expected_sha256: str, expected_size: int) -> bool:
    try:
        if not path.is_file() or path.stat().st_size != expected_size:
            return False
        sha, size = _file_digest(path)
        return size == expected_size and sha == expected_sha256.lower()
    except OSError:
        return False


def build_migration_plan(db: Session, settings: Settings, target_root: Path) -> list[MigrationEntry]:
    """为全部 source_type=upload 的模型生成迁移项；外链模型完全忽略。"""

    current = get_storage_config(db, settings)
    entries: list[MigrationEntry] = []
    for model in db.scalars(
        select(Model)
        .where(Model.source_type == "upload", Model.status.notin_(("deleted", "purged")))
        .order_by(Model.id.asc())
    ):
        local_path = model.local_path
        if not local_path:
            raise StorageMigrationError(f"模型 #{model.id}「{model.name}」缺少 local_path，无法迁移")
        expected_sha = (model.sha256_hash or "").lower()
        if len(expected_sha) != 64 or model.file_size is None or model.file_size < 0:
            raise StorageMigrationError(f"模型 #{model.id}「{model.name}」缺少有效的 SHA-256 / 文件大小，无法校验迁移")
        if is_legacy_local_path(local_path):
            # 旧版仅生成裸文件名；出现路径分隔符 / 穿越 / 绝对路径一律视为异常数据
            if "/" in local_path or "\\" in local_path or Path(local_path).is_absolute() or local_path in {".", ".."}:
                raise StorageMigrationError(f"模型 #{model.id} 的旧 local_path 不合法，拒绝迁移：{local_path!r}")
            new_rel = f"{MODELS_DIR}/{local_path}"
            source = settings.upload_dir / local_path
            legacy = True
        else:
            normalized = local_path.replace("\\", "/")
            rel = Path(normalized)
            if rel.is_absolute() or any(part == ".." for part in rel.parts) or not normalized.startswith(MANAGED_PREFIXES):
                raise StorageMigrationError(f"模型 #{model.id} 的 local_path 不是 storage_root 下的合法相对路径：{local_path!r}")
            new_rel = normalized
            source = current.effective_root / Path(*rel.parts)
            legacy = False
        target = target_root / Path(*Path(new_rel).parts)
        if not source.is_file():
            raise StorageMigrationError(f"源文件缺失，模型 #{model.id}「{model.name}」：{source}")
        entries.append(
            MigrationEntry(
                model_id=model.id,
                model_name=model.name,
                old_local_path=local_path,
                new_local_path=new_rel,
                source=source,
                target=target,
                expected_sha256=expected_sha,
                expected_size=int(model.file_size),
                legacy=legacy,
            )
        )
    return entries


def _copy_and_verify(entry: MigrationEntry, stage_dir: Path, staging_index: int) -> None:
    stage = stage_dir / f"{staging_index:06d}-{uuid.uuid4().hex}.part"
    try:
        stage.parent.mkdir(parents=True, exist_ok=True)
        if not entry.source.is_file():
            raise StorageMigrationError(f"复制前源文件不存在：模型 #{entry.model_id} {entry.source}")
        # 1) 流式复制，同时计算源内容哈希与大小
        hasher = hashlib.sha256()
        size = 0
        with open(entry.source, "rb") as src, open(stage, "wb") as dst:
            while True:
                chunk = src.read(COPY_CHUNK)
                if not chunk:
                    break
                hasher.update(chunk)
                size += len(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        if size != entry.expected_size or hasher.hexdigest() != entry.expected_sha256:
            raise StorageMigrationError(
                f"源文件校验失败，模型 #{entry.model_id}「{entry.model_name}」的内容与数据库 SHA-256/大小不一致"
            )
        # 2) 重新读取已写入的新目录临时文件，确认落盘内容正确（复制 → 校验）
        staged_sha, staged_size = _file_digest(stage)
        if staged_size != entry.expected_size or staged_sha != entry.expected_sha256:
            raise StorageMigrationError(f"复制到新目录后的校验失败，模型 #{entry.model_id}「{entry.model_name}」")
        # 3) 校验通过后才原子移动到最终位置
        entry.target.parent.mkdir(parents=True, exist_ok=True)
        if entry.target.exists():
            if not _matches_expected(entry.target, entry.expected_sha256, entry.expected_size):
                raise StorageMigrationError(f"目标文件已存在且校验不一致，拒绝覆盖：{entry.target}")
            return  # 并发情况下已有相同且校验通过的文件，复用
        os.replace(stage, entry.target)
    except StorageMigrationError:
        raise
    except OSError as exc:
        raise StorageMigrationError(
            f"复制模型 #{entry.model_id}「{entry.model_name}」失败：{exc.strerror or type(exc).__name__}"
        ) from exc


def migrate_storage(db: Session, settings: Settings, target_root: str | None = None) -> MigrationResult:
    """迁移全部上传模型到目标 storage_root 并原子切换。

    target_root 为空时迁移到当前生效根目录（用于把旧版 UPLOAD_DIR 文件收养进 ./storage/models）。
    """

    current = get_storage_config(db, settings)
    requested = target_root.strip() if isinstance(target_root, str) else ""
    target_text = requested or str(current.effective_root)
    resolved_target = validate_and_prepare_storage_root(target_text, settings)
    plan = build_migration_plan(db, settings, resolved_target)

    # 预检：目标已存在则必须与期望内容一致；不存在的才需要复制并检查可用空间
    needed_bytes = 0
    planned_targets: set[str] = set()
    for entry in plan:
        source_same_as_target = os.path.normcase(str(entry.source.resolve())) == os.path.normcase(str(entry.target.resolve()))
        if source_same_as_target:
            if not _matches_expected(entry.target, entry.expected_sha256, entry.expected_size):
                raise StorageMigrationError(
                    f"当前存储中的文件已损坏或与数据库不一致：模型 #{entry.model_id}「{entry.model_name}」"
                )
            continue
        if entry.target.exists():
            if not entry.target.is_file() or not _matches_expected(entry.target, entry.expected_sha256, entry.expected_size):
                raise StorageMigrationError(f"目标位置已存在不同内容的文件，拒绝覆盖：{entry.target}")
            continue
        key = os.path.normcase(str(entry.target.resolve()))
        if key not in planned_targets:
            planned_targets.add(key)
            needed_bytes += entry.expected_size
    if needed_bytes:
        try:
            free = shutil.disk_usage(resolved_target).free
        except OSError as exc:
            raise StorageMigrationError(f"无法读取目标磁盘可用空间：{exc}") from exc
        if needed_bytes > free:
            raise StorageMigrationError(
                f"目标存储位置可用空间不足：需要 {needed_bytes} 字节，可用 {free} 字节；未修改任何配置或数据库"
            )

    stage_dir = resolved_target / TMP_DIR / f"migrate-{uuid.uuid4().hex}"
    files_copied = 0
    files_reused = 0
    bytes_copied = 0
    try:
        for index, entry in enumerate(plan):
            source_same_as_target = os.path.normcase(str(entry.source.resolve())) == os.path.normcase(str(entry.target.resolve()))
            if source_same_as_target or entry.target.exists():
                files_reused += 1
                continue
            _copy_and_verify(entry, stage_dir, index)
            files_copied += 1
            bytes_copied += entry.expected_size
    except StorageMigrationError:
        raise
    except OSError as exc:
        raise StorageMigrationError(f"迁移过程中发生文件系统错误：{exc.strerror or type(exc).__name__}") from exc
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)

    # 所有文件已复制并校验：单事务更新 local_path 与 storage_root，随后提交即切换配置
    try:
        for entry in plan:
            model = db.get(Model, entry.model_id)
            if model is None or model.source_type != "upload":
                raise StorageMigrationError(f"迁移期间模型 #{entry.model_id} 记录发生变化，已放弃切换配置")
            if model.local_path != entry.new_local_path:
                model.local_path = entry.new_local_path
        set_text_setting(db, STORAGE_ROOT, str(resolved_target))
        db.commit()
    except StorageMigrationError:
        db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001 - 数据库 / 提交错误统一回滚
        db.rollback()
        logger.exception("Failed to update database during storage migration; old config retained")
        raise StorageMigrationError("更新数据库或切换存储配置失败，已回滚并保留旧配置与全部原文件") from exc

    legacy_migrated = sum(1 for entry in plan if entry.legacy)
    if files_copied or files_reused:
        message = (
            f"存储迁移完成：复制并校验 {files_copied} 个文件，复用 {files_reused} 个已通过校验的文件；"
            "数据库相对路径与 storage_root 已切换，旧目录副本保留。"
        )
    else:
        message = "存储根目录已切换，当前没有需要迁移的上传模型文件。"
    logger.info(
        "storage migration committed previous=%s new=%s total=%s copied=%s reused=%s legacy=%s bytes=%s",
        current.effective_root,
        resolved_target,
        len(plan),
        files_copied,
        files_reused,
        legacy_migrated,
        bytes_copied,
    )
    return MigrationResult(
        previous_root=str(current.effective_root),
        new_root=str(resolved_target),
        files_total=len(plan),
        files_copied=files_copied,
        files_reused=files_reused,
        legacy_migrated=legacy_migrated,
        bytes_copied=bytes_copied,
        old_files_retained=True,
        message=message,
    )
