"""FastAPI 依赖：数据库会话、JWT 当前用户、角色守卫、API Key 鉴权。"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .models import ApiKey, ClientToken, User, utcnow
from .security import (
    API_KEY_HEADER,
    CLIENT_TOKEN_PREFIX,
    TokenError,
    decode_access_token,
    hash_api_key,
    hash_client_token,
)
from .utils import normalize_minecraft_uuid

bearer_scheme = HTTPBearer(auto_error=False, description="POST /api/auth/login 返回的 JWT（Bearer）")


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _unauthorized(detail: str = "未认证或令牌无效") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
    settings: AppSettings,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _unauthorized("缺少 Bearer JWT")
    try:
        payload = decode_access_token(credentials.credentials, settings)
    except TokenError as exc:
        raise _unauthorized(str(exc)) from exc
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise _unauthorized("令牌对应的账号不存在")
    if user.deleted_at is not None or user.status == "deleted":
        raise _unauthorized("账号已被删除")
    if user.status == "disabled":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被管理员禁用")
    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号待审核或未激活")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
    settings: AppSettings,
) -> User | None:
    """可选登录：用于公开封面接口（公开模型匿名可读，私有模型需所有者/管理员）。"""

    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        return None
    try:
        payload = decode_access_token(credentials.credentials, settings)
        user = db.get(User, int(payload["sub"]))
    except (TokenError, ValueError, KeyError, TypeError):
        return None
    if user is None or user.deleted_at is not None or user.status != "active":
        return None
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def require_roles(*allowed: str) -> Callable[..., User]:
    def _guard(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：需要角色 {' / '.join(allowed)}",
            )
        return user

    return _guard


require_admin = require_roles("admin")
require_author_or_admin = require_roles("author", "admin")


def require_api_key(
    db: DbSession,
    x_api_key: Annotated[str | None, Header(alias=API_KEY_HEADER)] = None,
) -> ApiKey:
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效或已禁用的 API Key",
    )
    if not x_api_key or not x_api_key.strip():
        raise invalid
    key_hash = hash_api_key(x_api_key.strip())
    record = db.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.enabled.is_(True)))
    if record is None:
        raise invalid
    return record


# ----------------------------- 独立客户端令牌（/api/client/* 专用） -----------------------------

CLIENT_UUID_HEADER = "X-Minecraft-UUID"


@dataclass(frozen=True)
class ClientTokenContext:
    """客户端令牌鉴权结果：令牌记录 + 账号。每次请求都从数据库重新校验。"""

    token: ClientToken
    user: User


def _client_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def get_client_token_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
    x_minecraft_uuid: Annotated[str | None, Header(alias=CLIENT_UUID_HEADER)] = None,
) -> ClientTokenContext:
    """独立客户端令牌鉴权（只用于 /api/client/*，网页 JWT 不能当客户端令牌）：

    - 只接受 ysm_client_ 前缀的独立客户端令牌；网页登录 JWT / API Key / 空值一律 401；
    - 必须同时携带 X-Minecraft-UUID，且必须等于令牌绑定的 minecraft_uuid（否则 403 mismatch）；
    - 令牌必须有效未撤销、账号必须 active 且未删除、已完成正版 UUID 验证；
    - 校验通过后更新 last_used_at。
    """

    invalid = _client_error(
        status.HTTP_401_UNAUTHORIZED, "client_token_invalid", "客户端令牌无效或已撤销"
    )
    invalid.headers = {"WWW-Authenticate": "Bearer"}
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise invalid
    plain = credentials.credentials.strip()
    if not plain.startswith(CLIENT_TOKEN_PREFIX) or len(plain) <= len(CLIENT_TOKEN_PREFIX):
        raise invalid
    if x_minecraft_uuid is None or not x_minecraft_uuid.strip():
        raise _client_error(
            status.HTTP_401_UNAUTHORIZED, "minecraft_uuid_required", "缺少 X-Minecraft-UUID 请求头"
        )
    try:
        client_uuid = normalize_minecraft_uuid(x_minecraft_uuid)
    except ValueError:
        raise _client_error(
            status.HTTP_401_UNAUTHORIZED, "minecraft_uuid_invalid", "X-Minecraft-UUID 不是合法的 Minecraft UUID"
        ) from None

    token = db.scalar(select(ClientToken).where(ClientToken.token_hash == hash_client_token(plain)))
    if token is None or token.status != "active" or token.revoked_at is not None or not token.is_active:
        raise invalid
    user = db.get(User, token.user_id)
    if user is None or user.deleted_at is not None or user.status == "deleted":
        raise invalid
    if user.status == "disabled":
        raise _client_error(status.HTTP_403_FORBIDDEN, "client_account_disabled", "账号已被管理员禁用")
    if user.status != "active":
        raise _client_error(status.HTTP_403_FORBIDDEN, "client_account_inactive", "账号待审核或未激活")
    if not user.minecraft_verified or not user.minecraft_uuid:
        raise _client_error(
            status.HTTP_403_FORBIDDEN, "minecraft_not_verified", "账号尚未完成 Minecraft 正版 UUID 验证"
        )
    if user.minecraft_uuid != token.minecraft_uuid:
        # 账号绑定的正版 UUID 已变化：旧令牌不再对应本账号，需要重新生成
        raise invalid
    if client_uuid != token.minecraft_uuid:
        raise _client_error(
            status.HTTP_403_FORBIDDEN, "client_token_uuid_mismatch", "该令牌属于其他正版账号"
        )
    token.last_used_at = utcnow()
    db.commit()
    return ClientTokenContext(token=token, user=user)


ClientCurrent = Annotated[ClientTokenContext, Depends(get_client_token_context)]
