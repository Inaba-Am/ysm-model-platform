"""Forge 服务端模组专用接口（/api/server/*）：仅 X-API-Key，按目标正版 UUID 返回有效授权模型与受控下载。

与公开接口 / 客户端令牌接口严格分离：
- 全部路由依赖 require_api_key，缺少 / 错误 / 禁用 Key 一律 401；
- 只返回该 UUID 有效授权且可访问（active / taken_down / 未到期 pending_delete）的模型；
- 不返回 local_path / 作者信息 / 其他玩家授权；未授权、已撤销、已删除统一 404，不确认模型是否存在；
- 上传模型返回站内相对受控下载地址（需 API Key + 同一 player_uuid 再次校验）；
- 外链模型仅在这里（API Key 鉴权通过后）返回原始 download_url，requires_api_key=false，服务端下载它时不得携带平台 Key；
- 不修改客户端令牌 / 网页 JWT 逻辑。
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import and_, or_, select

from ..deps import AppSettings, DbSession, require_api_key
from ..models import DEFAULT_MODEL_VERSION, ApiKey, Authorization, Model, utcnow
from ..schemas import ServerLookupModelOut, ServerLookupOut
from ..services.lifecycle import authorization_is_effective, model_is_downloadable
from ..services.object_storage import get_object_storage
from ..services.storage import StorageError
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/server", tags=["服务端模组"])


def _canonical_uuid(value: str) -> str:
    try:
        return normalize_minecraft_uuid(value)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


def _server_download_url(model_id: int, canonical_uuid: str) -> str:
    # 相对地址由服务端模组与其配置的 api_base_url 拼接；不依赖反向代理的 Host / X-Forwarded-*。
    return f"/api/server/models/{model_id}/download?player_uuid={canonical_uuid}"


@router.get("/lookup/{minecraft_uuid}", response_model=ServerLookupOut)
def server_lookup_models(
    minecraft_uuid: str,
    response: Response,
    db: DbSession,
    _api_key: Annotated[ApiKey, Depends(require_api_key)],
) -> ServerLookupOut:
    """服务端模组按玩家正版 UUID 拉取完整授权模型描述（仅元数据，不直接返回文件字节）。"""

    response.headers["Cache-Control"] = "no-store"
    canonical = _canonical_uuid(minecraft_uuid)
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
    models = list(
        db.scalars(
            select(Model)
            .join(Authorization, Authorization.model_id == Model.id)
            .where(Authorization.player_uuid == canonical, auth_available, model_available)
            .distinct()
            .order_by(Model.id.asc())
        ).all()
    )
    items: list[ServerLookupModelOut] = []
    for model in models:
        if model.source_type == "upload":
            download_url = _server_download_url(model.id, canonical)
            requires_api_key = True
        elif model.source_type == "url":
            # 仅 API Key 鉴权通过并确认该 UUID 有效授权后才给出外链；服务端模组对外链不得发送 X-API-Key。
            download_url = model.download_url or ""
            requires_api_key = False
        else:
            download_url = ""
            requires_api_key = False
        items.append(
            ServerLookupModelOut(
                id=model.id,
                name=model.name,
                version=model.version or DEFAULT_MODEL_VERSION,
                source_type=model.source_type,
                file_size=int(model.file_size),
                sha256_hash=model.sha256_hash,
                download_url=download_url,
                requires_api_key=requires_api_key,
            )
        )
    logger.debug("server lookup uuid=%s models=%s", canonical, len(items))
    return ServerLookupOut(uuid=canonical, models=items)


@router.get("/models/{model_id}/download")
def server_download_model(
    model_id: int,
    player_uuid: str,
    db: DbSession,
    settings: AppSettings,
    _api_key: Annotated[ApiKey, Depends(require_api_key)],
) -> Response:
    """服务端模组受控下载（仅上传模型）。再次校验 API Key + 目标 UUID 对模型的当前有效授权。"""

    canonical = _canonical_uuid(player_uuid)
    now = utcnow()
    model = db.get(Model, model_id)
    if model is None or not model_is_downloadable(model, now):
        logger.warning("server download denied model_id=%s reason=unavailable", model_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在或未授权")
    rows = db.scalars(
        select(Authorization).where(
            Authorization.model_id == model_id,
            Authorization.player_uuid == canonical,
        )
    ).all()
    if not any(authorization_is_effective(row, now) for row in rows):
        logger.warning("server download denied model_id=%s reason=not_authorized", model_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在或未授权")
    if model.source_type != "upload":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该模型为外链模型，请使用 lookup 返回的 download_url（不需要平台 API Key）",
        )
    stored = model.local_path or ""
    storage = get_object_storage(db, settings)
    try:
        response = storage.stream_response(
            stored,
            media_type="application/octet-stream",
            filename=f"platform-{model.id}.ysm",
            headers={
                "Cache-Control": "no-store",
                "X-Content-SHA256": model.sha256_hash,
            },
        )
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from None
    if response is None:
        logger.error("server download file missing model_id=%s stored=%r", model.id, stored)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型文件不存在或已被移除")
    return response
