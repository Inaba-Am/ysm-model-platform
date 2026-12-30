"""客户端模组专用接口（/api/client/*）：只接受独立客户端令牌 + X-Minecraft-UUID。

与网页接口严格区分：
- 网页登录 JWT 在 /api/client/* 一律 401（不是客户端令牌）；
- 客户端令牌在网页接口（/api/auth/*、/api/models/*、/api/admin/* 等）一律 401（无法通过网页 JWT 校验）；
- 授权按令牌绑定的已验证 minecraft_uuid（== 请求头 X-Minecraft-UUID）查询，管理员 / 作者身份不绕过授权。
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import and_, or_, select

from ..deps import AppSettings, ClientCurrent, DbSession
from ..models import DEFAULT_MODEL_VERSION, Authorization, Model, utcnow
from ..schemas import ClientModelOut, ClientSessionOut, ClientTokenInfoOut, UserOut
from ..services.lifecycle import authorization_is_effective, model_is_downloadable
from ..services.object_storage import get_object_storage
from ..services.storage import StorageError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/client", tags=["客户端"])


def _client_download_url(request: Request, model_id: int) -> str:
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/client/models/{model_id}/download"


@router.get("/me", response_model=ClientSessionOut)
def client_me(response: Response, context: ClientCurrent) -> ClientSessionOut:
    """校验客户端令牌 + 当前游戏玩家 UUID，并返回账号与令牌摘要（不含令牌明文 / 哈希）。"""

    response.headers["Cache-Control"] = "no-store"
    return ClientSessionOut(
        user=UserOut.model_validate(context.user),
        token=ClientTokenInfoOut.model_validate(context.token),
    )


@router.get("/models/mine", response_model=list[ClientModelOut])
def client_models_mine(
    request: Request, response: Response, db: DbSession, context: ClientCurrent
) -> list[ClientModelOut]:
    """当前令牌绑定 UUID 的有效授权模型（仅 active / 未到期 pending_revoke 且模型可访问）。"""

    response.headers["Cache-Control"] = "no-store"
    player_uuid = context.token.minecraft_uuid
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
            .where(
                Authorization.player_uuid == player_uuid,
                auth_available,
                model_available,
            )
            .distinct()
            .order_by(Model.id.asc())
        ).all()
    )
    return [
        ClientModelOut(
            id=model.id,
            name=model.name,
            version=model.version or DEFAULT_MODEL_VERSION,
            source_type=model.source_type,
            file_size=model.file_size,
            sha256_hash=model.sha256_hash,
            # 始终返回受控下载地址：外链模型的真实 URL 由后端下载接口在鉴权通过后 307 跳转
            download_url=_client_download_url(request, model.id),
            updated_at=model.updated_at or model.created_at,
        )
        for model in models
    ]


@router.get("/models/{model_id}/download")
def client_download_model(
    model_id: int,
    db: DbSession,
    settings: AppSettings,
    context: ClientCurrent,
) -> Response:
    """受控下载：再次校验该客户端令牌 UUID 对目标模型有有效授权，不能仅凭知道模型 ID 下载。"""

    model = db.get(Model, model_id)
    if model is None or model.status in ("deleted", "purged"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型不存在")
    now = utcnow()
    rows = db.scalars(
        select(Authorization).where(
            Authorization.model_id == model_id,
            Authorization.player_uuid == context.token.minecraft_uuid,
        )
    ).all()
    if not any(authorization_is_effective(row, now) for row in rows):
        logger.warning(
            "client download denied model_id=%s token_id=%s reason=not_authorized",
            model_id,
            context.token.id,
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="未获授权下载该模型")
    if not model_is_downloadable(model, now):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="模型已删除或授权已到期")

    if model.source_type == "url":
        if not model.download_url:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型外链缺失")
        return RedirectResponse(
            url=model.download_url,
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Cache-Control": "no-store"},
        )

    stored = model.local_path or ""
    storage = get_object_storage(db, settings)
    suffix = Path(stored).suffix
    try:
        response = storage.download_response(
            stored,
            media_type="application/octet-stream",
            filename=f"{model.name}{suffix}",
            headers={"Cache-Control": "no-store"},
        )
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from None
    if response is None:
        logger.error("client download file missing model_id=%s stored=%r", model.id, stored)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型文件不存在或已被移除")
    return response
