"""FastAPI 依赖：数据库会话、JWT 当前用户、角色守卫、API Key 鉴权。"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .models import ApiKey, User
from .security import API_KEY_HEADER, TokenError, decode_access_token, hash_api_key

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
