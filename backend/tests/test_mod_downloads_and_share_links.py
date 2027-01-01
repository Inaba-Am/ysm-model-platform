"""GitHub Releases 模组下载 + 模型分享 / 自动授权领取链接增量测试。"""

from __future__ import annotations

import json

import httpx
from sqlalchemy import select

from app.models import Authorization, ModelShareLink, OAuthState
from app.routers.microsoft_oauth import _safe_return_to
from app.services import mod_releases
from app.services.share_links import reset_claim_rate_limit
from support import (
    AUTHOR_UUID,
    GHOST_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
)

AUTHOR2_UUID = "823e4567-e89b-12d3-a456-426614174007"


def _author(client, add_user, username: str, uuid: str, name: str) -> str:
    add_user(username, role="author", minecraft_uuid=uuid, minecraft_name=name)
    return login_token(client, username)


def _player(client, add_user, username: str, uuid: str, name: str, verified: bool = True) -> str:
    add_user(username, role="player", minecraft_uuid=uuid, minecraft_name=name, verified=verified)
    return login_token(client, username)


def test_github_release_downloads_mapping_cache_and_missing_fallback(app, client):
    mod_releases.clear_release_cache()
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"url": str(request.url), "auth": request.headers.get("authorization")})
        if len(calls) == 1:
            return httpx.Response(
                200,
                json={
                    "tag_name": "v0.3.0",
                    "updated_at": "2027-01-02T03:04:05Z",
                    "html_url": "https://github.com/Inaba-Am/ysm-model-platform/releases/tag/v0.3.0",
                    "assets": [
                        {"name": "ysm-client-0.2.0.jar", "browser_download_url": "https://github.com/Inaba-Am/ysm-model-platform/releases/download/v0.3.0/ysm-client-0.2.0.jar"},
                        {"name": "ysm-platform-server-mod-0.3.0.jar", "browser_download_url": "https://github.com/Inaba-Am/ysm-model-platform/releases/download/v0.3.0/ysm-platform-server-mod-0.3.0.jar"},
                        {"name": "ysm-client-0.2.0-sources.jar", "browser_download_url": "https://example.invalid/sources.jar"},
                        {"name": "ysm-client-0.2.0-javadoc.jar", "browser_download_url": "https://example.invalid/javadoc.jar"},
                    ],
                },
            )
        if len(calls) == 2:
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(200, json={"tag_name": "v0.3.1", "updated_at": "2027-01-03T00:00:00Z", "html_url": "https://github.com/Inaba-Am/ysm-model-platform/releases/tag/v0.3.1", "assets": [{"name": "ysm-client-0.2.1.jar", "browser_download_url": "https://example.invalid/client.jar"}]})

    app.state.github_http_transport = httpx.MockTransport(handler)
    app.state.settings.github_token = "unit-test-github-token"
    resp = client.get("/api/mods/latest")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["available"] is True
    assert data["client_url"].endswith("/ysm-client-0.2.0.jar")
    assert data["server_url"].endswith("/ysm-platform-server-mod-0.3.0.jar")
    assert data["version"] == "v0.3.0"
    assert data["updated_at"] == "2027-01-02T03:04:05Z"
    assert data["release_url"].endswith("/releases/tag/v0.3.0")
    assert data["releases_url"] == "https://github.com/Inaba-Am/ysm-model-platform/releases"
    assert len(calls) == 1
    assert calls[0]["auth"] == "Bearer unit-test-github-token"
    assert "unit-test-github-token" not in resp.text

    # 第二次请求命中短时缓存，不再访问 GitHub
    cached = client.get("/api/mods/latest")
    assert cached.status_code == 200 and cached.json()["client_url"] == data["client_url"]
    assert len(calls) == 1

    # 清理缓存后：404 / 资产不全都优雅降级 available=false 并给 Releases 页面
    mod_releases.clear_release_cache()
    missing = client.get("/api/mods/latest")
    assert missing.status_code == 200
    missing_data = missing.json()
    assert missing_data["available"] is False and missing_data["client_url"] is None and missing_data["server_url"] is None
    assert missing_data["releases_url"].endswith("/releases")
    assert missing_data["message"]
    assert len(calls) == 2

    mod_releases.clear_release_cache()
    incomplete = client.get("/api/mods/latest")
    assert incomplete.status_code == 200
    assert incomplete.json()["available"] is False
    assert "缺少" in incomplete.json()["message"]
    mod_releases.clear_release_cache()
    app.state.github_http_transport = None
    app.state.settings.github_token = ""


def test_share_link_management_claim_flow_privacy_reset_and_toggle(app, client, add_user):
    reset_claim_rate_limit()
    author1_jwt = _author(client, add_user, "share_author_one", AUTHOR_UUID, "ShareAuthorOne")
    author2_jwt = _author(client, add_user, "share_author_two", AUTHOR2_UUID, "ShareAuthorTwo")
    add_user("share_admin", role="admin")
    admin_jwt = login_token(client, "share_admin")
    player_jwt = _player(client, add_user, "share_player", PLAYER1_UUID, "SharePlayer")
    _player(client, add_user, "share_player2", PLAYER2_UUID, "SharePlayer2")
    _player(client, add_user, "share_legacy", GHOST_UUID, "ShareLegacy", verified=False)
    legacy_jwt = login_token(client, "share_legacy")

    model = upload_model(client, author1_jwt, "私有分享模型", b"share-link-private-content", version="1.4.2", description="分享链接描述").json()
    model_id = model["id"]
    assert model["is_public"] is False

    # 配置 PUBLIC_BASE_URL（后台可写，同时接受大写别名）
    bad_base = client.put("/api/admin/settings", headers=bearer(admin_jwt), json={"PUBLIC_BASE_URL": "javascript:alert(1)"})
    assert bad_base.status_code == 422
    no_base = client.get(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt))
    assert no_base.status_code == 200
    assert no_base.json()["exists"] is False and no_base.json()["public_base_url_configured"] is False
    denied_no_base = client.post(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt))
    assert denied_no_base.status_code == 409
    assert denied_no_base.json()["detail"]["code"] == "public_base_url_not_configured"

    saved_base = client.put("/api/admin/settings", headers=bearer(admin_jwt), json={"PUBLIC_BASE_URL": "https://ysmmodelplatform.cn/"})
    assert saved_base.status_code == 200, saved_base.text
    assert saved_base.json()["public_base_url"] == "https://ysmmodelplatform.cn"
    assert saved_base.json()["PUBLIC_BASE_URL"] == "https://ysmmodelplatform.cn"

    # 非作者不能管理他人模型的分享链接（GET / POST / regenerate / PATCH 全部 403）
    assert client.get(f"/api/models/{model_id}/share-link", headers=bearer(author2_jwt)).status_code == 403
    assert client.post(f"/api/models/{model_id}/share-link", headers=bearer(author2_jwt)).status_code == 403
    assert client.post(f"/api/models/{model_id}/share-link/regenerate", headers=bearer(author2_jwt), json=confirmation("私有分享模型")).status_code == 403
    assert client.patch(f"/api/models/{model_id}/share-link", headers=bearer(author2_jwt), json={"enabled": False}).status_code == 403
    assert client.get(f"/api/models/{model_id}/share-link", headers=bearer(admin_jwt)).status_code == 200

    created = client.post(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt))
    assert created.status_code == 201, created.text
    link = created.json()
    assert link["exists"] is True and link["enabled"] is True and link["claim_count"] == 0
    assert link["share_url"].startswith("https://ysmmodelplatform.cn/claim/")
    assert link["public_base_url_configured"] is True and link["token_prefix"]
    token = link["share_url"].rsplit("/", 1)[1]
    assert len(token) >= 32
    # 重复创建返回明确提示；管理界面使用重新生成
    again_create = client.post(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt))
    assert again_create.status_code == 409 and again_create.json()["detail"]["code"] == "share_link_exists"

    # 未登录可读取公开安全预览（不含下载地址 / 路径 / SHA / 本地存储字段）；未登录 POST 领取 401
    preview = client.get(f"/api/share/{token}")
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    assert preview_body["name"] == "私有分享模型" and preview_body["version"] == "1.4.2"
    assert preview_body["description"] == "分享链接描述"
    assert preview_body["cover_url"] == "/admin/cover-placeholder.svg"
    for sensitive in ("download_url", "local_path", "sha256_hash", "cover_image_path", "file_size", "is_public"):
        assert sensitive not in preview_body
    assert client.get(f"/api/claim/{token}/info").status_code == 200
    assert client.post(f"/api/claim/{token}").status_code == 401
    assert client.get("/api/share/not-a-valid-share-token-000000").status_code == 404
    assert client.get("/api/share/not-a-valid-share-token-000000").json()["detail"]["message"] == "链接已失效"

    # 未验证正版 UUID 的账号不能领取；不会增加 claim_count
    unverified = client.post(f"/api/claim/{token}", headers=bearer(legacy_jwt))
    assert unverified.status_code == 403 and unverified.json()["detail"]["code"] == "minecraft_not_verified"
    assert client.get(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt)).json()["claim_count"] == 0

    # 已验证玩家领取非公开模型成功（POST 写库）；响应不含下载地址/路径/SHA；幂等不重复计数
    claimed = client.post(f"/api/claim/{token}", headers=bearer(player_jwt))
    assert claimed.status_code == 200, claimed.text
    result = claimed.json()
    assert result["already_authorized"] is False
    assert "已获得模型「私有分享模型」授权" in result["message"]
    for sensitive in ("download_url", "local_path", "sha256_hash", "cover_image_path"):
        assert sensitive not in result
    with app.state.session_factory() as db:
        auth = db.scalar(select(Authorization).where(Authorization.model_id == model_id, Authorization.player_uuid == PLAYER1_UUID))
        assert auth is not None and auth.status == "active" and auth.source == "share_link" and auth.user_id is not None
        link_row = db.scalar(select(ModelShareLink).where(ModelShareLink.model_id == model_id, ModelShareLink.revoked_at.is_(None)))
        assert link_row is not None and link_row.claim_count == 1
        assert link_row.token_hash != token
    again = client.post(f"/api/claim/{token}", headers=bearer(player_jwt))
    assert again.status_code == 200
    assert again.json()["already_authorized"] is True and "已拥有模型「私有分享模型」授权" in again.json()["message"]
    assert client.get(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt)).json()["claim_count"] == 1
    # 领取后可凭有效授权访问私有模型下载
    assert client.get(f"/api/models/{model_id}/download", headers=bearer(player_jwt)).status_code == 200
    # 第二玩家领取 claim_count 递增
    player2_jwt = login_token(client, "share_player2")
    second = client.post(f"/api/claim/{token}", headers=bearer(player2_jwt))
    assert second.status_code == 200 and second.json()["already_authorized"] is False
    assert client.get(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt)).json()["claim_count"] == 2

    # 禁用 / 启用：禁用后预览与领取都失效；启用后恢复
    disabled = client.patch(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt), json={"enabled": False})
    assert disabled.status_code == 200 and disabled.json()["enabled"] is False
    assert client.get(f"/api/share/{token}").status_code == 404
    assert client.post(f"/api/claim/{token}", headers=bearer(player_jwt)).status_code == 404
    enabled = client.patch(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt), json={"enabled": True})
    assert enabled.status_code == 200 and enabled.json()["enabled"] is True
    assert client.get(f"/api/share/{token}").status_code == 200

    # 重新生成：缺少强确认 422 旧链接仍有效；确认后旧链接立即失效，新链接可用且计数从 0 开始
    no_confirm = client.post(f"/api/models/{model_id}/share-link/regenerate", headers=bearer(author1_jwt))
    assert no_confirm.status_code == 422
    assert client.get(f"/api/share/{token}").status_code == 200
    regenerated = client.post(
        f"/api/models/{model_id}/share-link/regenerate",
        headers=bearer(author1_jwt),
        json=confirmation("私有分享模型"),
    )
    assert regenerated.status_code == 200, regenerated.text
    new_link = regenerated.json()
    new_token = new_link["share_url"].rsplit("/", 1)[1]
    assert new_token != token and new_link["enabled"] is True and new_link["claim_count"] == 0
    assert client.get(f"/api/share/{token}").status_code == 404
    assert client.post(f"/api/claim/{token}", headers=bearer(player_jwt)).status_code == 404
    assert client.get(f"/api/share/{new_token}").status_code == 200
    with app.state.session_factory() as db:
        old_row = db.scalar(select(ModelShareLink).where(ModelShareLink.model_id == model_id).order_by(ModelShareLink.id.asc()))
        assert old_row is not None and old_row.revoked_at is not None and old_row.enabled is False
        active_rows = db.scalars(select(ModelShareLink).where(ModelShareLink.model_id == model_id, ModelShareLink.revoked_at.is_(None))).all()
        assert len(active_rows) == 1

    # 清空 PUBLIC_BASE_URL：作者端无法生成 / 重置，已有链接 share_url 为空且提示配置
    cleared = client.put("/api/admin/settings", headers=bearer(admin_jwt), json={"PUBLIC_BASE_URL": ""})
    assert cleared.status_code == 200 and cleared.json()["public_base_url"] == ""
    unavailable = client.get(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt))
    assert unavailable.status_code == 200
    assert unavailable.json()["public_base_url_configured"] is False
    assert unavailable.json()["share_url"] is None
    assert "尚未配置公网基础地址" in unavailable.json()["message"]
    assert client.post(f"/api/models/{model_id}/share-link", headers=bearer(author1_jwt)).status_code == 409
    reset_claim_rate_limit()


def test_oauth_login_return_to_sanitization_and_state(app, client, add_user):
    assert _safe_return_to("/claim/abcdefghijklmnopqrstuvwxyz0123456789_-") == "/claim/abcdefghijklmnopqrstuvwxyz0123456789_-"
    assert _safe_return_to("/claim/abcdefghijklmnopqrstuvwxyz0123456789_-/") == "/claim/abcdefghijklmnopqrstuvwxyz0123456789_-"
    for bad in (None, "", "https://evil.example/claim/x", "//evil.example/claim/x", "/admin/", "/claim/short", "/claim/abcdefghijklmnopqrstuvwxyz0123456789?x=1"):
        assert _safe_return_to(bad) is None
    token = "abcdefghijklmnopqrstuvwxyz0123456789_-"
    add_user("oauth_admin", role="admin")
    admin_jwt = login_token(client, "oauth_admin")
    configured = client.put(
        "/api/admin/settings",
        headers=bearer(admin_jwt),
        json={
            "microsoft_oauth_enabled": True,
            "microsoft_client_id": "11111111-2222-3333-4444-555555555555",
            "microsoft_tenant_id": "consumers",
            "microsoft_redirect_uri": "http://localhost:8000/api/auth/microsoft/callback",
        },
    )
    assert configured.status_code == 200, configured.text
    started = client.get(f"/api/auth/microsoft/login?role=player&return_to=/claim/{token}", follow_redirects=False)
    assert started.status_code == 302
    assert started.headers["location"].startswith("https://login.microsoftonline.com/")
    with app.state.session_factory() as db:
        state = db.scalar(select(OAuthState).order_by(OAuthState.expires_at.desc()))
        assert state is not None and state.return_to == f"/claim/{token}"
    # 非法 return_to 不写入 / 不会造成开放重定向，回调默认仍回 /admin/
    bad_login = client.get("/api/auth/microsoft/login?role=player&return_to=https://evil.example/", follow_redirects=False)
    assert bad_login.status_code == 302
    with app.state.session_factory() as db:
        states = db.scalars(select(OAuthState).order_by(OAuthState.expires_at.desc())).all()
        assert states[0].return_to is None


def test_mod_downloads_and_share_links_frontend_contract(client):
    html = client.get("/admin/").text
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text
    assert html.count("data-mod-downloads") >= 3  # 登录页 + 公开页页脚 + 侧边栏（所有角色共用）
    assert 'class="sidebar-mod-downloads" data-mod-downloads' in html
    assert 'id="share-link-panel"' in html
    for marker in (
        "function renderModDownloads",
        "async function loadModDownloads",
        "/api/mods/latest",
        "客户端模组",
        "服务端模组",
        "暂无可用构建",
        "前往 GitHub Releases",
        "function claimTokenFromPath",
        "async function showClaimPage",
        "async function redirectClaimToOAuth",
        "return_to=",
        "/api/claim/",
        "已获得模型",
        "已拥有模型",
        "链接已失效",
        "function renderShareLinkPanel",
        "data-share-action",
        "share-link-panel",
        "handleGenerateShareLink",
        "handleRegenerateShareLink",
        "handleToggleShareLink",
        "setting-public-base-url",
        "save-public-base-url",
        "PUBLIC_BASE_URL",
        "管理员尚未配置公网基础地址，请联系管理员处理",
        "重新生成分享链接，旧链接立即失效",
    ):
        assert marker in js, marker
    assert ".sidebar-mod-downloads" in css and ".mod-download-btn" in css and ".share-link-card" in css and ".claim-card" in css
    # 领取页必须通过登录后的 POST 写库，而不是 GET 领取
    assert 'api(`/api/claim/${encodeURIComponent(token)}`, { method: "POST" })' in js
    assert "/api/auth/microsoft/status" in js
