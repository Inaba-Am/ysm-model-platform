"""Microsoft OAuth 2.0（授权码 + PKCE）→ Xbox Live → XSTS → Minecraft Services。

只使用各服务的官方 HTTPS 端点；不写死任何 Client ID / Tenant ID / Redirect URI。
Microsoft / Xbox / Minecraft 的 access token 仅存在于单次回调的内存中，不写数据库、
不写日志、不返回给浏览器；最终只落库 Minecraft 正版 UUID 与玩家名。
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from .oauth_config import MicrosoftOAuthConfig, normalize_tenant_id

logger = logging.getLogger(__name__)

# ---- 提供方端点与固定协议常量（不是部署者配置，不需要也不应该由环境变量覆盖）----
LOGIN_HOST = "https://login.microsoftonline.com"
XBOX_LIVE_AUTH_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTHORIZE_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MINECRAFT_LOGIN_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
MINECRAFT_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
MICROSOFT_SCOPE = "XboxLive.signin"
MINECRAFT_RELYING_PARTY = "rp://api.minecraftservices.com/"
USER_AGENT = "YES-Model-Platform/0.1 (+microsoft-oauth-pkce)"


@dataclass(frozen=True)
class MinecraftIdentity:
    minecraft_uuid: str
    minecraft_name: str


class OAuthFlowError(Exception):
    """可安全回传给前端的稳定错误码；不会携带令牌、授权码或密钥。"""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def create_pkce_pair() -> tuple[str, str]:
    """RFC 7636：S256 code_challenge = BASE64URL(SHA256(ASCII(code_verifier)))。"""

    verifier = secrets.token_urlsafe(64)  # 86 个 URL 安全字符，满足 43-128 限制
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def create_state() -> str:
    return secrets.token_urlsafe(32)


def pkce_challenge_for(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _tenant_segment(tenant_id: str) -> str:
    try:
        return normalize_tenant_id(tenant_id)
    except ValueError as exc:
        raise OAuthFlowError("oauth_config_error", "Microsoft OAuth Tenant ID 配置无效") from exc


def build_authorize_url(config: MicrosoftOAuthConfig, *, state: str, code_challenge: str) -> str:
    tenant = _tenant_segment(config.tenant_id)
    params = {
        "client_id": config.client_id,
        "response_type": "code",
        "redirect_uri": config.redirect_uri,
        "response_mode": "query",
        "scope": MICROSOFT_SCOPE,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{LOGIN_HOST}/{tenant}/oauth2/v2.0/authorize?{urlencode(params)}"


class MicrosoftAuthClient:
    """外部认证链客户端；测试通过注入 httpx.MockTransport 完整模拟各提供方。"""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None, timeout: float = 15.0) -> None:
        self._transport = transport
        self._timeout = httpx.Timeout(timeout, connect=min(timeout, 5.0))

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport,
            timeout=self._timeout,
            follow_redirects=False,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        )

    @staticmethod
    def _safe_json(response: httpx.Response) -> dict:
        try:
            data = response.json()
            return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001 - 提供方异常响应只记录状态码
            return {}

    async def exchange_code(
        self,
        config: MicrosoftOAuthConfig,
        *,
        code: str,
        code_verifier: str,
        client_secret: str | None = None,
    ) -> str:
        tenant = _tenant_segment(config.tenant_id)
        form = {
            "client_id": config.client_id,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": config.redirect_uri,
            "code_verifier": code_verifier,
        }
        # 公开客户端（无 Secret）绝不发送 client_secret；机密 Web 应用可选附带
        if client_secret:
            form["client_secret"] = client_secret
        try:
            async with self._client() as client:
                response = await client.post(
                    f"{LOGIN_HOST}/{tenant}/oauth2/v2.0/token",
                    data=form,
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            logger.warning("Microsoft token endpoint request failed: %s", type(exc).__name__)
            raise OAuthFlowError("oauth_service_unavailable", "无法连接 Microsoft 登录服务，请稍后重试") from exc

        if response.status_code != 200:
            body = self._safe_json(response)
            error = str(body.get("error") or "unknown")[:64]
            logger.warning(
                "Microsoft token exchange failed status=%s error=%s trace_id=%s",
                response.status_code,
                error,
                str(body.get("trace_id") or "")[:64],
            )
            if error in {"invalid_client", "unauthorized_client"}:
                raise OAuthFlowError("oauth_config_error", "Microsoft 拒绝了应用凭证，请管理员检查 Client ID / Client Secret / Tenant ID")
            if error == "invalid_grant":
                raise OAuthFlowError("oauth_token_exchange_failed", "Microsoft 授权码无效或已过期，请重新登录")
            raise OAuthFlowError("oauth_token_exchange_failed", "Microsoft 令牌交换失败，请稍后重试")
        token = self._safe_json(response).get("access_token")
        if not isinstance(token, str) or not token:
            logger.warning("Microsoft token response missing access_token status=%s", response.status_code)
            raise OAuthFlowError("oauth_token_exchange_failed", "Microsoft 令牌响应缺少 access_token")
        return token

    async def authenticate_xbox_live(self, microsoft_access_token: str) -> tuple[str, str]:
        payload = {
            "Properties": {
                "AuthMethod": "RPS",
                "SiteName": "user.auth.xboxlive.com",
                "RpsTicket": f"d={microsoft_access_token}",
            },
            "RelyingParty": "http://auth.xboxlive.com",
            "TokenType": "JWT",
        }
        try:
            async with self._client() as client:
                response = await client.post(XBOX_LIVE_AUTH_URL, json=payload, headers={"Accept": "application/json"})
        except httpx.HTTPError as exc:
            logger.warning("Xbox Live authentication request failed: %s", type(exc).__name__)
            raise OAuthFlowError("xbox_service_unavailable", "无法连接 Xbox Live 服务，请稍后重试") from exc
        if response.status_code != 200:
            logger.warning("Xbox Live authentication failed status=%s", response.status_code)
            raise OAuthFlowError("xbox_auth_failed", "Xbox Live 身份验证失败，请稍后重试")
        body = self._safe_json(response)
        token = body.get("Token")
        uhs = self._extract_uhs(body)
        if not isinstance(token, str) or not token or not uhs:
            logger.warning("Xbox Live response missing Token/uhs")
            raise OAuthFlowError("xbox_auth_failed", "Xbox Live 返回了无法识别的响应")
        return token, uhs

    @staticmethod
    def _extract_uhs(body: dict) -> str:
        claims = body.get("DisplayClaims")
        if not isinstance(claims, dict):
            return ""
        xui = claims.get("xui")
        if not isinstance(xui, list) or not xui or not isinstance(xui[0], dict):
            return ""
        uhs = xui[0].get("uhs")
        return uhs if isinstance(uhs, str) else ""

    async def authorize_xsts(self, xbox_live_token: str) -> tuple[str, str]:
        payload = {
            "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbox_live_token]},
            "RelyingParty": MINECRAFT_RELYING_PARTY,
            "TokenType": "JWT",
        }
        try:
            async with self._client() as client:
                response = await client.post(XSTS_AUTHORIZE_URL, json=payload, headers={"Accept": "application/json"})
        except httpx.HTTPError as exc:
            logger.warning("XSTS authorization request failed: %s", type(exc).__name__)
            raise OAuthFlowError("xbox_service_unavailable", "无法连接 Xbox Live 安全令牌服务，请稍后重试") from exc
        if response.status_code != 200:
            body = self._safe_json(response)
            raw_xerr = body.get("XErr")
            try:
                xerr = int(raw_xerr) if raw_xerr is not None else None
            except (TypeError, ValueError):
                xerr = None
            logger.warning("XSTS authorization failed status=%s XErr=%s", response.status_code, xerr)
            mapping = {
                2148916227: ("xbox_banned", "该 Xbox 账号已被封禁，无法登录"),
                2148916233: ("xbox_no_account", "该微软账号尚未创建 Xbox 档案，请先登录 Xbox 或 Minecraft 官网完成创建"),
                2148916235: ("xbox_region_unavailable", "该账号所在国家或地区不支持 Xbox Live"),
                2148916236: ("xbox_parental_restricted", "该账号需要完成 Xbox 成人验证或家长同意"),
                2148916237: ("xbox_parental_restricted", "该账号需要完成 Xbox 成人验证或家长同意"),
                2148916238: ("xbox_child_account", "该账号是未成年人账号，需由成人将其加入 Microsoft Family 后才能登录"),
            }
            code, message = mapping.get(xerr, ("xsts_auth_failed", "Xbox 安全令牌（XSTS）授权失败，无法完成 Minecraft 登录"))
            raise OAuthFlowError(code, message)
        body = self._safe_json(response)
        token = body.get("Token")
        uhs = self._extract_uhs(body)
        if not isinstance(token, str) or not token or not uhs:
            logger.warning("XSTS response missing Token/uhs")
            raise OAuthFlowError("xsts_auth_failed", "XSTS 返回了无法识别的响应")
        return token, uhs

    async def login_minecraft(self, user_hash: str, xsts_token: str) -> str:
        payload = {"identityToken": f"XBL3.0 x={user_hash};{xsts_token}"}
        try:
            async with self._client() as client:
                response = await client.post(
                    MINECRAFT_LOGIN_URL,
                    json=payload,
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            logger.warning("Minecraft login request failed: %s", type(exc).__name__)
            raise OAuthFlowError("minecraft_service_unavailable", "无法连接 Minecraft Services，请稍后重试") from exc
        if response.status_code != 200:
            body = self._safe_json(response)
            error = str(body.get("error") or "")[:64]
            logger.warning("Minecraft login failed status=%s error=%s", response.status_code, error)
            if response.status_code == 403:
                raise OAuthFlowError(
                    "minecraft_app_not_approved",
                    "Minecraft Services 拒绝了本应用（403）：Client ID 可能尚未通过 Minecraft API 访问审批",
                )
            raise OAuthFlowError("minecraft_auth_failed", "Minecraft Services 登录失败，请稍后重试")
        token = self._safe_json(response).get("access_token")
        if not isinstance(token, str) or not token:
            logger.warning("Minecraft login response missing access_token")
            raise OAuthFlowError("minecraft_auth_failed", "Minecraft Services 未返回访问令牌")
        return token

    async def fetch_profile(self, minecraft_access_token: str) -> MinecraftIdentity:
        try:
            async with self._client() as client:
                response = await client.get(
                    MINECRAFT_PROFILE_URL,
                    headers={"Authorization": f"Bearer {minecraft_access_token}", "Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            logger.warning("Minecraft profile request failed: %s", type(exc).__name__)
            raise OAuthFlowError("minecraft_service_unavailable", "无法连接 Minecraft Services 档案接口，请稍后重试") from exc
        if response.status_code == 404:
            logger.info("Minecraft profile not found (account has no Java profile)")
            raise OAuthFlowError(
                "minecraft_no_profile",
                "该微软账号没有可用的 Minecraft Java Edition 档案（未购买、未创建角色，或 Game Pass 尚未初始化）",
            )
        if response.status_code != 200:
            logger.warning("Minecraft profile failed status=%s", response.status_code)
            if response.status_code == 403:
                raise OAuthFlowError("minecraft_app_not_approved", "Minecraft Services 拒绝了档案请求（403）")
            raise OAuthFlowError("minecraft_auth_failed", "获取 Minecraft 档案失败，请稍后重试")
        body = self._safe_json(response)
        raw_id = body.get("id")
        name = body.get("name")
        if not isinstance(raw_id, str) or not isinstance(name, str):
            logger.warning("Minecraft profile response missing id/name")
            raise OAuthFlowError("minecraft_profile_invalid", "Minecraft 档案响应缺少 UUID 或玩家名")
        name = name.strip()
        if not name or len(name) > 64 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
            raise OAuthFlowError("minecraft_profile_invalid", "Minecraft 档案返回的玩家名不合法")
        try:
            # Minecraft profile id 通常为 32 位无连字符十六进制；统一为标准带连字符小写 UUID
            canonical = str(uuid.UUID(raw_id.strip()))
        except (ValueError, AttributeError, TypeError) as exc:
            raise OAuthFlowError("minecraft_profile_invalid", "Minecraft 档案返回的 UUID 不合法") from exc
        return MinecraftIdentity(minecraft_uuid=canonical, minecraft_name=name)

    async def authenticate(
        self,
        config: MicrosoftOAuthConfig,
        *,
        code: str,
        code_verifier: str,
        client_secret: str | None = None,
    ) -> MinecraftIdentity:
        microsoft_token = await self.exchange_code(
            config, code=code, code_verifier=code_verifier, client_secret=client_secret
        )
        xbox_live_token, _ = await self.authenticate_xbox_live(microsoft_token)
        xsts_token, user_hash = await self.authorize_xsts(xbox_live_token)
        minecraft_token = await self.login_minecraft(user_hash, xsts_token)
        return await self.fetch_profile(minecraft_token)
