"""供服务端插件（后续阶段）使用的玩家授权查询接口。"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from ..deps import DbSession, require_api_key
from ..models import ApiKey, Authorization, Model
from ..schemas import LookupModelOut, LookupOut
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/users", tags=["玩家查询"])


@router.get("/lookup/{minecraft_uuid}", response_model=LookupOut)
def lookup_user_models(
    minecraft_uuid: str,
    db: DbSession,
    _api_key: Annotated[ApiKey, Depends(require_api_key)],
) -> LookupOut:
    try:
        canonical = normalize_minecraft_uuid(minecraft_uuid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    rows = db.execute(
        select(Model.id, Model.name)
        .join(Authorization, Authorization.model_id == Model.id)
        .where(Authorization.player_uuid == canonical)
        .distinct()
        .order_by(Model.id.asc())
    ).all()
    logger.debug("lookup uuid=%s models=%s", canonical, len(rows))
    return LookupOut(
        uuid=canonical,
        models=[LookupModelOut(id=row.id, name=row.name) for row in rows],
    )
