"""公开模型市场 API：公开列表 / 搜索分页 / 详情 / 已验证用户自助领取。"""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..deps import AppSettings, CurrentUser, DbSession, OptionalUser
from ..models import Authorization, Model, User, utcnow
from ..schemas import (
    AuthorizationOut,
    ClaimResultOut,
    MarketFiltersOut,
    MarketModelOut,
    MarketPageOut,
)
from ..services.lifecycle import authorization_is_effective, model_is_market_visible
from ..services.authorization_limits import (
    authorization_limit_detail,
    authorization_limit_guard,
    count_active_authorizations,
    get_max_authorizations_per_player,
)
from ..services.notifications import notify_authorization
from ..services.profiles import user_display_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/market", tags=["公开市场"])


def _display_name(user: User) -> str:
    return user_display_name(user)


def _cover_url(request: Request, model: Model) -> str:
    # 统一返回同源相对地址：云函数/反向代理环境下 request.base_url 可能不可靠，
    # 浏览器 img 会跟随 /api/models/{id}/cover 的 200 文件或 R2 307 预签名跳转。
    if model.cover_image_path:
        return f"/api/models/{model.id}/cover"
    return "/admin/cover-placeholder.svg"


def _to_market_out(
    request: Request, model: Model, author: User, *, is_authorized: bool = False
) -> MarketModelOut:
    return MarketModelOut(
        id=model.id,
        author_id=author.id,
        name=model.name,
        description=model.description or "",
        version=model.version or "未标注",
        model_creator=model.model_creator,
        model_source=model.model_source,
        author_name=_display_name(author),
        author_display_name=_display_name(author),
        author_verified_badge=author.verified_badge,
        author_bio=author.bio,
        author_avatar_url=author.avatar_url,
        cover_url=_cover_url(request, model),
        file_size=model.file_size,
        source_type=model.source_type,
        is_public=bool(model.is_public),
        is_authorized=is_authorized,
        created_at=model.created_at,
        updated_at=model.updated_at or model.created_at,
    )


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _authorized_model_ids(db: DbSession, user: User | None, model_ids: list[int]) -> set[int]:
    """当前登录用户按已验证 Minecraft UUID 是否已对这些模型有有效授权。"""

    if user is None or not user.minecraft_verified or not user.minecraft_uuid or not model_ids:
        return set()
    now = utcnow()
    rows = db.scalars(
        select(Authorization).where(
            Authorization.model_id.in_(model_ids),
            Authorization.player_uuid == user.minecraft_uuid,
        )
    ).all()
    return {row.model_id for row in rows if authorization_is_effective(row, now)}


@router.get("/models", response_model=MarketPageOut)
def list_market_models(
    request: Request,
    db: DbSession,
    user: OptionalUser,
    response: Response,
    q: Annotated[str | None, Query(max_length=100)] = None,
    creator: Annotated[str | None, Query(max_length=100)] = None,
    source: Annotated[str | None, Query(max_length=100)] = None,
    model_creator: Annotated[str | None, Query(max_length=100)] = None,
    model_source: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 16,
    sort: Annotated[Literal["updated", "newest", "name"], Query()] = "updated",
) -> MarketPageOut:
    # is_authorized 依赖可选 Bearer JWT，不能让浏览器 / 代理把不同用户的响应缓存复用
    response.headers["Cache-Control"] = "no-store"
    base = select(Model, User).join(User, User.id == Model.author_id).where(
        Model.is_public.is_(True), Model.status == "active"
    )
    creator_filter = (creator or "").strip() or (model_creator or "").strip()
    source_filter = (source or "").strip() or (model_source or "").strip()
    if creator_filter:
        base = base.where(
            func.lower(func.trim(Model.model_creator)) == creator_filter.lower()
        )
    if source_filter:
        base = base.where(
            func.lower(func.trim(Model.model_source)) == source_filter.lower()
        )
    if q is not None and q.strip():
        pattern = f"%{_like_escape(q.strip().lower())}%"
        base = base.where(
            or_(
                func.lower(Model.name).like(pattern, escape="\\"),
                func.lower(Model.description).like(pattern, escape="\\"),
                func.lower(Model.version).like(pattern, escape="\\"),
                func.lower(func.coalesce(Model.model_creator, "")).like(pattern, escape="\\"),
                func.lower(func.coalesce(Model.model_source, "")).like(pattern, escape="\\"),
                func.lower(func.coalesce(User.minecraft_name, User.username)).like(pattern, escape="\\"),
                func.lower(User.display_name).like(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    order = {
        "updated": (Model.updated_at.desc(), Model.id.desc()),
        "newest": (Model.created_at.desc(), Model.id.desc()),
        "name": (Model.name.asc(), Model.id.asc()),
    }[sort]
    rows = db.execute(base.order_by(*order).limit(page_size).offset((page - 1) * page_size)).all()
    pages = (total + page_size - 1) // page_size if total else 0
    authorized_ids = _authorized_model_ids(db, user, [model.id for model, _ in rows])
    return MarketPageOut(
        items=[
            _to_market_out(request, model, author, is_authorized=model.id in authorized_ids)
            for model, author in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/filters", response_model=MarketFiltersOut)
def list_market_filters(db: DbSession) -> MarketFiltersOut:
    """当前公开且 active 模型中实际存在的模型作者 / 模型出处去重列表（按名称排序）。"""

    public_active = (Model.is_public.is_(True), Model.status == "active")
    creators_raw = db.scalars(
        select(Model.model_creator)
        .where(*public_active, Model.model_creator.is_not(None), func.trim(Model.model_creator) != "")
        .distinct()
    ).all()
    sources_raw = db.scalars(
        select(Model.model_source)
        .where(*public_active, Model.model_source.is_not(None), func.trim(Model.model_source) != "")
        .distinct()
    ).all()
    creators = sorted({value.strip() for value in creators_raw if value and value.strip()})
    sources = sorted({value.strip() for value in sources_raw if value and value.strip()})
    return MarketFiltersOut(creators=creators, sources=sources)


@router.get("/models/{model_id}", response_model=MarketModelOut)
def market_model_detail(
    model_id: int, request: Request, db: DbSession, user: OptionalUser, response: Response
) -> MarketModelOut:
    response.headers["Cache-Control"] = "no-store"
    row = db.execute(
        select(Model, User)
        .join(User, User.id == Model.author_id)
        .where(
            Model.id == model_id,
            Model.is_public.is_(True),
            Model.status == "active",
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="公开模型不存在或已下架")
    model, author = row
    is_authorized = model.id in _authorized_model_ids(db, user, [model.id])
    return _to_market_out(request, model, author, is_authorized=is_authorized)


@router.post("/models/{model_id}/claim", response_model=ClaimResultOut)
def claim_public_model(
    model_id: int, db: DbSession, settings: AppSettings, user: CurrentUser
) -> ClaimResultOut:
    if not user.minecraft_verified or not user.minecraft_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="只有已通过 Microsoft OAuth 验证正版 Minecraft UUID 的登录用户才能自助领取",
        )
    model = db.get(Model, model_id)
    if model is None or not model_is_market_visible(model):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="公开模型不存在或已下架")
    now = utcnow()
    with authorization_limit_guard(db, user.minecraft_uuid):
        existing = db.scalar(
            select(Authorization).where(
                Authorization.model_id == model.id,
                Authorization.player_uuid == user.minecraft_uuid,
            )
        )
        if existing is not None and authorization_is_effective(existing, now):
            return ClaimResultOut(authorization=AuthorizationOut.model_validate(existing), already_authorized=True)
        max_allowed = get_max_authorizations_per_player(db, settings)
        if max_allowed > 0 and count_active_authorizations(db, user.minecraft_uuid) >= max_allowed:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=authorization_limit_detail(max_allowed),
            )
        if existing is not None:
            existing.status = "active"
            existing.revoke_after = None
            existing.revoked_at = None
            existing.purge_after = None
            existing.purged_at = None
            existing.revoked_by_id = None
            existing.user_id = user.id
            existing.source = "self_claim"
            existing.created_at = now
            authorization = existing
            already_authorized = False
        else:
            authorization = Authorization(
                model_id=model.id,
                player_uuid=user.minecraft_uuid,
                user_id=user.id,
                source="self_claim",
                status="active",
                created_at=now,
            )
            db.add(authorization)
            already_authorized = False
        try:
            db.flush()
            notify_authorization(
                db,
                authorization_id=authorization.id,
                user_id=user.id,
                player_uuid=user.minecraft_uuid,
                type="authorization_granted",
                title=f"你已领取模型「{model.name}」的授权",
                message=f"模型「{model.name}」已自助授权给你的已验证 Minecraft UUID，可在「我的授权」中查看。",
                model_id=model.id,
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            raced = db.scalar(
                select(Authorization).where(
                    Authorization.model_id == model.id,
                    Authorization.player_uuid == user.minecraft_uuid,
                )
            )
            if raced is None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="领取授权冲突，请重试") from None
            return ClaimResultOut(authorization=AuthorizationOut.model_validate(raced), already_authorized=True)
    db.refresh(authorization)
    logger.info(
        "public model claimed model_id=%s user_id=%s uuid=%s already=%s",
        model.id,
        user.id,
        user.minecraft_uuid,
        already_authorized,
    )
    return ClaimResultOut(
        authorization=AuthorizationOut.model_validate(authorization),
        already_authorized=already_authorized,
    )
