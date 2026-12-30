"""开发测试模式（DEV_TEST_LOGIN_ENABLED=true）专用能力：

- 模拟微软验证登录：输入真实 Minecraft 正版 UUID + 正版名，按已验证 UUID 查找或创建账号并登录；
- 管理员把 TestAdmin / TestAuthor / TestUser 绑定到真实正版 UUID / 正版名（标记已验证）。

所有入口在路由内再次检查 settings.dev_test_login_enabled；生产（false）一律 403，不依赖前端隐藏。
"""

from __future__ import annotations

import logging
import re
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..deps import AppSettings, DbSession, require_admin
from ..models import Authorization, User, utcnow
from ..schemas import (
    DevSimulatedLoginRequest,
    DevTestAccountOut,
    DevTestAccountUpdate,
    TokenOut,
    UserOut,
)
from ..security import create_access_token
from ..services.notifications import backfill_user_notifications
from ..services.profiles import unique_display_name
from ..services.test_accounts import (
    TEST_ACCOUNTS,
    TestAccountSpec,
    resolve_test_account,
    seed_test_accounts,
)
from ..services.accounts import release_legacy_uuid_claims
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

auth_router = APIRouter(prefix="/api/auth", tags=["开发测试"])
admin_router = APIRouter(prefix="/api/admin", tags=["开发测试"])

AdminUser = Annotated[User, Depends(require_admin)]
KEY_BY_ROLE = {"admin": "admin", "author": "author", "player": "user"}
MC_NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")


def _require_dev_enabled(settings) -> None:
    if not settings.dev_test_login_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "dev_test_login_disabled",
                "message": "开发测试登录未启用（DEV_TEST_LOGIN_ENABLED=false），生产环境只允许 Microsoft OAuth",
            },
        )


def _clean_mc_uuid(raw: str) -> str:
    try:
        return normalize_minecraft_uuid(raw)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="minecraft_uuid 不是合法的 Minecraft UUID（支持带 / 不带连字符，自动规范化）",
        ) from None


def _clean_mc_name(raw: str) -> str:
    name = (raw or "").strip()
    if not MC_NAME_RE.fullmatch(name):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="minecraft_name 需为 3–16 位字母、数字或下划线（Minecraft 正版玩家名）",
        )
    return name


def _unusable_password() -> str:
    # 不是合法 bcrypt 哈希：这些账号只能走 OAuth（或开发模式模拟验证），不能密码登录
    return "!oauth!" + secrets.token_urlsafe(24)


def _unique_username(db, minecraft_name: str, minecraft_uuid: str) -> str:
    base = minecraft_name.lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,32}", base):
        base = f"mc_{minecraft_uuid.replace('-', '')[:8]}"
    if db.scalar(select(User.id).where(User.username == base)) is None:
        return base
    suffix = minecraft_uuid.replace("-", "")[:6]
    candidate = f"{base[:24]}_{suffix}"
    counter = 1
    while db.scalar(select(User.id).where(User.username == candidate)) is not None:
        candidate = f"{base[:20]}_{suffix}_{counter}"
        counter += 1
    return candidate


def _link_uuid_records(db, user: User) -> None:
    """把按该 UUID 预授权 / 预投递的未关联记录回填到已验证账号（与 OAuth 首次绑定语义一致）。"""

    db.execute(
        update(Authorization)
        .where(Authorization.player_uuid == user.minecraft_uuid, Authorization.user_id.is_(None))
        .values(user_id=user.id)
    )
    backfill_user_notifications(db, user)


def _account_out(spec: TestAccountSpec, user: User) -> DevTestAccountOut:
    return DevTestAccountOut(
        key=KEY_BY_ROLE.get(spec.role, spec.role),
        label=spec.label,
        username=user.username,
        role=user.role,
        status=user.status,
        minecraft_uuid=user.minecraft_uuid,
        minecraft_name=user.minecraft_name,
        minecraft_verified=user.minecraft_verified,
    )


# ------------------------------------------------------------------ 模拟微软验证登录（登录页开发入口）


@auth_router.post("/dev-login/simulate-microsoft", response_model=TokenOut)
def dev_simulate_microsoft_login(
    payload: DevSimulatedLoginRequest, db: DbSession, settings: AppSettings
) -> TokenOut:
    """仅开发测试模式：按真实正版 UUID 查找或创建已验证账号并签发登录令牌。

    - 已存在已验证账号：必须 active 未删除（禁用 / 删除 / 待审批与真实 OAuth 一样拒绝）；刷新 minecraft_name；
    - 不存在：创建 active、role=player、已验证、OAuth-only 占位密码的新账号；
    - 回填该 UUID 的未关联授权与通知；不改变已有账号角色，不经过微软 / Minecraft 网络请求。
    """

    _require_dev_enabled(settings)
    mc_uuid = _clean_mc_uuid(payload.minecraft_uuid)
    mc_name = _clean_mc_name(payload.minecraft_name)

    existing = db.scalar(
        select(User).where(
            User.minecraft_uuid == mc_uuid,
            User.minecraft_verified_at.is_not(None),
            User.deleted_at.is_(None),
        )
    )
    if existing is not None:
        if existing.deleted_at is not None or existing.status == "deleted":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "account_disabled", "message": "该账号已被管理员删除或禁用，无法登录"},
            )
        if existing.status == "disabled":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "account_disabled", "message": "该账号已被管理员禁用，无法登录"},
            )
        if existing.status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "author_pending", "message": "账号待管理员审批，通过后才能登录"},
            )
        previous_name = existing.minecraft_name
        release_legacy_uuid_claims(db, mc_uuid)
        existing.minecraft_name = mc_name
        if not existing.display_name or existing.display_name in (previous_name, existing.username):
            existing.display_name = unique_display_name(
                db, mc_name, suffix=mc_uuid, exclude_user_id=existing.id
            )
        _link_uuid_records(db, existing)
        db.commit()
        db.refresh(existing)
        user = existing
    else:
        username = _unique_username(db, mc_name, mc_uuid)
        display_name = unique_display_name(db, mc_name, suffix=mc_uuid)
        # 新约束只对未删除记录唯一：让历史未验证同 UUID 账号释放占用，再创建新的已验证账号。
        release_legacy_uuid_claims(db, mc_uuid)
        user = User(
            username=username,
            password_hash=_unusable_password(),
            minecraft_uuid=mc_uuid,
            minecraft_name=mc_name,
            minecraft_verified_at=utcnow(),
            role="player",
            status="active",
            display_name=display_name,
        )
        db.add(user)
        try:
            db.flush()
            _link_uuid_records(db, user)
            db.commit()
        except IntegrityError:
            db.rollback()
            raced = db.scalar(
                select(User).where(
                    User.minecraft_uuid == mc_uuid,
                    User.minecraft_verified_at.is_not(None),
                    User.deleted_at.is_(None),
                )
            )
            if raced is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail="模拟验证登录失败：账号冲突，请重试"
                ) from None
            if raced.deleted_at is not None or raced.status != "active":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={"code": "account_disabled", "message": "该账号当前不可登录"},
                ) from None
            user = raced
        db.refresh(user)

    token, expires_in = create_access_token(user.id, user.username, user.role, settings)
    logger.info(
        "dev simulated microsoft login user_id=%s username=%s minecraft_uuid=%s",
        user.id,
        user.username,
        mc_uuid,
    )
    return TokenOut(
        access_token=token,
        token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


# ------------------------------------------------------------------ 管理员编辑测试账号绑定（仅开发测试模式）


@admin_router.get("/dev-test-accounts", response_model=list[DevTestAccountOut])
def list_dev_test_accounts(db: DbSession, _admin: AdminUser, settings: AppSettings) -> list[DevTestAccountOut]:
    _require_dev_enabled(settings)
    seed_test_accounts(db, settings)
    rows: list[DevTestAccountOut] = []
    for spec in TEST_ACCOUNTS:
        user = db.scalar(select(User).where(User.username == spec.username))
        if user is not None:
            rows.append(_account_out(spec, user))
    return rows


@admin_router.patch("/dev-test-accounts/{account}", response_model=DevTestAccountOut)
def update_dev_test_account(
    account: str,
    payload: DevTestAccountUpdate,
    db: DbSession,
    _admin: AdminUser,
    settings: AppSettings,
) -> DevTestAccountOut:
    """仅开发测试模式：把指定测试账号绑定到真实正版 UUID / 正版名（标记已验证）或清除绑定。

    - minecraft_uuid 与 minecraft_name 必须同时提供，或同时留空以清除绑定；
    - UUID 规范化、正版名校验；UUID 已被其他已验证账号绑定 → 409；
    - 修改后该测试账号可正常登录并生成绑定到新 UUID 的独立客户端令牌；旧令牌因 UUID 不再匹配自动失效。
    """

    _require_dev_enabled(settings)
    spec = resolve_test_account(account)
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未知测试账号，请使用 admin / author / user 或 TestAdmin / TestAuthor / TestUser",
        )
    seed_test_accounts(db, settings)
    user = db.scalar(select(User).where(User.username == spec.username))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试账号不存在，请运行种子脚本")

    raw_uuid = (payload.minecraft_uuid or "").strip()
    raw_name = (payload.minecraft_name or "").strip()
    if bool(raw_uuid) != bool(raw_name):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="minecraft_uuid 与 minecraft_name 需要同时提供，或同时留空以清除绑定",
        )
    previous_name = user.minecraft_name
    if raw_uuid:
        mc_uuid = _clean_mc_uuid(raw_uuid)
        mc_name = _clean_mc_name(raw_name)
        conflict = db.scalar(
            select(User).where(
                User.minecraft_uuid == mc_uuid,
                User.deleted_at.is_(None),
                User.id != user.id,
            )
        )
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "minecraft_uuid_conflict",
                    "message": f"该 Minecraft UUID 已被账号 {conflict.username} 绑定，请先解除或换一个 UUID",
                },
            )
        user.minecraft_uuid = mc_uuid
        user.minecraft_name = mc_name
        user.minecraft_verified_at = utcnow()
        if not user.display_name or user.display_name in (previous_name, user.username, spec.label):
            user.display_name = unique_display_name(db, mc_name, suffix=mc_uuid, exclude_user_id=user.id)
        _link_uuid_records(db, user)
    else:
        # 清除绑定：回到未验证状态；已有客户端令牌因绑定 UUID 不再匹配账号当前 UUID 自动失效
        user.minecraft_uuid = None
        user.minecraft_name = None
        user.minecraft_verified_at = None

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "dev_test_account_conflict", "message": "该 UUID 或展示名已被其他账号占用，请重试"},
        ) from None
    db.refresh(user)
    logger.info(
        "dev test account updated key=%s username=%s minecraft_uuid=%s verified=%s",
        KEY_BY_ROLE.get(spec.role, spec.role),
        user.username,
        user.minecraft_uuid,
        user.minecraft_verified,
    )
    return _account_out(spec, user)
