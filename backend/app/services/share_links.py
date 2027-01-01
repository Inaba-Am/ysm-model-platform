"""模型分享 / 自动授权链接：随机 token 哈希查找 + 加密存储、公网基础地址与领取频率限制。"""

from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from collections import defaultdict
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import ModelShareLink, SystemSetting, utcnow
from .secret_box import SecretBoxError, decrypt_secret, encrypt_secret
from .settings_service import PUBLIC_BASE_URL, get_text_setting

logger = logging.getLogger(__name__)

SHARE_TOKEN_BYTES = 32
CLAIM_RATE_LIMIT = 120
CLAIM_RATE_WINDOW_SECONDS = 60.0
_claim_hits: dict[str, list[float]] = defaultdict(list)
_claim_lock = threading.Lock()


def reset_claim_rate_limit() -> None:
    with _claim_lock:
        _claim_hits.clear()


def hash_share_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_public_base_url(raw: str | None) -> str | None:
    """校验并规范化后台配置的公网基础地址；空字符串返回 None（未配置）。"""

    value = (raw or "").strip()
    if not value:
        return None
    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise ValueError("PUBLIC_BASE_URL 不是合法的 URL") from exc
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("PUBLIC_BASE_URL 必须是 http/https 绝对地址")
    if parts.username is not None or parts.password is not None:
        raise ValueError("PUBLIC_BASE_URL 不能包含用户名或密码")
    if parts.query or parts.fragment:
        raise ValueError("PUBLIC_BASE_URL 不能包含 query 或 fragment")
    if len(value) > 512:
        raise ValueError("PUBLIC_BASE_URL 过长")
    path = parts.path.rstrip("/")
    return f"{parts.scheme}://{parts.netloc}{path}"


def get_public_base_url(db: Session, settings: Settings) -> str | None:
    """优先读取管理员后台保存的 system_settings.public_base_url（即使为空覆盖 env），否则回退环境变量。"""

    row = db.get(SystemSetting, PUBLIC_BASE_URL)
    raw = row.value if row is not None else getattr(settings, "public_base_url", "")
    try:
        return normalize_public_base_url(raw)
    except ValueError:
        logger.warning("PUBLIC_BASE_URL configuration is invalid; treated as unconfigured")
        return None


def share_url(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/claim/{token}"


def current_link(db: Session, model_id: int) -> ModelShareLink | None:
    return db.scalar(
        select(ModelShareLink)
        .where(ModelShareLink.model_id == model_id, ModelShareLink.revoked_at.is_(None))
        .order_by(ModelShareLink.id.desc())
        .limit(1)
    )


def new_link_record(model_id: int, settings: Settings) -> tuple[str, ModelShareLink]:
    token = secrets.token_urlsafe(SHARE_TOKEN_BYTES)
    now = utcnow()
    record = ModelShareLink(
        model_id=model_id,
        token_hash=hash_share_token(token),
        token_cipher=encrypt_secret(settings.secret_key, token),
        token_prefix=token[:10],
        enabled=True,
        claim_count=0,
        created_at=now,
        revoked_at=None,
    )
    return token, record


def decrypt_link_token(record: ModelShareLink, settings: Settings) -> str | None:
    try:
        return decrypt_secret(settings.secret_key, record.token_cipher)
    except SecretBoxError:
        logger.warning("share link token cannot be decrypted model_id=%s link_id=%s", record.model_id, record.id)
        return None


def find_active_link_by_token(db: Session, token: str) -> ModelShareLink | None:
    token = (token or "").strip()
    if not token or len(token) < 20 or len(token) > 256:
        return None
    return db.scalar(
        select(ModelShareLink).where(
            ModelShareLink.token_hash == hash_share_token(token),
            ModelShareLink.enabled.is_(True),
            ModelShareLink.revoked_at.is_(None),
        )
    )


def check_claim_rate_limit(client_key: str) -> bool:
    """简单内存滑动窗口限流（每 IP 每分钟 30 次领取尝试）；token 本身为 256-bit 随机值。"""

    now = time.monotonic()
    key = client_key or "unknown"
    with _claim_lock:
        hits = [stamp for stamp in _claim_hits[key] if now - stamp < CLAIM_RATE_WINDOW_SECONDS]
        if len(hits) >= CLAIM_RATE_LIMIT:
            _claim_hits[key] = hits
            return False
        hits.append(now)
        _claim_hits[key] = hits
        return True
