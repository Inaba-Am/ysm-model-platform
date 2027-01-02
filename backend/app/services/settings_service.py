"""system_settings 键值表的读写封装。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import SystemSetting

AUTO_APPROVE_AUTHORS = "auto_approve_authors"
# 安全默认：新作者先进入 pending，由管理员审批后激活
DEFAULT_AUTO_APPROVE_AUTHORS = False

MICROSOFT_OAUTH_ENABLED = "microsoft_oauth_enabled"
MICROSOFT_CLIENT_ID = "microsoft_client_id"
MICROSOFT_TENANT_ID = "microsoft_tenant_id"
MICROSOFT_REDIRECT_URI = "microsoft_redirect_uri"
# 只保存 Fernet 密文；明文仅在管理员提交表单与令牌交换的内存中使用
MICROSOFT_CLIENT_SECRET_ENCRYPTED = "microsoft_client_secret_encrypted"

STORAGE_ROOT = "storage_root"
DEFAULT_STORAGE_ROOT = "./storage"

# 阶段一增量：上传限制与版本保留策略
MAX_MODEL_UPLOAD_BYTES = "max_model_upload_bytes"
MAX_COVER_UPLOAD_BYTES = "max_cover_upload_bytes"
MODEL_VERSION_RETENTION_MODE = "model_version_retention_mode"  # count | days
MODEL_VERSION_RETENTION_COUNT = "model_version_retention_count"
MODEL_VERSION_RETENTION_DAYS = "model_version_retention_days"

DEFAULT_VERSION_RETENTION_MODE = "count"
DEFAULT_VERSION_RETENTION_COUNT = 3
DEFAULT_VERSION_RETENTION_DAYS = 30
VERSION_RETENTION_MODES = ("count", "days")

# 同 SHA-256 重复内容上传策略：默认 false = 先提示、作者确认后可继续登记/更新；true = 阻止重复上传
DUPLICATE_SHA256_BLOCK_UPLOAD = "duplicate_sha256_block_upload"
DEFAULT_DUPLICATE_SHA256_BLOCK_UPLOAD = False

# 公网基础地址（管理员后台可写；用于拼装 /claim/<token> 分享链接）
PUBLIC_BASE_URL = "public_base_url"

# 每玩家最大有效授权数：默认 10；0 表示不限制；只限制新增，不自动撤销已有超限授权
MAX_AUTHORIZATIONS_PER_PLAYER = "max_authorizations_per_player"
DEFAULT_MAX_AUTHORIZATIONS_PER_PLAYER = 10

DEFAULT_SETTINGS: dict[str, str] = {
    AUTO_APPROVE_AUTHORS: "true" if DEFAULT_AUTO_APPROVE_AUTHORS else "false",
    MICROSOFT_OAUTH_ENABLED: "false",
    MICROSOFT_CLIENT_ID: "",
    MICROSOFT_TENANT_ID: "",
    MICROSOFT_REDIRECT_URI: "",
    MICROSOFT_CLIENT_SECRET_ENCRYPTED: "",
    STORAGE_ROOT: DEFAULT_STORAGE_ROOT,
    DUPLICATE_SHA256_BLOCK_UPLOAD: "true" if DEFAULT_DUPLICATE_SHA256_BLOCK_UPLOAD else "false",
}


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    return default


def get_bool_setting(db: Session, key: str, default: bool) -> bool:
    row = db.get(SystemSetting, key)
    return _parse_bool(row.value if row is not None else None, default)


def get_text_setting(db: Session, key: str, default: str = "") -> str:
    row = db.get(SystemSetting, key)
    return row.value if row is not None else default


def set_text_setting(db: Session, key: str, value: str) -> None:
    """写入单个键但不提交，调用方用一次 commit 保证一组配置原子生效。"""

    row = db.get(SystemSetting, key)
    if row is None:
        db.add(SystemSetting(key=key, value=value))
    else:
        row.value = value


def set_bool_setting(db: Session, key: str, value: bool) -> None:
    stored = "true" if value else "false"
    set_text_setting(db, key, stored)
    db.commit()


def get_int_setting(db: Session, key: str, default: int, *, minimum: int = 0, maximum: int | None = None) -> int:
    """读取整数配置；损坏值回退默认值，非法范围按边界收敛（写入时已校验）。"""

    raw = get_text_setting(db, key, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def ensure_default_settings(db: Session) -> None:
    changed = False
    for key, value in DEFAULT_SETTINGS.items():
        if db.get(SystemSetting, key) is None:
            db.add(SystemSetting(key=key, value=value))
            changed = True
    if changed:
        db.commit()
