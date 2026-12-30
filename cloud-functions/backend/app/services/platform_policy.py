"""平台增量策略：上传大小上限与旧版本保留规则（数据库设置 + Settings 默认值）。"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..config import Settings
from .settings_service import (
    DEFAULT_VERSION_RETENTION_COUNT,
    DEFAULT_VERSION_RETENTION_DAYS,
    DEFAULT_VERSION_RETENTION_MODE,
    MAX_COVER_UPLOAD_BYTES,
    MAX_MODEL_UPLOAD_BYTES,
    MODEL_VERSION_RETENTION_COUNT,
    MODEL_VERSION_RETENTION_DAYS,
    MODEL_VERSION_RETENTION_MODE,
    VERSION_RETENTION_MODES,
    get_int_setting,
    get_text_setting,
)


@dataclass(frozen=True)
class VersionRetention:
    mode: str
    count: int
    days: int


def get_model_upload_limit(db: Session, settings: Settings) -> int:
    """后台未保存过 max_model_upload_bytes 时使用部署配置（默认 20MB）。"""

    return get_int_setting(db, MAX_MODEL_UPLOAD_BYTES, settings.max_upload_bytes, minimum=1)


def get_cover_upload_limit(db: Session, settings: Settings) -> int:
    """后台未保存过 max_cover_upload_bytes 时使用部署配置（默认 5MB）。"""

    return get_int_setting(db, MAX_COVER_UPLOAD_BYTES, settings.max_cover_upload_bytes, minimum=1)


def get_version_retention(db: Session) -> VersionRetention:
    mode = get_text_setting(db, MODEL_VERSION_RETENTION_MODE, "").strip().lower()
    if mode not in VERSION_RETENTION_MODES:
        mode = DEFAULT_VERSION_RETENTION_MODE
    count = get_int_setting(
        db, MODEL_VERSION_RETENTION_COUNT, DEFAULT_VERSION_RETENTION_COUNT, minimum=0, maximum=100
    )
    days = get_int_setting(
        db, MODEL_VERSION_RETENTION_DAYS, DEFAULT_VERSION_RETENTION_DAYS, minimum=0, maximum=3650
    )
    return VersionRetention(mode=mode, count=count, days=days)
