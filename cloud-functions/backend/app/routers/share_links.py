"""模型分享 / 自动授权领取链接：作者管理 + 登录后 POST 领取 + 公开安全预览。"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import AppSettings, CurrentUser, DbSession, require_author_or_admin
from ..models import Authorization, Model, ModelShareLink, User, utcnow
from ..schemas import (
    ConfirmationRequest,
    ShareClaimOut,
    ShareLinkCreateIn,
    ShareLinkOut,
    ShareLinkToggleIn,
    SharePreviewOut,
)
from ..services.confirmation import ensure_confirmation
from ..services.authorization_limits import (
    authorization_limit_detail,
    authorization_limit_guard,
    count_active_authorizations,
    get_max_authorizations_per_player,
    share_link_claim_guard,
)
from ..services.lifecycle import authorization_is_effective, model_is_downloadable
from ..services.notifications import notify_authorization
from ..services.profiles import user_display_name
from ..services.share_links import (
    check_claim_rate_limit,
    current_link,
    decrypt_link_token,
    expiry_from_days,
    find_active_link_by_token,
    get_public_base_url,
    is_share_link_expired,
    new_link_record,
    normalize_link_expiry,
    share_link_claim_limit_reached,
    share_link_claim_error,
    share_link_remaining_claims,
    share_url,
)
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

router = APIRouter(tags=["模型分享链接"])
ManagerUser = Annotated[User, Depends(require_author_or_admin)]

PUBLIC_BASE_MISSING_MESSAGE = "管理员尚未配置公网基础地址，请联系管理员处理"


def _owned_model(db: DbSession, model_id: int, user: User) -> Model:
    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    if user.role != "admin" and model.author_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能管理自己模型的分享链接")
    return model


def _require_public_base(db: DbSession, settings: AppSettings) -> str:
    base = get_public_base_url(db, settings)
    if not base:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "public_base_url_not_configured", "message": PUBLIC_BASE_MISSING_MESSAGE},
        )
    return base


def _link_out(db: DbSession, settings: AppSettings, model: Model, link: ModelShareLink | None) -> ShareLinkOut:
    base = get_public_base_url(db, settings)
    now = utcnow()
    message: str | None = None
    url: str | None = None
    if link is not None:
        if base:
            token = decrypt_link_token(link, settings)
            if token:
                url = share_url(base, token)
            else:
                message = "分享链接令牌无法解密，请重新生成"
        else:
            message = PUBLIC_BASE_MISSING_MESSAGE
    elif not base:
        message = PUBLIC_BASE_MISSING_MESSAGE
    return ShareLinkOut(
        model_id=model.id,
        exists=link is not None,
        public_base_url_configured=bool(base),
        public_base_url=base,
        share_url=url,
        token_prefix=link.token_prefix if link is not None else None,
        enabled=bool(link.enabled) if link is not None else False,
        claim_count=int(link.claim_count or 0) if link is not None else 0,
        expires_at=normalize_link_expiry(link.expires_at) if link is not None else None,
        max_claims=link.max_claims if link is not None else None,
        remaining_claims=share_link_remaining_claims(link) if link is not None else None,
        expired=is_share_link_expired(link, now) if link is not None else False,
        created_at=link.created_at if link is not None else None,
        revoked_at=link.revoked_at if link is not None else None,
        message=message,
    )


def _safe_preview(model: Model, author: User) -> SharePreviewOut:
    cover_url = f"/api/models/{model.id}/cover" if model.cover_image_path else "/admin/cover-placeholder.svg"
    return SharePreviewOut(
        id=model.id,
        name=model.name,
        description=model.description or "",
        version=model.version or "未标注",
        cover_url=cover_url,
        author_display_name=user_display_name(author),
        author_verified_badge=author.verified_badge,
    )


def _invalid_link() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "share_link_invalid", "message": "链接已失效"},
    )


def _raise_link_claim_error(link: ModelShareLink, now=None) -> None:
    error = share_link_claim_error(link, now)
    if error is None:
        return
    code, message = error
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": code, "message": message},
    )


def _ensure_link_not_expired(link: ModelShareLink, now=None) -> None:
    if is_share_link_expired(link, now):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "share_link_expired", "message": "链接已过期"},
        )


def _ensure_link_claim_limit(link: ModelShareLink) -> None:
    if share_link_claim_limit_reached(link):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "share_link_claim_limit_reached", "message": "领取人数已达上限"},
        )


def _resolve_claim_target(
    db: DbSession, token: str, *, enforce_availability: bool = False
) -> tuple[ModelShareLink, Model, User]:
    link = find_active_link_by_token(db, token)
    if link is None:
        raise _invalid_link()
    model = db.get(Model, link.model_id)
    if model is None or not model_is_downloadable(model):
        raise _invalid_link()
    author = db.get(User, model.author_id)
    if author is None or author.deleted_at is not None or author.status != "active" or author.role not in ("author", "admin"):
        raise _invalid_link()
    if enforce_availability:
        _raise_link_claim_error(link)
    return link, model, author


@router.get("/api/models/{model_id}/share-link", response_model=ShareLinkOut)
def get_share_link(model_id: int, db: DbSession, settings: AppSettings, user: ManagerUser) -> ShareLinkOut:
    model = _owned_model(db, model_id, user)
    return _link_out(db, settings, model, current_link(db, model.id))


@router.post("/api/models/{model_id}/share-link", response_model=ShareLinkOut, status_code=status.HTTP_201_CREATED)
def create_share_link(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    payload: Annotated[ShareLinkCreateIn | None, Body()] = None,
) -> ShareLinkOut:
    model = _owned_model(db, model_id, user)
    _require_public_base(db, settings)
    if current_link(db, model.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "share_link_exists", "message": "该模型已有分享链接，请使用重新生成"},
        )
    expires_at = None
    max_claims = None
    if payload is not None:
        if payload.expires_in_days is not None and payload.expires_at is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="expires_in_days 与 expires_at 只能二选一",
            )
        expires_at = (
            expiry_from_days(payload.expires_in_days)
            if payload.expires_in_days is not None
            else normalize_link_expiry(payload.expires_at)
        )
        max_claims = payload.max_claims
    _token, record = new_link_record(
        model.id, settings, expires_at=expires_at, max_claims=max_claims
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    logger.info("share link created model_id=%s operator_id=%s link_id=%s", model.id, user.id, record.id)
    return _link_out(db, settings, model, record)


@router.post("/api/models/{model_id}/share-link/regenerate", response_model=ShareLinkOut)
def regenerate_share_link(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    user: ManagerUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> ShareLinkOut:
    model = _owned_model(db, model_id, user)
    _require_public_base(db, settings)
    ensure_confirmation(
        confirmation,
        action="重新生成模型分享链接（旧链接立即失效）",
        object_names=(model.name, model.id),
        require_name=True,
        require_immediate=True,
        name_hint=f"模型名称「{model.name}」或模型 ID「{model.id}」",
    )
    previous = current_link(db, model.id)
    if previous is not None:
        previous.enabled = False
        previous.revoked_at = utcnow()
        db.add(previous)
    _token, record = new_link_record(
        model.id,
        settings,
        expires_at=previous.expires_at if previous is not None else None,
        max_claims=previous.max_claims if previous is not None else None,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    logger.info("share link regenerated model_id=%s operator_id=%s old_id=%s new_id=%s", model.id, user.id, previous.id if previous else None, record.id)
    return _link_out(db, settings, model, record)


@router.patch("/api/models/{model_id}/share-link", response_model=ShareLinkOut)
def toggle_share_link(
    model_id: int, payload: ShareLinkToggleIn, db: DbSession, settings: AppSettings, user: ManagerUser
) -> ShareLinkOut:
    model = _owned_model(db, model_id, user)
    link = current_link(db, model.id)
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "share_link_not_found", "message": "该模型尚未生成分享链接"},
        )
    fields = payload.model_fields_set
    if "enabled" in fields and payload.enabled is not None:
        link.enabled = bool(payload.enabled)
    if "expires_in_days" in fields and "expires_at" in fields:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="expires_in_days 与 expires_at 只能二选一",
        )
    if "expires_in_days" in fields:
        link.expires_at = expiry_from_days(payload.expires_in_days)
    elif "expires_at" in fields:
        link.expires_at = normalize_link_expiry(payload.expires_at)
    if "max_claims" in fields:
        link.max_claims = payload.max_claims
    db.commit()
    db.refresh(link)
    logger.info(
        "share link updated model_id=%s operator_id=%s enabled=%s expires_at=%s max_claims=%s",
        model.id,
        user.id,
        link.enabled,
        link.expires_at,
        link.max_claims,
    )
    return _link_out(db, settings, model, link)


@router.get("/api/share/{token}", response_model=SharePreviewOut)
@router.get("/api/claim/{token}/info", response_model=SharePreviewOut)
def preview_share_link(token: str, db: DbSession) -> SharePreviewOut:
    _link, model, author = _resolve_claim_target(db, token, enforce_availability=True)
    return _safe_preview(model, author)


@router.post("/api/claim/{token}", response_model=ShareClaimOut)
def claim_share_link(
    token: str, request: Request, db: DbSession, settings: AppSettings, user: CurrentUser
) -> ShareClaimOut:
    client_key = request.client.host if request.client is not None else "unknown"
    if not check_claim_rate_limit(client_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited", "message": "请求过于频繁，请稍后重试"},
        )
    link, model, author = _resolve_claim_target(db, token)
    if not user.minecraft_verified or not user.minecraft_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "minecraft_not_verified", "message": "请先使用 Microsoft 账号完成正版 Minecraft UUID 验证后领取"},
        )
    try:
        uuid = normalize_minecraft_uuid(user.minecraft_uuid)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "minecraft_not_verified", "message": "账号绑定的 Minecraft UUID 无效，无法领取"},
        ) from None

    with authorization_limit_guard(db, uuid):
        with share_link_claim_guard(db, link.id):
            db.refresh(link)
            now = utcnow()
            # 过期链接一律拒绝；满员时已拥有有效授权的玩家仍可幂等返回
            _ensure_link_not_expired(link, now)
            existing = db.scalar(
                select(Authorization).where(
                    Authorization.model_id == model.id,
                    Authorization.player_uuid == uuid,
                )
            )
            already_authorized = existing is not None and authorization_is_effective(existing, now)
            if already_authorized:
                authorization = existing
                assert authorization is not None
            else:
                try:
                    _ensure_link_claim_limit(link)
                except HTTPException:
                    db.rollback()
                    raise
                max_allowed = get_max_authorizations_per_player(db, settings)
                if max_allowed > 0 and count_active_authorizations(db, uuid) >= max_allowed:
                    db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=authorization_limit_detail(max_allowed),
                    )
                if existing is not None:
                    existing.status = "active"
                    existing.revoke_after = None
                    existing.revoked_at = None
                    existing.revoked_by_id = None
                    existing.purge_after = None
                    existing.purged_at = None
                    existing.user_id = user.id
                    existing.source = "share_link"
                    existing.created_at = now
                    authorization = existing
                else:
                    authorization = Authorization(
                        model_id=model.id,
                        player_uuid=uuid,
                        user_id=user.id,
                        source="share_link",
                        status="active",
                        created_at=now,
                    )
                    db.add(authorization)
                try:
                    db.flush()
                    link.claim_count = int(link.claim_count or 0) + 1
                    notify_authorization(
                        db,
                        authorization_id=authorization.id,
                        user_id=user.id,
                        player_uuid=uuid,
                        type="authorization_granted",
                        title=f"你已通过分享链接获得模型「{model.name}」授权",
                        message=f"模型「{model.name}」已通过分享链接授权给你的已验证 Minecraft UUID，可在「我的授权」中查看。",
                        model_id=model.id,
                    )
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    raced = db.scalar(
                        select(Authorization).where(
                            Authorization.model_id == model.id,
                            Authorization.player_uuid == uuid,
                        )
                    )
                    if raced is not None and authorization_is_effective(raced, utcnow()):
                        return ShareClaimOut(
                            **_safe_preview(model, author).model_dump(),
                            already_authorized=True,
                            authorization_id=raced.id,
                            message=f"已拥有模型「{model.name}」授权",
                        )
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="领取授权冲突，请重试") from None
                db.refresh(authorization)
                logger.info(
                    "share link claimed model_id=%s link_id=%s user_id=%s already=%s",
                    model.id,
                    link.id,
                    user.id,
                    already_authorized,
                )

    preview = _safe_preview(model, author)
    message = f"已拥有模型「{model.name}」授权" if already_authorized else f"已获得模型「{model.name}」授权"
    return ShareClaimOut(
        **preview.model_dump(),
        already_authorized=already_authorized,
        authorization_id=authorization.id,
        message=message,
    )
