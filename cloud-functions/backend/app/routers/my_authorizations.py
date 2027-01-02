"""账号管理「我的授权」：当前登录用户查看并自行取消自己的有效授权。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from ..deps import AppSettings, CurrentUser, DbSession
from ..models import Authorization, Model, User, utcnow
from ..schemas import (
    MyAuthorizationCancelOut,
    MyAuthorizationItemOut,
    MyAuthorizationsOut,
)
from ..services.authorization_limits import (
    authorization_limit_guard,
    count_active_authorizations,
    get_max_authorizations_per_player,
)
from ..services.lifecycle import (
    LifecycleError,
    authorization_is_effective,
    request_authorization_revoke,
)
from ..services.profiles import user_display_name
from ..utils import normalize_minecraft_uuid

router = APIRouter(prefix="/api/auth/my-authorizations", tags=["我的授权"])


def _verified_uuid(user: User) -> str | None:
    if not user.minecraft_verified or not user.minecraft_uuid:
        return None
    try:
        return normalize_minecraft_uuid(user.minecraft_uuid)
    except ValueError:
        return None


@router.get("", response_model=MyAuthorizationsOut)
def list_my_authorizations(
    db: DbSession, settings: AppSettings, user: CurrentUser
) -> MyAuthorizationsOut:
    """只按当前账号已验证的正版 UUID 返回 status=active 的授权；不返回下载地址 / 路径 / SHA。"""

    limit = get_max_authorizations_per_player(db, settings)
    uuid = _verified_uuid(user)
    if uuid is None:
        return MyAuthorizationsOut(
            items=[],
            active_count=0,
            limit=limit,
            verified=False,
            message="请先完成正版 Minecraft UUID 验证后查看有效授权",
        )
    rows = db.execute(
        select(Authorization, Model, User)
        .join(Model, Model.id == Authorization.model_id)
        .join(User, User.id == Model.author_id)
        .where(
            Authorization.player_uuid == uuid,
            Authorization.status == "active",
        )
        .order_by(Authorization.created_at.desc(), Authorization.id.desc())
    ).all()
    items = [
        MyAuthorizationItemOut(
            model_id=model.id,
            model_name=model.name,
            author_display_name=user_display_name(author),
            source=auth.source or "manual_uuid",
            created_at=auth.created_at,
            is_public=bool(model.is_public),
            model_status=model.status,
        )
        for auth, model, author in rows
    ]
    return MyAuthorizationsOut(
        items=items,
        active_count=count_active_authorizations(db, uuid),
        limit=limit,
        verified=True,
    )


@router.delete("/{model_id}", response_model=MyAuthorizationCancelOut)
def cancel_my_authorization(
    model_id: int, db: DbSession, settings: AppSettings, user: CurrentUser
) -> MyAuthorizationCancelOut:
    """取消当前登录用户自己的有效授权（立即撤销并释放名额）；重复取消幂等成功。"""

    uuid = _verified_uuid(user)
    if uuid is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "minecraft_not_verified",
                "message": "请先完成正版 Minecraft UUID 验证后再取消授权",
            },
        )
    limit = get_max_authorizations_per_player(db, settings)
    with authorization_limit_guard(db, uuid):
        model = db.get(Model, model_id)
        auth = db.scalar(
            select(Authorization).where(
                Authorization.model_id == model_id,
                Authorization.player_uuid == uuid,
            )
        )
        if model is None or auth is None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "my_authorization_not_found", "message": "未找到该模型的有效授权"},
            )
        if not authorization_is_effective(auth, utcnow()):
            active_count = count_active_authorizations(db, uuid)
            db.rollback()
            return MyAuthorizationCancelOut(
                model_id=model_id,
                cancelled=False,
                already_cancelled=True,
                active_count=active_count,
                limit=limit,
                message="该授权已取消，无需重复操作",
            )
        try:
            request_authorization_revoke(
                db,
                auth,
                model,
                actor_id=user.id,
                mode="immediate",
                reason="self_cancel",
            )
            db.commit()
        except LifecycleError as exc:
            db.rollback()
            raise HTTPException(
                status_code=exc.status_code or status.HTTP_400_BAD_REQUEST,
                detail={"code": exc.code, "message": exc.message},
            ) from exc
        active_count = count_active_authorizations(db, uuid)
        model_name = model.name
    return MyAuthorizationCancelOut(
        model_id=model_id,
        cancelled=True,
        active_count=active_count,
        limit=limit,
        message=f"已取消模型「{model_name}」的授权",
    )
