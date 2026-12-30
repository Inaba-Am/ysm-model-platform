"""供阶段三服务端插件使用的玩家授权查询接口（只读、X-API-Key 鉴权、不泄露敏感字段）。"""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_, select

from ..deps import DbSession, require_api_key
from ..models import ApiKey, Authorization, Model, utcnow
from ..schemas import LookupDetailOut, LookupModelDetailOut, LookupModelOut, LookupOut
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/users", tags=["玩家查询"])


@router.get("/lookup/{minecraft_uuid}", response_model=None)
def lookup_user_models(
    minecraft_uuid: str,
    db: DbSession,
    _api_key: Annotated[ApiKey, Depends(require_api_key)],
    include: Annotated[
        Literal["version"] | None,
        Query(description="阶段三插件可选增量：include=version 时每个模型额外返回 version；不传时保持原 {id,name} 契约"),
    ] = None,
) -> LookupOut | LookupDetailOut:
    try:
        canonical = normalize_minecraft_uuid(minecraft_uuid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    now = utcnow()
    auth_available = or_(
        Authorization.status == "active",
        and_(
            Authorization.status == "pending_revoke",
            or_(Authorization.revoke_after.is_(None), Authorization.revoke_after > now),
        ),
    )
    model_available = or_(
        Model.status.in_(("active", "taken_down")),
        and_(
            Model.status == "pending_delete",
            or_(Model.delete_after.is_(None), Model.delete_after > now),
        ),
    )
    if include == "version":
        detail_rows = db.execute(
            select(Model.id, Model.name, Model.version)
            .join(Authorization, Authorization.model_id == Model.id)
            .where(Authorization.player_uuid == canonical, auth_available, model_available)
            .distinct()
            .order_by(Model.id.asc())
        ).all()
        logger.debug("lookup uuid=%s models=%s include=version", canonical, len(detail_rows))
        return LookupDetailOut(
            uuid=canonical,
            models=[
                LookupModelDetailOut(id=row.id, name=row.name, version=row.version or "")
                for row in detail_rows
            ],
        )

    rows = db.execute(
        select(Model.id, Model.name)
        .join(Authorization, Authorization.model_id == Model.id)
        .where(Authorization.player_uuid == canonical, auth_available, model_available)
        .distinct()
        .order_by(Model.id.asc())
    ).all()
    logger.debug("lookup uuid=%s models=%s", canonical, len(rows))
    return LookupOut(
        uuid=canonical,
        models=[LookupModelOut(id=row.id, name=row.name) for row in rows],
    )
