"""公开的正版头像代理：按已验证 Minecraft UUID 向配置的头像服务拉取并短时缓存。

前端只拿到 `/api/avatars/{user_id}`，不会在公开 JSON 中暴露完整 minecraft_uuid。
主服务失败时切回退服务；两者都失败返回 404，由前端回退字母占位头像。
"""

from __future__ import annotations

import logging
import time
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, status

from ..deps import AppSettings, DbSession
from ..models import User
from ..services.avatars import avatar_provider_urls

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/avatars", tags=["正版头像"])


def _image_response(body: bytes, media_type: str, ttl: int) -> Response:
    return Response(
        content=body,
        media_type=media_type,
        headers={"Cache-Control": f"public, max-age={max(30, min(ttl, 600))}"},
    )


@router.get("/{user_id}")
def get_minecraft_avatar(
    user_id: int,
    request: Request,
    db: DbSession,
    settings: AppSettings,
) -> Response:
    user = db.get(User, user_id)
    if (
        user is None
        or user.deleted_at is not None
        or not user.minecraft_verified
        or not user.minecraft_uuid
    ):
        # 未验证 / 已删除 / 不存在的账号没有正版头像，前端会展示字母占位
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="正版头像不可用")

    cache = getattr(request.app.state, "avatar_cache", None)
    if cache is None:
        cache = {}
        request.app.state.avatar_cache = cache
    now = time.monotonic()
    entry = cache.get(user.id)
    if entry is not None and entry.get("expires_at", 0) > now:
        if entry.get("body") is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="正版头像暂不可用")
        return _image_response(entry["body"], entry["media_type"], settings.avatar_cache_ttl_seconds)

    primary, fallback = avatar_provider_urls(settings, user.minecraft_uuid)
    transport = getattr(request.app.state, "avatar_http_transport", None)
    for index, url in enumerate((primary, fallback)):
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                logger.warning("avatar provider URL invalid user_id=%s provider=%s", user.id, index)
                continue
            with httpx.Client(
                timeout=max(0.1, float(settings.avatar_timeout_seconds)),
                follow_redirects=True,
                transport=transport,
            ) as client:
                upstream = client.get(
                    url,
                    headers={"User-Agent": "YES-Model-Platform/0.1 Minecraft avatar proxy"},
                )
            media_type = (upstream.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if upstream.status_code == 200 and upstream.content and media_type.startswith("image/"):
                cache[user.id] = {
                    "expires_at": now + max(1, int(settings.avatar_cache_ttl_seconds)),
                    "body": upstream.content,
                    "media_type": media_type,
                }
                return _image_response(
                    upstream.content, media_type, settings.avatar_cache_ttl_seconds
                )
            logger.info(
                "avatar provider returned unusable response user_id=%s provider=%s status=%s",
                user.id,
                index,
                upstream.status_code,
            )
        except Exception:  # noqa: BLE001 - 第三方头像不可用不能影响页面 / 其它 API
            logger.info("avatar provider failed user_id=%s provider=%s", user.id, index)

    cache[user.id] = {
        "expires_at": now + max(1, int(settings.avatar_failure_ttl_seconds)),
        "body": None,
        "media_type": "text/plain",
    }
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="正版头像暂不可用")
