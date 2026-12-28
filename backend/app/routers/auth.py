"""账号密码登录（管理员 / 历史本地账号）与当前用户信息。

公开注册已改为 Microsoft OAuth（见 microsoft_oauth.py）；不再接受手填 UUID 注册。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import AppSettings, CurrentUser, DbSession
from ..models import User
from ..schemas import LoginRequest, TokenOut, UserOut
from ..security import create_access_token, verify_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/register", include_in_schema=False)
def register_disabled() -> None:
    """旧的手填 UUID 注册入口已停用，保留明确提示便于旧客户端迁移。"""

    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="手动填写 UUID 的注册方式已停用，请使用 Microsoft OAuth 登录 / 注册",
    )


@router.post("/login", response_model=TokenOut)
def login(payload: LoginRequest, request: Request, db: DbSession, settings: AppSettings) -> TokenOut:
    username = payload.username.strip().lower()
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        # 与存在账号时消耗相近时间，降低用户名枚举的时序信号
        verify_password(payload.password, request.app.state.dummy_hash)
        logger.info("login failed username=%s reason=unknown_user", username[:32])
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    if not user.password_hash.startswith("$2"):
        # OAuth-only 账号没有可用密码哈希；仍做一次等价消耗，避免通过响应时间区分账号类型
        verify_password(payload.password, request.app.state.dummy_hash)
        logger.info("login failed username=%s reason=no_local_password", username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    if not verify_password(payload.password, user.password_hash):
        logger.info("login failed username=%s reason=bad_password", username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    if user.deleted_at is not None or user.status == "deleted":
        logger.info("login blocked id=%s reason=deleted", user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被删除")
    if user.status == "disabled":
        logger.info("login blocked id=%s reason=disabled", user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被管理员禁用")
    if user.status != "active":
        logger.info("login blocked id=%s reason=status_%s", user.id, user.status)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号待管理员审批，暂时无法登录",
        )
    token, expires_in = create_access_token(user.id, user.username, user.role, settings)
    logger.info("login ok id=%s role=%s", user.id, user.role)
    return TokenOut(
        access_token=token,
        token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
