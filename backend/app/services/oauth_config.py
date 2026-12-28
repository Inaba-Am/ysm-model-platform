"""Microsoft OAuth 配置的读取、规范化与校验。

配置只来自数据库 system_settings；代码与 .env 均不提供 Client ID / Tenant ID /
Redirect URI 的默认值。每次请求实时读取，保存后立即生效，无需重启。
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from .settings_service import (
    MICROSOFT_CLIENT_ID,
    MICROSOFT_CLIENT_SECRET_ENCRYPTED,
    MICROSOFT_OAUTH_ENABLED,
    MICROSOFT_REDIRECT_URI,
    MICROSOFT_TENANT_ID,
    get_bool_setting,
    get_text_setting,
)

MICROSOFT_CALLBACK_PATH = "/api/auth/microsoft/callback"
TENANT_SPECIAL_VALUES = frozenset({"consumers", "organizations", "common"})
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
CLIENT_SECRET_MAX_LENGTH = 512


def normalize_client_id(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if len(raw) > 64:
        raise ValueError("microsoft_client_id 必须是 Azure 应用注册中的 Application (client) ID（GUID）")
    try:
        return str(uuid.UUID(raw)).lower()
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("microsoft_client_id 必须是合法的 GUID（Azure 应用注册中的 Application (client) ID）") from exc


def normalize_tenant_id(value: str) -> str:
    raw = (value or "").strip().lower()
    if not raw:
        return ""
    if raw in TENANT_SPECIAL_VALUES:
        return raw
    if len(raw) > 64:
        raise ValueError("microsoft_tenant_id 只能填写 consumers / organizations / common 或租户 ID（GUID）")
    try:
        return str(uuid.UUID(raw)).lower()
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("microsoft_tenant_id 只能填写 consumers / organizations / common 或租户 ID（GUID）") from exc


def normalize_redirect_uri(value: str) -> str:
    """校验绝对 http(s) 回调地址；路径必须固定为 /api/auth/microsoft/callback。"""

    raw = (value or "").strip()
    if not raw:
        return ""
    if len(raw) > 256:
        raise ValueError("microsoft_redirect_uri 不能超过 256 个字符（Microsoft Entra 的限制）")
    if not raw.isascii() or _CONTROL_RE.search(raw) or any(ch.isspace() for ch in raw):
        raise ValueError("microsoft_redirect_uri 只能包含 ASCII 可见字符，不能有空白")
    if "\\" in raw:
        raise ValueError("microsoft_redirect_uri 格式不合法")
    try:
        parts = urlsplit(raw)
        port = parts.port  # 触发非法端口校验
    except ValueError as exc:
        raise ValueError("microsoft_redirect_uri 不是合法的 URL") from exc
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("microsoft_redirect_uri 必须是完整的 http:// 或 https:// 绝对地址")
    if parts.username is not None or parts.password is not None:
        raise ValueError("microsoft_redirect_uri 不能包含用户名或密码")
    if parts.query or parts.fragment or "?" in raw or "#" in raw:
        raise ValueError("microsoft_redirect_uri 不能包含查询参数（?）或片段（#）")
    if parts.path != MICROSOFT_CALLBACK_PATH:
        raise ValueError(
            f"microsoft_redirect_uri 的路径必须固定为 {MICROSOFT_CALLBACK_PATH}，例如 https://your-domain.example{MICROSOFT_CALLBACK_PATH}"
        )
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("microsoft_redirect_uri 端口不合法")
    if scheme == "http" and parts.hostname.lower() not in _LOOPBACK_HOSTS:
        raise ValueError("只有本机 localhost / 127.0.0.1 测试地址可以使用 http://，正式环境必须使用 https://")
    return raw


def normalize_client_secret(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if len(raw) > CLIENT_SECRET_MAX_LENGTH:
        raise ValueError(f"microsoft_client_secret 不能超过 {CLIENT_SECRET_MAX_LENGTH} 个字符")
    if _CONTROL_RE.search(raw):
        raise ValueError("microsoft_client_secret 不能包含控制字符")
    return raw


@dataclass(frozen=True)
class MicrosoftOAuthConfig:
    enabled: bool
    client_id: str
    tenant_id: str
    redirect_uri: str
    client_secret_encrypted: str

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.tenant_id and self.redirect_uri)

    @property
    def ready(self) -> bool:
        return self.enabled and self.configured

    @property
    def has_client_secret(self) -> bool:
        return bool(self.client_secret_encrypted)


def get_microsoft_oauth_config(db: Session) -> MicrosoftOAuthConfig:
    return MicrosoftOAuthConfig(
        enabled=get_bool_setting(db, MICROSOFT_OAUTH_ENABLED, False),
        client_id=get_text_setting(db, MICROSOFT_CLIENT_ID, ""),
        tenant_id=get_text_setting(db, MICROSOFT_TENANT_ID, ""),
        redirect_uri=get_text_setting(db, MICROSOFT_REDIRECT_URI, ""),
        client_secret_encrypted=get_text_setting(db, MICROSOFT_CLIENT_SECRET_ENCRYPTED, ""),
    )


def missing_fields(config: MicrosoftOAuthConfig) -> list[str]:
    names = {
        "microsoft_client_id": config.client_id,
        "microsoft_tenant_id": config.tenant_id,
        "microsoft_redirect_uri": config.redirect_uri,
    }
    return [name for name, value in names.items() if not value]
