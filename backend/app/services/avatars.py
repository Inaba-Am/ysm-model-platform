"""Minecraft 正版头像服务模板：只使用已验证的 minecraft_uuid，不请求微软头像。"""

from __future__ import annotations

from ..config import Settings


def avatar_provider_urls(settings: Settings, minecraft_uuid: str) -> tuple[str, str]:
    """按配置模板拼出主 / 回退头像 URL（UUID 使用标准带连字符格式）。"""

    primary = settings.avatar_primary_url_template.format(uuid=minecraft_uuid)
    fallback = settings.avatar_fallback_url_template.format(uuid=minecraft_uuid)
    return primary, fallback
