"""公开的模组下载信息接口：读取最新 GitHub Release 中的客户端 / 服务端 JAR 下载地址。"""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..deps import AppSettings
from ..schemas import ModDownloadsOut
from ..services.mod_releases import get_latest_mod_downloads

router = APIRouter(prefix="/api/mods", tags=["模组下载"])


@router.get("/latest", response_model=ModDownloadsOut)
async def latest_mod_downloads(request: Request, settings: AppSettings) -> ModDownloadsOut:
    transport = getattr(request.app.state, "github_http_transport", None)
    return await get_latest_mod_downloads(settings, transport=transport)
