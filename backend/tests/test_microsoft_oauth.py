"""Microsoft OAuth（授权码 + PKCE）→ Xbox Live → XSTS → Minecraft Services 全链路与后台配置测试。

所有外部认证请求均由 httpx.MockTransport 模拟，不访问真实微软 / Xbox / Mojang 服务。
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import func, select

from app.models import Authorization, Model, OAuthLoginCode, OAuthState, SystemSetting, User, utcnow
from app.services.microsoft_auth import (
    MINECRAFT_LOGIN_URL,
    MINECRAFT_PROFILE_URL,
    XBOX_LIVE_AUTH_URL,
    XSTS_AUTHORIZE_URL,
    pkce_challenge_for,
)
from app.services.oauth_config import get_microsoft_oauth_config
from app.services.secret_box import decrypt_secret, encrypt_secret
from support import (
    AUTHOR_UUID,
    GHOST_UUID,
    PASSWORD,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login,
    login_token,
    upload_model,
    ysm_bytes,
)

TEST_CLIENT_ID = "11111111-2222-4333-8444-555555555555"
TEST_TENANT = "consumers"
TEST_REDIRECT = "http://localhost:8000/api/auth/microsoft/callback"
TEST_SECRET = "unit-test-client-secret-sentinel~" + secrets.token_urlsafe(12)
MS_TOKEN = "MS-ACCESS-TOKEN-SENTINEL-001"
XBL_TOKEN = "XBL-TOKEN-SENTINEL-002"
XSTS_TOKEN = "XSTS-TOKEN-SENTINEL-003"
MC_TOKEN = "MC-ACCESS-TOKEN-SENTINEL-004"
PROFILE_HEX = "0123456789abcdef0123456789abcdef"
PROFILE_UUID = str(uuid.UUID(PROFILE_HEX))
ALL_SENTINELS = (MS_TOKEN, XBL_TOKEN, XSTS_TOKEN, MC_TOKEN)


class MicrosoftMock:
    """模拟 Microsoft token 端点与 Minecraft 认证链的四个下游服务。"""

    def __init__(self) -> None:
        self.profile_id = PROFILE_HEX
        self.profile_name = "SteveArtisan"
        self.requests: list[httpx.Request] = []
        self.token_form: dict[str, list[str]] = {}
        self.xbox_payload: dict = {}
        self.xsts_payload: dict = {}
        self.minecraft_payload: dict = {}
        self.profile_auth_header = ""
        self.token_content_type = ""
        self.json_content_types: list[str] = []
        self.token_failure: tuple[int, dict] | None = None
        self.xbox_failure: tuple[int, dict] | None = None
        self.xsts_failure: tuple[int, dict] | None = None
        self.minecraft_failure: tuple[int, dict] | None = None
        self.profile_failure: tuple[int, dict] | None = None
        self.xbox_network_error = False

    def install(self, app) -> None:
        app.state.microsoft_http_transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        host = request.url.host
        path = request.url.path

        if host == "login.microsoftonline.com" and path.endswith("/oauth2/v2.0/token"):
            self.token_content_type = request.headers.get("content-type", "")
            self.token_form = parse_qs(request.content.decode("utf-8"), keep_blank_values=True)
            if self.token_failure:
                status, body = self.token_failure
                return httpx.Response(status, json=body, request=request)
            return httpx.Response(
                200,
                json={"access_token": MS_TOKEN, "token_type": "Bearer", "expires_in": 3600, "scope": "XboxLive.signin"},
                request=request,
            )

        if url == XBOX_LIVE_AUTH_URL:
            self.json_content_types.append(request.headers.get("content-type", ""))
            self.xbox_payload = json.loads(request.content)
            if self.xbox_network_error:
                raise httpx.ConnectError("simulated Xbox network failure", request=request)
            if self.xbox_failure:
                status, body = self.xbox_failure
                return httpx.Response(status, json=body, request=request)
            return httpx.Response(200, json={"Token": XBL_TOKEN, "DisplayClaims": {"xui": [{"uhs": "xbl-uhs"}]}}, request=request)

        if url == XSTS_AUTHORIZE_URL:
            self.json_content_types.append(request.headers.get("content-type", ""))
            self.xsts_payload = json.loads(request.content)
            if self.xsts_failure:
                status, body = self.xsts_failure
                return httpx.Response(status, json=body, request=request)
            return httpx.Response(200, json={"Token": XSTS_TOKEN, "DisplayClaims": {"xui": [{"uhs": "xsts-uhs-456"}]}}, request=request)

        if url == MINECRAFT_LOGIN_URL:
            self.json_content_types.append(request.headers.get("content-type", ""))
            self.minecraft_payload = json.loads(request.content)
            if self.minecraft_failure:
                status, body = self.minecraft_failure
                return httpx.Response(status, json=body, request=request)
            return httpx.Response(200, json={"access_token": MC_TOKEN, "token_type": "Bearer", "expires_in": 86400}, request=request)

        if url == MINECRAFT_PROFILE_URL:
            self.profile_auth_header = request.headers.get("authorization", "")
            if self.profile_failure:
                status, body = self.profile_failure
                return httpx.Response(status, json=body, request=request)
            return httpx.Response(200, json={"id": self.profile_id, "name": self.profile_name}, request=request)

        raise AssertionError(f"unexpected outbound request in test: {request.method} {url}")

    def form_value(self, key: str) -> str:
        values = self.token_form.get(key)
        return values[0] if values else ""


@pytest.fixture()
def ms(app):
    mock = MicrosoftMock()
    mock.install(app)
    return mock


def _admin_headers(client, add_user) -> dict[str, str]:
    add_user("rootadmin")
    return bearer(login_token(client, "rootadmin"))


def _configure(client, headers: dict[str, str], **overrides) -> dict:
    payload = {
        "microsoft_oauth_enabled": True,
        "microsoft_client_id": TEST_CLIENT_ID,
        "microsoft_tenant_id": TEST_TENANT,
        "microsoft_redirect_uri": TEST_REDIRECT,
    }
    payload.update(overrides)
    response = client.put("/api/admin/settings", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _start(client, role: str = "player"):
    response = client.get(f"/api/auth/microsoft/login?role={role}", follow_redirects=False)
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    parts = urlsplit(location)
    params = parse_qs(parts.query)
    return response, parts, params, params["state"][0]


def _callback(client, state: str, code: str = "auth-code-test"):
    return client.get("/api/auth/microsoft/callback", params={"code": code, "state": state}, follow_redirects=False)


def _set_cookie_headers(response: httpx.Response) -> list[str]:
    return response.headers.get_list("set-cookie")


# ----------------------------- 配置模型与实时生效 -----------------------------


def test_oauth_disabled_by_default_status_hides_configuration_and_login_is_503(client):
    status = client.get("/api/auth/microsoft/status")
    assert status.status_code == 200 and status.json() == {"enabled": False}
    login_resp = client.get("/api/auth/microsoft/login")
    assert login_resp.status_code == 503
    assert "未启用" in login_resp.json()["detail"]
    # 公开状态不泄露任何配置字段
    assert set(status.json().keys()) == {"enabled"}


def test_oauth_settings_normalization_validation_and_hot_effect(app, client, add_user):
    headers = _admin_headers(client, add_user)
    # 关闭状态下可以分步保存，但只填一部分不会变成 ready
    partial = client.put("/api/admin/settings", json={"microsoft_client_id": TEST_CLIENT_ID.upper().replace("-", "")}, headers=headers)
    assert partial.status_code == 200
    got = partial.json()
    assert got["microsoft_client_id"] == TEST_CLIENT_ID  # GUID 规范化
    assert got["microsoft_oauth_enabled"] is False and got["microsoft_oauth_ready"] is False
    assert got["microsoft_tenant_id"] == "" and got["microsoft_redirect_uri"] == ""

    # 开启前必须完整配置
    missing = client.put("/api/admin/settings", json={"microsoft_oauth_enabled": True}, headers=headers)
    assert missing.status_code == 422
    detail = missing.json()["detail"]
    assert "microsoft_tenant_id" in detail and "microsoft_redirect_uri" in detail

    # 非法 Client ID / Tenant / 额外字段
    assert client.put("/api/admin/settings", json={"microsoft_client_id": "not-a-guid"}, headers=headers).status_code == 422
    assert client.put("/api/admin/settings", json={"microsoft_tenant_id": "evil.example.com"}, headers=headers).status_code == 422
    assert client.put("/api/admin/settings", json={"microsoft_tenant_id": "contoso.onmicrosoft.com"}, headers=headers).status_code == 422
    assert client.put("/api/admin/settings", json={"unknown_oauth_key": "x"}, headers=headers).status_code == 422

    # Redirect URI 保存时严格校验格式与固定回调路径
    invalid_redirects = [
        "",
        "/api/auth/microsoft/callback",
        "ftp://localhost:8000/api/auth/microsoft/callback",
        "http://example.com/api/auth/microsoft/callback",
        "http://192.168.1.10:8000/api/auth/microsoft/callback",
        "https://example.com/wrong-path",
        "https://example.com/api/auth/microsoft/callback/",
        "https://example.com/api/auth/microsoft/callback?x=1",
        "https://example.com/api/auth/microsoft/callback#frag",
        "https://user:pass@example.com/api/auth/microsoft/callback",
        "javascript:alert(1)//api/auth/microsoft/callback",
    ]
    for bad in invalid_redirects:
        if bad == "":
            continue  # 空串在关闭状态下表示清除，单独验证
        resp = client.put("/api/admin/settings", json={"microsoft_redirect_uri": bad}, headers=headers)
        assert resp.status_code == 422, (bad, resp.text)
    # 空值可清除（仍保持未启用）
    cleared = client.put("/api/admin/settings", json={"microsoft_redirect_uri": ""}, headers=headers)
    assert cleared.status_code == 200 and cleared.json()["microsoft_redirect_uri"] == ""

    # 合法形式：localhost http、127.0.0.1 http、正式域名 https、GUID 租户规范化
    for good in [
        "http://localhost:8000/api/auth/microsoft/callback",
        "http://127.0.0.1:8000/api/auth/microsoft/callback",
        "https://mc.example.org/api/auth/microsoft/callback",
    ]:
        resp = client.put("/api/admin/settings", json={"microsoft_redirect_uri": good}, headers=headers)
        assert resp.status_code == 200 and resp.json()["microsoft_redirect_uri"] == good
    tenant_guid = "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE"
    normalized = client.put("/api/admin/settings", json={"microsoft_tenant_id": tenant_guid}, headers=headers)
    assert normalized.status_code == 200 and normalized.json()["microsoft_tenant_id"] == tenant_guid.lower()
    for special in ["consumers", "organizations", "common"]:
        assert client.put("/api/admin/settings", json={"microsoft_tenant_id": special}, headers=headers).json()["microsoft_tenant_id"] == special

    # 完整配置 + 启用 → enabled；保存即生效，无需重启
    saved = _configure(client, headers, microsoft_tenant_id="consumers", microsoft_redirect_uri=TEST_REDIRECT)
    assert saved["microsoft_oauth_enabled"] is True and saved["microsoft_oauth_ready"] is True
    assert client.get("/api/auth/microsoft/status").json() == {"enabled": True}
    first = client.get("/api/auth/microsoft/login", follow_redirects=False)
    assert first.status_code == 302 and first.headers["location"].startswith("https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize?")

    # 关闭立即生效
    disabled = client.put("/api/admin/settings", json={"microsoft_oauth_enabled": False}, headers=headers)
    assert disabled.status_code == 200 and disabled.json()["microsoft_oauth_enabled"] is False and disabled.json()["microsoft_oauth_ready"] is False
    assert client.get("/api/auth/microsoft/status").json() == {"enabled": False}
    assert client.get("/api/auth/microsoft/login").status_code == 503

    # 配置保存在 system_settings 表，GET 只返回配置字段不含 Secret 明文
    with app.state.session_factory() as db:
        rows = {r.key: r.value for r in db.scalars(select(SystemSetting)).all()}
    assert rows["microsoft_oauth_enabled"] == "false"
    assert rows["microsoft_client_id"] == TEST_CLIENT_ID
    assert rows["microsoft_tenant_id"] == "consumers"
    assert rows["microsoft_redirect_uri"] == TEST_REDIRECT
    assert rows["microsoft_client_secret_encrypted"] == ""


# ----------------------------- 授权请求与状态安全 -----------------------------


def test_authorization_request_uses_pkce_s256_state_cookie_and_no_hardcoded_config(app, client, add_user, ms, caplog):
    caplog.set_level("INFO")
    headers = _admin_headers(client, add_user)
    _configure(client, headers, microsoft_tenant_id="consumers")
    response, parts, params, state = _start(client, "player")
    assert parts.scheme == "https" and parts.netloc == "login.microsoftonline.com"
    assert parts.path == "/consumers/oauth2/v2.0/authorize"
    assert params["client_id"] == [TEST_CLIENT_ID]
    assert params["response_type"] == ["code"]
    assert params["redirect_uri"] == [TEST_REDIRECT]
    assert params["response_mode"] == ["query"]
    assert params["scope"] == ["XboxLive.signin"]
    assert params["code_challenge_method"] == ["S256"]
    assert len(params["state"][0]) >= 43 and len(params["code_challenge"][0]) == 43
    assert "client_secret" not in params and "client_assertion" not in params
    assert "openid" not in params["scope"][0] and "offline_access" not in params["scope"][0]

    set_cookies = " | ".join(_set_cookie_headers(response)).lower()
    assert "yes_oauth_state=" in set_cookies and "httponly" in set_cookies and "samesite=lax" in set_cookies and "path=/api/auth/microsoft" in set_cookies
    assert client.cookies.get("yes_oauth_state") == state

    with app.state.session_factory() as db:
        records = db.scalars(select(OAuthState)).all()
        assert len(records) == 1
        record = records[0]
        assert record.state_hash == hashlib.sha256(state.encode()).hexdigest()
        assert state not in record.state_hash and record.code_verifier != state
        assert pkce_challenge_for(record.code_verifier) == params["code_challenge"][0]
        assert record.role == "player" and record.client_id == TEST_CLIENT_ID
        assert record.tenant_id == "consumers" and record.redirect_uri == TEST_REDIRECT
        assert record.expires_at > int(time.time()) + 500
        assert set(record.code_verifier) <= set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")

    # 两次发起得到不同的 state / verifier
    _, _, params2, state2 = _start(client, "author")
    assert state2 != state and params2["code_challenge"][0] != params["code_challenge"][0]
    # 授权配置不回显到日志
    log_text = caplog.text
    assert TEST_SECRET not in log_text and all(token not in log_text for token in ALL_SENTINELS)


def test_oauth_state_cookie_csrf_replay_expiry_and_provider_errors(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)

    # 1) 缺少浏览器绑定 cookie
    _, _, _, state = _start(client)
    client.cookies.clear()
    resp = _callback(client, state)
    assert resp.status_code == 302 and resp.headers["location"] == "/admin/?oauth_error=oauth_state_invalid"
    assert ms.requests == []

    # 2) query state 与 cookie 不一致
    _, _, _, state = _start(client)
    resp = _callback(client, "tampered-state-value")
    assert resp.headers["location"] == "/admin/?oauth_error=oauth_state_invalid"
    assert ms.requests == []

    # 3) 用户拒绝授权
    _, _, _, state = _start(client)
    resp = client.get("/api/auth/microsoft/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert resp.headers["location"] == "/admin/?oauth_error=oauth_denied" and ms.requests == []
    assert not client.cookies.get("yes_oauth_state")

    # 4) 其他 provider error 不向浏览器回传原始 error_description
    _, _, _, state = _start(client)
    resp = client.get("/api/auth/microsoft/callback", params={"error": "interaction_required", "error_description": "super-secret-provider-detail", "state": state}, follow_redirects=False)
    assert resp.headers["location"] == "/admin/?oauth_error=oauth_callback_error"
    assert "super-secret-provider-detail" not in resp.headers["location"]

    # 5) 过期 state
    _, _, _, state = _start(client)
    with app.state.session_factory() as db:
        record = db.get(OAuthState, hashlib.sha256(state.encode()).hexdigest())
        record.expires_at = int(time.time()) - 1
        db.commit()
    resp = _callback(client, state)
    assert resp.headers["location"] == "/admin/?oauth_error=oauth_state_invalid" and ms.requests == []

    # 6) 回调前管理员关闭开关 → 立即拒绝，不请求外部服务
    _, _, _, state = _start(client)
    assert client.put("/api/admin/settings", json={"microsoft_oauth_enabled": False}, headers=headers).status_code == 200
    resp = _callback(client, state)
    assert resp.headers["location"] == "/admin/?oauth_error=oauth_not_configured" and ms.requests == []
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1  # 只有管理员


# ----------------------------- 完整成功链路 -----------------------------


def test_full_oauth_flow_binds_verified_uuid_issues_jwt_and_never_leaks_tokens(app, client, add_user, ms, caplog):
    caplog.set_level("INFO")
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    response, parts, params, state = _start(client, "player")
    assert params["scope"] == ["XboxLive.signin"]

    with app.state.session_factory() as db:
        record = db.get(OAuthState, hashlib.sha256(state.encode()).hexdigest())
        verifier = record.code_verifier

    callback = _callback(client, state, code="auth-code-test")
    assert callback.status_code == 302
    assert callback.headers["location"] == "/admin/?oauth=success"
    assert "no-store" in callback.headers.get("cache-control", "")
    raw_cookie_headers = " | ".join(_set_cookie_headers(callback)).lower()
    assert "yes_oauth_login=" in raw_cookie_headers and "httponly" in raw_cookie_headers
    assert "yes_oauth_state=\"\"" in raw_cookie_headers or "yes_oauth_state=;" in raw_cookie_headers or "yes_oauth_state=\"\"" in raw_cookie_headers
    login_code = client.cookies.get("yes_oauth_login")
    assert login_code and len(login_code) >= 40

    # ---- 断言发给各提供方的请求严格符合认证链 ----
    assert len(ms.requests) == 5
    assert parts.netloc == "login.microsoftonline.com"
    assert ms.token_content_type.startswith("application/x-www-form-urlencoded")
    assert ms.form_value("client_id") == TEST_CLIENT_ID
    assert ms.form_value("grant_type") == "authorization_code"
    assert ms.form_value("code") == "auth-code-test"
    assert ms.form_value("redirect_uri") == TEST_REDIRECT
    assert ms.form_value("code_verifier") == verifier
    assert "client_secret" not in ms.token_form  # 未配置 Secret 时纯 PKCE，不发送该字段
    assert pkce_challenge_for(verifier) == params["code_challenge"][0]
    assert all(ct.startswith("application/json") for ct in ms.json_content_types)

    assert ms.xbox_payload == {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": f"d={MS_TOKEN}"},
        "RelyingParty": "http://auth.xboxlive.com",
        "TokenType": "JWT",
    }
    assert ms.xsts_payload == {
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [XBL_TOKEN]},
        "RelyingParty": "rp://api.minecraftservices.com/",
        "TokenType": "JWT",
    }
    assert ms.minecraft_payload == {"identityToken": f"XBL3.0 x=xsts-uhs-456;{XSTS_TOKEN}"}
    assert ms.profile_auth_header == f"Bearer {MC_TOKEN}"

    # ---- state 已消费；登录兑换码只存哈希 ----
    with app.state.session_factory() as db:
        assert db.get(OAuthState, hashlib.sha256(state.encode()).hexdigest()) is None
        codes = db.scalars(select(OAuthLoginCode)).all()
        assert len(codes) == 1
        assert codes[0].code_hash == hashlib.sha256(login_code.encode()).hexdigest()
        assert codes[0].code_hash != login_code and login_code not in codes[0].code_hash
        user = db.scalar(select(User).where(User.username == "steveartisan"))
        assert user is not None
        assert user.minecraft_uuid == PROFILE_UUID
        assert user.minecraft_name == "SteveArtisan"
        assert user.minecraft_verified_at is not None and user.minecraft_verified is True
        assert user.role == "player" and user.status == "active"
        assert user.password_hash.startswith("!oauth!") and not user.password_hash.startswith("$2")
        user_id = user.id
        for col in (user.password_hash, user.minecraft_name, user.minecraft_uuid):
            for token in ALL_SENTINELS:
                assert token not in (col or "")

    # 重放回调：state 已不存在 / cookie 已清除 → 失败且不再调用外部服务
    requests_before = len(ms.requests)
    replay_cb = _callback(client, state, code="auth-code-test")
    assert replay_cb.headers["location"] == "/admin/?oauth_error=oauth_state_invalid"
    assert len(ms.requests) == requests_before

    # ---- 浏览器用 HttpOnly 一次性兑换码换应用自己的 JWT ----
    exchange = client.post("/api/auth/microsoft/exchange")
    assert exchange.status_code == 200, exchange.text
    body = exchange.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 7 * 86400 and body["token"] == body["access_token"]
    assert body["user"]["id"] == user_id and body["user"]["username"] == "steveartisan"
    assert body["user"]["minecraft_uuid"] == PROFILE_UUID and body["user"]["minecraft_name"] == "SteveArtisan"
    assert body["user"]["minecraft_verified"] is True and body["user"]["role"] == "player"
    assert "password" not in exchange.text.lower() and "token_sentinel" not in exchange.text
    token = body["access_token"]

    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OAuthLoginCode)) == 0
    # 兑换码一次性：手工重放同一 cookie 必然失败
    replay_exchange = client.post("/api/auth/microsoft/exchange", cookies={"yes_oauth_login": login_code})
    assert replay_exchange.status_code == 400

    me = client.get("/api/auth/me", headers=bearer(token))
    assert me.status_code == 200 and me.json()["minecraft_verified"] is True and me.json()["minecraft_name"] == "SteveArtisan"
    mine = client.get("/api/models/mine", headers=bearer(token))
    assert mine.status_code == 200 and mine.json() == []
    # OAuth-only 账号没有可用密码，不能走密码登录
    assert login(client, "steveartisan", PASSWORD).status_code == 401

    # 内部令牌与 Secret 不写入日志、数据库设置或浏览器响应
    log_text = caplog.text
    for token in ALL_SENTINELS:
        assert token not in log_text
    assert TEST_SECRET not in log_text
    with app.state.session_factory() as db:
        settings_blob = " ".join(r.value for r in db.scalars(select(SystemSetting)).all())
        assert all(token not in settings_blob for token in ALL_SENTINELS)
    assert all(token not in exchange.text for token in ALL_SENTINELS)


def test_exchange_requires_valid_unexpired_cookie(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    # 没有 cookie
    assert client.post("/api/auth/microsoft/exchange").status_code == 400
    # 伪造 cookie
    assert client.post("/api/auth/microsoft/exchange", cookies={"yes_oauth_login": "made-up-code"}).status_code == 400
    # 过期兑换码
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    code = client.cookies.get("yes_oauth_login")
    with app.state.session_factory() as db:
        record = db.get(OAuthLoginCode, hashlib.sha256(code.encode()).hexdigest())
        record.expires_at = int(time.time()) - 1
        db.commit()
    expired = client.post("/api/auth/microsoft/exchange", cookies={"yes_oauth_login": code})
    assert expired.status_code == 400 and "过期" in expired.json()["detail"]
    with app.state.session_factory() as db:
        assert db.get(OAuthLoginCode, hashlib.sha256(code.encode()).hexdigest()) is None


# ----------------------------- 错误映射 -----------------------------


@pytest.mark.parametrize(
    ("knob", "value", "expected"),
    [
        ("token_failure", (400, {"error": "invalid_grant", "error_description": "bad code " + MS_TOKEN}), "oauth_token_exchange_failed"),
        ("token_failure", (401, {"error": "invalid_client"}), "oauth_config_error"),
        ("xbox_failure", (401, {"error": "invalid_token"}), "xbox_auth_failed"),
        ("xbox_network_error", True, "xbox_service_unavailable"),
        ("xsts_failure", (401, {"XErr": 2148916227}), "xbox_banned"),
        ("xsts_failure", (401, {"XErr": 2148916233}), "xbox_no_account"),
        ("xsts_failure", (401, {"XErr": 2148916235}), "xbox_region_unavailable"),
        ("xsts_failure", (401, {"XErr": 2148916236}), "xbox_parental_restricted"),
        ("xsts_failure", (401, {"XErr": 2148916238}), "xbox_child_account"),
        ("xsts_failure", (401, {"XErr": 99999}), "xsts_auth_failed"),
        ("minecraft_failure", (403, {"error": "Invalid app registration", "path": "/authentication/login_with_xbox"}), "minecraft_app_not_approved"),
        ("minecraft_failure", (503, {"error": "unavailable"}), "minecraft_auth_failed"),
        ("profile_failure", (404, {"error": "NOT_FOUND"}), "minecraft_no_profile"),
        ("profile_failure", (500, {"error": "internal"}), "minecraft_auth_failed"),
    ],
)
def test_provider_errors_are_mapped_to_stable_safe_codes(app, client, add_user, ms, knob, value, expected, caplog):
    caplog.set_level("INFO")
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    setattr(ms, knob, value)
    _, _, _, state = _start(client)
    response = _callback(client, state)
    assert response.status_code == 302
    assert response.headers["location"] == f"/admin/?oauth_error={expected}"
    assert response.headers["location"].count("?") == 1 and " " not in response.headers["location"]
    assert not any(h.lower().startswith("set-cookie: yes_oauth_login=") for h in _set_cookie_headers(response))
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1  # 仅管理员；认证失败不创建账号
        assert db.scalar(select(func.count()).select_from(OAuthLoginCode)) == 0
    assert all(token not in caplog.text for token in ALL_SENTINELS)


# ----------------------------- 角色、复用与账号安全 -----------------------------


def test_oauth_author_pending_until_admin_approval_then_login_and_auto_approve(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    ms.profile_name = "CrafterJane"
    ms.profile_id = str(uuid.UUID("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")).replace("-", "")
    _, _, _, state = _start(client, "author")
    first = _callback(client, state)
    assert first.headers["location"] == "/admin/?oauth_error=author_pending"
    assert not client.cookies.get("yes_oauth_login")
    with app.state.session_factory() as db:
        users = db.scalars(select(User).where(User.username == "crafterjane")).all()
        assert len(users) == 1
        author = users[0]
        assert author.role == "author" and author.status == "pending"
        assert author.minecraft_verified is True and author.minecraft_name == "CrafterJane"
        assert author.minecraft_uuid == "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        author_id = author.id
    # 待审批作者再次 OAuth 登录仍被拒绝，且不会重复建号
    _, _, _, state = _start(client, "player")
    again = _callback(client, state)
    assert again.headers["location"] == "/admin/?oauth_error=author_pending"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2

    assert client.post(f"/api/admin/users/{author_id}/approve", headers=headers).status_code == 200
    _, _, _, state = _start(client, "player")  # 已有账号角色保持不变
    success = _callback(client, state)
    assert success.headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200, exchanged.text
    author_token = exchanged.json()["access_token"]
    assert exchanged.json()["user"]["role"] == "author" and exchanged.json()["user"]["status"] == "active"
    assert client.get("/api/models", headers=bearer(author_token)).status_code == 200

    # 开启 auto_approve_authors 后，新作者首次 OAuth 注册直接 active
    assert client.put("/api/admin/settings", json={"auto_approve_authors": True}, headers=headers).status_code == 200
    ms.profile_name = "AutoAuthor"
    ms.profile_id = str(uuid.UUID("bbbbbbbb-cccc-4ddd-8eee-ffffffffffff")).replace("-", "")
    _, _, _, state = _start(client, "author")
    auto = _callback(client, state)
    assert auto.headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200 and exchanged.json()["user"]["role"] == "author" and exchanged.json()["user"]["status"] == "active"


def test_returning_verified_account_is_reused_and_name_updated_without_duplicate(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    first = client.post("/api/auth/microsoft/exchange")
    assert first.status_code == 200
    first_id = first.json()["user"]["id"]
    assert first.json()["user"]["username"] == "steveartisan"

    # 同一正版 UUID 改名后再次登录：复用账号、更新正版玩家名、内部用户名保持稳定
    ms.profile_name = "SteveRenamed"
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    second = client.post("/api/auth/microsoft/exchange")
    assert second.status_code == 200
    assert second.json()["user"]["id"] == first_id
    assert second.json()["user"]["minecraft_name"] == "SteveRenamed"
    assert second.json()["user"]["username"] == "steveartisan"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2  # 管理员 + 一个 OAuth 账号


def test_soft_deleted_oauth_account_releases_uuid_for_reregistration(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    first = client.post("/api/auth/microsoft/exchange")
    assert first.status_code == 200, first.text
    first_user = first.json()["user"]
    first_id = first_user["id"]

    deleted = client.request(
        "DELETE",
        f"/api/admin/users/{first_id}",
        headers=headers,
        json=confirmation(first_user["username"]),
    )
    assert deleted.status_code == 204, deleted.text

    # 软删除墓碑不再占用 UUID：同一正版账号再次 OAuth 登录应创建新的已验证账号
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    second = client.post("/api/auth/microsoft/exchange")
    assert second.status_code == 200, second.text
    second_user = second.json()["user"]
    assert second_user["id"] != first_id
    assert second_user["minecraft_uuid"] == PROFILE_UUID
    assert second_user["minecraft_verified"] is True and second_user["status"] == "active"
    with app.state.session_factory() as db:
        old_row = db.get(User, first_id)
        new_row = db.get(User, second_user["id"])
        assert old_row is not None and old_row.status == "deleted" and old_row.deleted_at is not None
        assert old_row.minecraft_uuid == PROFILE_UUID
        assert new_row is not None and new_row.status == "active" and new_row.deleted_at is None
        assert new_row.minecraft_uuid == PROFILE_UUID and new_row.minecraft_verified_at is not None


def test_username_collision_does_not_take_over_legacy_account(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    # 历史本地账号：用户名与即将登录的 Minecraft 玩家名冲突，UUID 也相同，但未验证
    legacy_id = add_user("steveartisan", role="player", minecraft_uuid=PROFILE_UUID, password=PASSWORD, verified=False)
    _configure(client, headers)
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200, exchanged.text
    new_user = exchanged.json()["user"]
    assert new_user["id"] != legacy_id
    assert new_user["username"] != "steveartisan" and new_user["username"].startswith("steveartisan_")
    assert new_user["minecraft_uuid"] == PROFILE_UUID and new_user["minecraft_verified"] is True
    with app.state.session_factory() as db:
        legacy = db.get(User, legacy_id)
        assert legacy is not None and legacy.minecraft_verified_at is None and legacy.password_hash.startswith("$2")
        # 新约束只允许未删除账号中一个持有该 UUID：历史未验证账号释放 UUID，由新验证账号独占。
        assert legacy.minecraft_uuid is None
        assert db.scalar(select(func.count()).select_from(User)) == 3
    # 历史账号仍可用原密码登录控制台，但未验证身份不能当玩家使用授权
    legacy_token = login_token(client, "steveartisan")
    denied = client.get("/api/models/mine", headers=bearer(legacy_token))
    assert denied.status_code == 403 and "验证" in denied.json()["detail"]


def test_uuid_preauthorization_backfills_user_id_when_oauth_player_registers(app, client, add_user, ms):
    headers = _admin_headers(client, add_user)
    author_id = add_user("legacy_author", role="author", minecraft_uuid=AUTHOR_UUID)
    author_token = login_token(client, "legacy_author")
    model = upload_model(client, author_token, "预授权模型", b"pre-authorized-model-bytes")
    assert model.status_code == 201
    model_id = model.json()["id"]
    granted = client.post(f"/api/models/{model_id}/authorizations", headers=bearer(author_token), json={"minecraft_uuid": GHOST_UUID})
    assert granted.status_code == 201 and granted.json()["user_id"] is None

    _configure(client, headers)
    ms.profile_name = "GhostPlayer"
    ms.profile_id = GHOST_UUID.replace("-", "")
    _, _, _, state = _start(client)
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200, exchanged.text
    player_id = exchanged.json()["user"]["id"]
    player_token = exchanged.json()["access_token"]
    with app.state.session_factory() as db:
        auth = db.scalar(select(Authorization).where(Authorization.model_id == model_id))
        assert auth.player_uuid == GHOST_UUID and auth.user_id == player_id
    mine = client.get("/api/models/mine", headers=bearer(player_token))
    assert mine.status_code == 200 and [m["id"] for m in mine.json()] == [model_id]
    download = client.get(f"/api/models/{model_id}/download", headers=bearer(player_token))
    assert download.status_code == 200 and download.content == ysm_bytes(b"pre-authorized-model-bytes")


def test_legacy_unverified_account_cannot_read_mine_or_download_even_if_uuid_authorized(app, client, add_user):
    add_user("rootadmin")
    admin_token = login_token(client, "rootadmin")
    add_user("legacy_player", role="player", minecraft_uuid=PLAYER1_UUID, verified=False)
    legacy_token = login_token(client, "legacy_player")
    model = upload_model(client, admin_token, "仅验证玩家可下载", b"controlled-bytes").json()
    granted = client.post(f"/api/models/{model['id']}/authorizations", headers=bearer(admin_token), json={"minecraft_uuid": PLAYER1_UUID}).json()
    assert granted["user_id"] is None  # 只关联已验证账号
    denied_mine = client.get("/api/models/mine", headers=bearer(legacy_token))
    assert denied_mine.status_code == 403 and "Microsoft" in denied_mine.json()["detail"]
    denied_download = client.get(f"/api/models/{model['id']}/download", headers=bearer(legacy_token))
    assert denied_download.status_code == 403 and "授权" in denied_download.json()["detail"]
    # 管理员不受影响
    assert client.get(f"/api/models/{model['id']}/download", headers=bearer(admin_token)).status_code == 200


# ----------------------------- 可选 Client Secret 加密 -----------------------------


def test_optional_client_secret_is_encrypted_masked_never_returned_or_logged(app, client, add_user, ms, caplog):
    caplog.set_level("INFO")
    headers = _admin_headers(client, add_user)
    saved = _configure(client, headers, microsoft_client_secret=TEST_SECRET)
    assert saved["microsoft_has_client_secret"] is True and saved["microsoft_oauth_ready"] is True
    assert TEST_SECRET not in json.dumps(saved)
    got = client.get("/api/admin/settings", headers=headers)
    assert got.status_code == 200 and got.json()["microsoft_has_client_secret"] is True
    assert TEST_SECRET not in got.text and "microsoft_client_secret_encrypted" not in got.text and "microsoft_client_secret\"" not in got.text

    with app.state.session_factory() as db:
        stored = db.get(SystemSetting, "microsoft_client_secret_encrypted").value
        assert stored and stored != TEST_SECRET and TEST_SECRET not in stored
        assert stored.startswith("gAAAA")  # Fernet token
        assert decrypt_secret(app.state.settings.secret_key, stored) == TEST_SECRET
        assert TEST_SECRET not in caplog.text

    # 带 Secret 的令牌交换：仍然使用 PKCE，同时附带解密后的 client_secret
    _, _, params, state = _start(client)
    assert "client_secret" not in params
    response = _callback(client, state)
    assert response.headers["location"] == "/admin/?oauth=success"
    assert ms.form_value("client_secret") == TEST_SECRET
    assert ms.form_value("code_verifier") and ms.form_value("grant_type") == "authorization_code"
    assert client.post("/api/auth/microsoft/exchange").status_code == 200
    assert TEST_SECRET not in caplog.text and all(token not in caplog.text for token in ALL_SENTINELS)

    # 不提交 secret 字段 → 保持原密文不变
    kept = client.put("/api/admin/settings", json={"auto_approve_authors": True}, headers=headers)
    assert kept.status_code == 200 and kept.json()["microsoft_has_client_secret"] is True
    with app.state.session_factory() as db:
        assert db.get(SystemSetting, "microsoft_client_secret_encrypted").value == stored

    # 输入新 Secret → 轮换密文
    new_secret = "rotated-client-secret~" + secrets.token_urlsafe(12)
    rotated = client.put("/api/admin/settings", json={"microsoft_client_secret": new_secret}, headers=headers)
    assert rotated.status_code == 200 and new_secret not in rotated.text and rotated.json()["microsoft_has_client_secret"] is True
    with app.state.session_factory() as db:
        stored_new = db.get(SystemSetting, "microsoft_client_secret_encrypted").value
        assert stored_new != stored and new_secret not in stored_new
        assert decrypt_secret(app.state.settings.secret_key, stored_new) == new_secret

    # 同时提交新 Secret 与清除标记 → 422
    conflict = client.put("/api/admin/settings", json={"microsoft_client_secret": "x", "microsoft_clear_client_secret": True}, headers=headers)
    assert conflict.status_code == 422
    # 显式清除
    cleared = client.put("/api/admin/settings", json={"microsoft_clear_client_secret": True}, headers=headers)
    assert cleared.status_code == 200 and cleared.json()["microsoft_has_client_secret"] is False
    with app.state.session_factory() as db:
        assert db.get(SystemSetting, "microsoft_client_secret_encrypted").value == ""
    assert new_secret not in caplog.text and TEST_SECRET not in caplog.text


def test_undecryptable_client_secret_fails_safely_with_config_error(app, client, add_user, ms, caplog):
    caplog.set_level("INFO")
    headers = _admin_headers(client, add_user)
    _configure(client, headers, microsoft_client_secret=TEST_SECRET)
    with app.state.session_factory() as db:
        row = db.get(SystemSetting, "microsoft_client_secret_encrypted")
        row.value = encrypt_secret("a-different-app-secret-key", TEST_SECRET)
        db.commit()
    _, _, _, state = _start(client)
    response = _callback(client, state)
    assert response.headers["location"] == "/admin/?oauth_error=oauth_config_error"
    assert ms.requests == []  # 解密失败时不向 Microsoft 发送任何令牌请求
    assert TEST_SECRET not in caplog.text


def test_encryption_is_confidential_and_bound_to_app_secret(settings):
    ciphertext = encrypt_secret(settings.secret_key, TEST_SECRET)
    assert ciphertext != TEST_SECRET and TEST_SECRET not in ciphertext
    assert decrypt_secret(settings.secret_key, ciphertext) == TEST_SECRET
    # 同一明文两次加密得到不同密文（Fernet 随机 IV）
    assert encrypt_secret(settings.secret_key, TEST_SECRET) != ciphertext
    from app.services.secret_box import SecretBoxError

    with pytest.raises(SecretBoxError):
        decrypt_secret("another-secret-key", ciphertext)
