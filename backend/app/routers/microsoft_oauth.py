"""Microsoft OAuth 登录 / 注册（授权码 + PKCE）及一次性登录码兑换。"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time
from typing import Literal
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import AppSettings, DbSession
from ..models import Authorization, OAuthLoginCode, OAuthState, User, utcnow
from ..schemas import MicrosoftStatusOut, TokenOut, UserOut
from ..security import create_access_token
from ..services.microsoft_auth import (
    MicrosoftAuthClient,
    MinecraftIdentity,
    OAuthFlowError,
    build_authorize_url,
    create_pkce_pair,
    create_state,
)
from ..services.oauth_config import (
    MicrosoftOAuthConfig,
    get_microsoft_oauth_config,
    normalize_client_id,
    normalize_redirect_uri,
    normalize_tenant_id,
)
from ..services.secret_box import SecretBoxError, decrypt_secret
from ..services.notifications import backfill_user_notifications
from ..services.accounts import release_legacy_uuid_claims
from ..services.profiles import unique_display_name
from ..services.settings_service import (
    AUTO_APPROVE_AUTHORS,
    DEFAULT_AUTO_APPROVE_AUTHORS,
    get_bool_setting,
)
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth/microsoft", tags=["Microsoft OAuth"])

STATE_COOKIE = "yes_oauth_state"
LOGIN_COOKIE = "yes_oauth_login"
COOKIE_PATH = "/api/auth/microsoft"
STATE_TTL_SECONDS = 600
LOGIN_CODE_TTL_SECONDS = 120
UI_CALLBACK_PATH = "/admin/"


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _is_secure(redirect_uri: str) -> bool:
    try:
        return urlsplit(redirect_uri).scheme.lower() == "https"
    except ValueError:
        return False


def _cookie_options(secure: bool) -> dict:
    return {"path": COOKIE_PATH, "httponly": True, "samesite": "lax", "secure": secure}


def _safe_return_to(raw: str | None) -> str | None:
    """仅允许站内分享领取路径作为 OAuth 返回地址，防止开放重定向。"""

    value = (raw or "").strip()
    if not value or len(value) > 255:
        return None
    if any(ch in value for ch in "\r\n\\?#") or value.startswith("//"):
        return None
    match = re.fullmatch(r"/claim/([A-Za-z0-9_-]{20,128})/?", value)
    if not match:
        return None
    return f"/claim/{match.group(1)}"


def _error_redirect(code: str, *, secure: bool, return_to: str | None = None) -> RedirectResponse:
    target = _safe_return_to(return_to) or UI_CALLBACK_PATH
    response = RedirectResponse(url=f"{target}?{urlencode({'oauth_error': code})}", status_code=302)
    response.delete_cookie(STATE_COOKIE, **_cookie_options(secure))
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _validated_config(config: MicrosoftOAuthConfig) -> MicrosoftOAuthConfig:
    """运行时再次规范化数据库配置，防止直接改库写入非法租户/跳转地址。"""

    try:
        return MicrosoftOAuthConfig(
            enabled=config.enabled,
            client_id=normalize_client_id(config.client_id),
            tenant_id=normalize_tenant_id(config.tenant_id),
            redirect_uri=normalize_redirect_uri(config.redirect_uri),
            client_secret_encrypted=config.client_secret_encrypted,
        )
    except ValueError as exc:
        raise OAuthFlowError("oauth_config_error", "Microsoft OAuth 配置无效，请联系管理员检查系统设置") from exc


@router.get("/status", response_model=MicrosoftStatusOut)
def microsoft_status(db: DbSession) -> MicrosoftStatusOut:
    """前台只获取是否可用，不泄露 Client ID / Tenant ID / Redirect URI / Secret。"""

    config = get_microsoft_oauth_config(db)
    return MicrosoftStatusOut(enabled=config.ready)


@router.get("/login")
def microsoft_login(
    request: Request,
    db: DbSession,
    role: Literal["player", "author"] = "player",
    return_to: str | None = None,
) -> RedirectResponse:
    config = get_microsoft_oauth_config(db)
    if not config.ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Microsoft OAuth 未启用或尚未配置完整，请联系管理员在后台系统设置中配置",
        )
    try:
        validated = _validated_config(config)
    except OAuthFlowError as exc:
        logger.error("Microsoft OAuth login blocked: stored configuration is invalid")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.message) from exc

    now = int(time.time())
    try:
        # 顺手清理过期的一次性记录，避免表无限增长
        db.execute(delete(OAuthState).where(OAuthState.expires_at < now))
        db.execute(delete(OAuthLoginCode).where(OAuthLoginCode.expires_at < now))
        state = create_state()
        verifier, challenge = create_pkce_pair()
        db.add(
            OAuthState(
                state_hash=_hash_token(state),
                code_verifier=verifier,
                role=role,
                client_id=validated.client_id,
                tenant_id=validated.tenant_id,
                redirect_uri=validated.redirect_uri,
                return_to=_safe_return_to(return_to),
                expires_at=now + STATE_TTL_SECONDS,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to persist Microsoft OAuth state")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="无法发起 Microsoft 登录，请稍后重试") from None

    url = build_authorize_url(validated, state=state, code_challenge=challenge)
    secure = _is_secure(validated.redirect_uri)
    response = RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(STATE_COOKIE, state, max_age=STATE_TTL_SECONDS, **_cookie_options(secure))
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    logger.info("Microsoft OAuth authorization started role=%s tenant=%s", role, validated.tenant_id)
    return response


def _oauth_unusable_password() -> str:
    # 不是合法 bcrypt 哈希，密码登录校验永远失败；OAuth-only 账号只能走微软登录
    return "!oauth!" + secrets.token_urlsafe(24)


def _unique_username(db: Session, minecraft_name: str, minecraft_uuid: str) -> str:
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


def _bootstrap_admin_uuid(settings) -> str | None:
    raw = (getattr(settings, "bootstrap_admin_minecraft_uuid", "") or "").strip()
    if not raw:
        return None
    try:
        return normalize_minecraft_uuid(raw)
    except ValueError:
        logger.warning("BOOTSTRAP_ADMIN_MINECRAFT_UUID is invalid; ignored")
        return None


def _provision_oauth_user(
    db: Session, identity: MinecraftIdentity, requested_role: str, settings
) -> tuple[User, bool]:
    """按已验证的正版 UUID 查找或创建账号；返回 (user, is_new)。"""

    bootstrap_uuid = _bootstrap_admin_uuid(settings)
    is_bootstrap = bootstrap_uuid is not None and bootstrap_uuid == identity.minecraft_uuid
    existing = db.scalar(
        select(User).where(
            User.minecraft_uuid == identity.minecraft_uuid,
            User.minecraft_verified_at.is_not(None),
            User.deleted_at.is_(None),
        )
    )
    if existing is not None:
        # 新约束下 UUID 只能由一个未删除账号持有；历史上同 UUID 的未验证手填账号释放占用。
        release_legacy_uuid_claims(db, identity.minecraft_uuid)
        previous_name = existing.minecraft_name
        existing.minecraft_name = identity.minecraft_name
        # display_name 默认跟随 minecraft_name；用户自定义过的展示昵称不被 OAuth 覆盖
        if not existing.display_name or existing.display_name in (previous_name, existing.username):
            existing.display_name = unique_display_name(
                db,
                identity.minecraft_name,
                suffix=identity.minecraft_uuid,
                exclude_user_id=existing.id,
            )
        if is_bootstrap and existing.deleted_at is None and existing.status != "disabled":
            promoted_now = existing.role != "admin" or existing.status != "active"
            existing.role = "admin"
            existing.status = "active"
            if promoted_now:
                logger.info(
                    "bootstrap admin promoted existing account during OAuth login user_id=%s username=%s",
                    existing.id,
                    existing.username,
                )
        # 历史按 UUID 预授权、尚未关联账号的记录，现在绑定到已验证账号
        db.execute(
            update(Authorization)
            .where(Authorization.player_uuid == identity.minecraft_uuid, Authorization.user_id.is_(None))
            .values(user_id=existing.id)
        )
        backfill_user_notifications(db, existing)
        db.commit()
        db.refresh(existing)
        if existing.deleted_at is not None or existing.status == "deleted":
            raise OAuthFlowError("account_disabled", "该账号已被管理员删除或禁用，无法登录")
        if existing.status == "disabled":
            raise OAuthFlowError("account_disabled", "该账号已被管理员禁用，无法登录")
        if existing.status != "active":
            raise OAuthFlowError("author_pending", "作者账号正在等待管理员审批，通过后即可使用 Microsoft 账号登录")
        return existing, False

    account_status = "active"
    effective_role = requested_role
    if is_bootstrap:
        effective_role = "admin"
        account_status = "active"
    elif requested_role == "author" and not get_bool_setting(
        db, AUTO_APPROVE_AUTHORS, DEFAULT_AUTO_APPROVE_AUTHORS
    ):
        account_status = "pending"
    username = _unique_username(db, identity.minecraft_name, identity.minecraft_uuid)
    display_name = unique_display_name(db, identity.minecraft_name, suffix=identity.minecraft_uuid)
    # 旧约束只限制已验证账号；新建已验证账号前让历史未验证同 UUID 账号释放占用（不删除、不升级）。
    release_legacy_uuid_claims(db, identity.minecraft_uuid)
    user = User(
        username=username,
        password_hash=_oauth_unusable_password(),
        minecraft_uuid=identity.minecraft_uuid,
        minecraft_name=identity.minecraft_name,
        minecraft_verified_at=utcnow(),
        role=effective_role,
        status=account_status,
        display_name=display_name,
    )
    db.add(user)
    try:
        db.flush()
        db.execute(
            update(Authorization)
            .where(Authorization.player_uuid == identity.minecraft_uuid, Authorization.user_id.is_(None))
            .values(user_id=user.id)
        )
        backfill_user_notifications(db, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        # 极小概率并发回调：另一个请求已经为同一正版 UUID 建好账号
        raced = db.scalar(
            select(User).where(
                User.minecraft_uuid == identity.minecraft_uuid,
                User.minecraft_verified_at.is_not(None),
                User.deleted_at.is_(None),
            )
        )
        if raced is not None:
            if is_bootstrap and raced.deleted_at is None and raced.status != "disabled":
                promoted_now = raced.role != "admin" or raced.status != "active"
                raced.role = "admin"
                raced.status = "active"
                if promoted_now:
                    logger.info(
                        "bootstrap admin promoted existing account during OAuth race user_id=%s username=%s",
                        raced.id,
                        raced.username,
                    )
                db.commit()
            if raced.status != "active":
                raise OAuthFlowError("author_pending", "作者账号正在等待管理员审批，通过后即可使用 Microsoft 账号登录") from None
            return raced, False
        logger.exception("Failed to create OAuth user due to integrity error")
        raise OAuthFlowError("oauth_internal_error", "创建账号失败，请稍后重试") from None
    db.refresh(user)
    logger.info(
        "Microsoft OAuth account provisioned id=%s username=%s role=%s status=%s",
        user.id,
        user.username,
        user.role,
        user.status,
    )
    if user.status != "active":
        raise OAuthFlowError("author_pending", "作者账号已创建并等待管理员审批，通过后即可使用 Microsoft 账号登录")
    return user, True


@router.get("/callback")
async def microsoft_callback(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,  # noqa: ARG001 - 不记录/不回显提供方原始描述
) -> RedirectResponse:
    current = get_microsoft_oauth_config(db)
    secure = _is_secure(current.redirect_uri)
    cookie_state = request.cookies.get(STATE_COOKIE)

    if error:
        provider_error = error[:64]
        logger.info("Microsoft authorization endpoint returned error=%s", provider_error)
        code_out = "oauth_denied" if provider_error in {"access_denied", "consent_required"} else "oauth_callback_error"
        return _error_redirect(code_out, secure=secure)

    if not code or not state or not cookie_state or not hmac.compare_digest(cookie_state, state):
        logger.warning("Microsoft OAuth callback rejected: missing or mismatched state")
        return _error_redirect("oauth_state_invalid", secure=secure)

    record = db.get(OAuthState, _hash_token(state))
    now = int(time.time())
    if record is None or record.expires_at < now:
        if record is not None:
            db.delete(record)
            db.commit()
        logger.warning("Microsoft OAuth callback rejected: unknown or expired state")
        return _error_redirect("oauth_state_invalid", secure=secure)
    secure = _is_secure(record.redirect_uri)
    # 一次性使用：先消费再发起任何外部请求
    snapshot = MicrosoftOAuthConfig(
        enabled=True,
        client_id=record.client_id,
        tenant_id=record.tenant_id,
        redirect_uri=record.redirect_uri,
        client_secret_encrypted="",
    )
    code_verifier = record.code_verifier
    requested_role = record.role
    return_to = record.return_to
    db.delete(record)
    db.commit()

    try:
        if not current.ready:
            raise OAuthFlowError("oauth_not_configured", "Microsoft OAuth 已被管理员停用或配置不完整，请重新发起登录")
        client_secret: str | None = None
        if current.client_secret_encrypted:
            try:
                client_secret = decrypt_secret(settings.secret_key, current.client_secret_encrypted)
            except SecretBoxError as exc:
                logger.error("Stored Microsoft client secret could not be decrypted")
                raise OAuthFlowError("oauth_config_error", "已保存的 Client Secret 无法解密，请管理员在后台重新填写") from exc
            snapshot = MicrosoftOAuthConfig(
                enabled=True,
                client_id=snapshot.client_id,
                tenant_id=snapshot.tenant_id,
                redirect_uri=snapshot.redirect_uri,
                client_secret_encrypted=current.client_secret_encrypted,
            )

        auth_client = MicrosoftAuthClient(transport=request.app.state.microsoft_http_transport)
        identity = await auth_client.authenticate(
            snapshot,
            code=code,
            code_verifier=code_verifier,
            client_secret=client_secret,
        )
        user, _is_new = _provision_oauth_user(db, identity, requested_role, settings)
        raw_login_code = secrets.token_urlsafe(32)
        db.add(
            OAuthLoginCode(
                code_hash=_hash_token(raw_login_code),
                user_id=user.id,
                expires_at=int(time.time()) + LOGIN_CODE_TTL_SECONDS,
            )
        )
        db.commit()
    except OAuthFlowError as exc:
        logger.info("Microsoft OAuth flow failed code=%s", exc.code)
        return _error_redirect(exc.code, secure=secure, return_to=return_to)
    except Exception:
        db.rollback()
        logger.exception("Unexpected error during Microsoft OAuth callback")
        return _error_redirect("oauth_internal_error", secure=secure, return_to=return_to)

    target = f"{return_to}?oauth=success" if return_to else f"{UI_CALLBACK_PATH}?oauth=success"
    response = RedirectResponse(url=target, status_code=302)
    secure = _is_secure(current.redirect_uri)
    response.set_cookie(LOGIN_COOKIE, raw_login_code, max_age=LOGIN_CODE_TTL_SECONDS, **_cookie_options(secure))
    response.delete_cookie(STATE_COOKIE, **_cookie_options(secure))
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    logger.info("Microsoft OAuth callback succeeded user_id=%s role=%s", user.id, user.role)
    return response


@router.post("/exchange", response_model=TokenOut)
def microsoft_exchange(request: Request, response: Response, db: DbSession, settings: AppSettings) -> TokenOut:
    raw_code = request.cookies.get(LOGIN_COOKIE)
    current = get_microsoft_oauth_config(db)
    secure = _is_secure(current.redirect_uri)
    if not raw_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Microsoft 登录兑换凭证缺失或已失效，请重新登录")
    record = db.get(OAuthLoginCode, _hash_token(raw_code))
    now = int(time.time())
    if record is None or record.expires_at < now:
        if record is not None:
            db.delete(record)
            db.commit()
        response.delete_cookie(LOGIN_COOKIE, **_cookie_options(secure))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Microsoft 登录兑换凭证已过期或已被使用，请重新登录")
    user = db.get(User, record.user_id)
    # 一次性：立即删除并提交，重放同一兑换码必然失败
    db.delete(record)
    db.commit()
    response.delete_cookie(LOGIN_COOKIE, **_cookie_options(secure))
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="兑换凭证对应的账号不存在")
    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号待管理员审批，暂时无法登录")
    token, expires_in = create_access_token(user.id, user.username, user.role, settings)
    logger.info("Microsoft OAuth login ok user_id=%s role=%s", user.id, user.role)
    return TokenOut(
        access_token=token,
        token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )
