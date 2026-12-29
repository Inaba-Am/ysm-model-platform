"""密码哈希、JWT 签发/校验、API Key 生成与哈希。"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from .config import Settings

API_KEY_PREFIX = "ysm_"
API_KEY_HEADER = "X-API-Key"
# 独立客户端令牌：与网页登录 JWT 完全不同的凭证类型，前缀便于快速拒绝网页 JWT
CLIENT_TOKEN_PREFIX = "ysm_client_"


class TokenError(Exception):
    """JWT 缺失、过期、签名不符或载荷非法。"""


# ----------------------------- 密码 -----------------------------


def hash_password(password: str, rounds: int = 12) -> str:
    raw = password.encode("utf-8")
    if len(raw) > 72:
        raise ValueError("password exceeds bcrypt 72-byte limit")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=rounds)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        # 超过 72 字节的口令不可能由本系统写入，直接判定不匹配
        return False


def make_dummy_hash(rounds: int = 12) -> str:
    """用于用户名不存在时的等时校验，降低用户名枚举的时序差异。"""

    return hash_password(secrets.token_urlsafe(16), rounds=rounds)


# ----------------------------- JWT -----------------------------


def create_access_token(user_id: int, username: str, role: str, settings: Settings) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    expires_in = settings.access_token_expire_days * 86400
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("令牌已过期，请重新登录") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("令牌无效") from exc
    if not isinstance(payload.get("sub"), str) or not payload["sub"].isdigit():
        raise TokenError("令牌载荷无效")
    return payload


# ----------------------------- API Key -----------------------------


def generate_api_key() -> str:
    # token_urlsafe(32) 提供 256 bit 随机性；明文只在生成时返回一次
    return API_KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(plain_key: str) -> str:
    # 高熵随机密钥无需慢哈希，SHA-256 足以支持按哈希索引查询
    return hashlib.sha256(plain_key.encode("utf-8")).hexdigest()


# ----------------------------- 客户端令牌 -----------------------------


def generate_client_token() -> str:
    """生成独立客户端令牌：ysm_client_ + 256 bit 随机值；明文只在生成时返回一次。"""

    return CLIENT_TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_client_token(plain_token: str) -> str:
    """客户端令牌只保存 SHA-256 哈希（高熵随机值无需慢哈希，可按哈希建索引查询）。"""

    return hashlib.sha256(plain_token.encode("utf-8")).hexdigest()


def client_token_prefix(plain_token: str) -> str:
    """列表展示用前缀：固定前缀 + 随机部分前 8 位，不泄露完整令牌。"""

    return plain_token[: len(CLIENT_TOKEN_PREFIX) + 8]
