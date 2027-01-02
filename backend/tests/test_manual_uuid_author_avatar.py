"""阶段一增量：手动 UUID 授权 / 作者玩家功能 / 领取状态 / 正版头像代理。"""

from __future__ import annotations

import httpx
from sqlalchemy import func, select

from app.models import Authorization, User
from app.services.avatars import avatar_provider_urls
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


def _author_headers(client, add_user, username="manual_author", mc_uuid=AUTHOR_UUID):
    add_user(username, role="author", minecraft_uuid=mc_uuid, minecraft_name="ManualAuthorMC")
    return bearer(login_token(client, username))


def _admin_headers(client, add_user, username="manual_admin"):
    add_user(username)
    return bearer(login_token(client, username))


def _player_headers(client, add_user, username="manual_player", uuid=PLAYER1_UUID, verified=True):
    add_user(username, role="player", minecraft_uuid=uuid, verified=verified)
    return bearer(login_token(client, username))


def test_manual_uuid_authorization_normalizes_unregistered_lookup_revoke_and_no_commerce(app, client, add_user):
    author_headers = _author_headers(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    model = upload_model(client, author_token, "手动 UUID 授权模型", b"manual-uuid-model", is_public=False).json()
    model_id = model["id"]
    admin_headers = _admin_headers(client, add_user)
    key = client.post("/api/admin/api-keys", headers=admin_headers, json={"name": "manual-lookup"})
    assert key.status_code == 201
    api_key = key.json()["api_key"]
    lookup_headers = {"X-API-Key": api_key}

    # 标准 36 位 UUID 可不注册平台账号：手动授予成功，来源 manual_uuid，账号未绑定
    grant = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID.replace("-", "").upper()},
    )
    assert grant.status_code == 201, grant.text
    auth = grant.json()
    auth_id = auth["id"]
    assert auth["model_id"] == model_id
    assert auth["player_uuid"] == GHOST_UUID  # 兼容无连字符 / 大写输入并自动规范化
    assert auth["source"] == "manual_uuid"
    assert auth["is_linked_user"] is False and auth["user_id"] is None
    assert auth["status"] == "active" and auth["created_at"]
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.minecraft_uuid == GHOST_UUID)) == 0
    lookup = client.get(f"/api/users/lookup/{GHOST_UUID}", headers=lookup_headers)
    assert lookup.status_code == 200
    assert [m["id"] for m in lookup.json()["models"]] == [model_id]

    # 重复授权同一 UUID（等价写法）幂等成功，不新增记录、不重复通知
    duplicate = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == auth_id
    assert duplicate.json()["status"] == "active"
    with app.state.session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(Authorization)
            .where(Authorization.model_id == model_id, Authorization.player_uuid == GHOST_UUID)
        ) == 1

    # 非法 UUID 被拒绝
    for bad in ("not-a-uuid", "12345678-1234-1234-1234-12345678901", "zzzzzzzz-zzzz-zzzz-zzzz-zzzzzzzzzzzz"):
        response = client.post(
            f"/api/models/{model_id}/authorizations",
            headers=author_headers,
            json={"minecraft_uuid": bad},
        )
        assert response.status_code == 422, (bad, response.status_code)

    # 已注册的已验证玩家 UUID 手动授权：来源 manual_uuid，显示已绑定平台账号
    registered_player_id = add_user("manual_registered_player", role="player", minecraft_uuid=PLAYER1_UUID)
    linked = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID.replace("-", "")},
    )
    assert linked.status_code == 201
    linked_body = linked.json()
    assert linked_body["player_uuid"] == PLAYER1_UUID
    assert linked_body["source"] == "manual_uuid"
    assert linked_body["is_linked_user"] is True and linked_body["user_id"] == registered_player_id

    listed = client.get(f"/api/models/{model_id}/authorizations", headers=author_headers)
    assert listed.status_code == 200
    rows = {row["player_uuid"]: row for row in listed.json()}
    assert rows[GHOST_UUID]["source"] == "manual_uuid" and rows[GHOST_UUID]["is_linked_user"] is False
    assert rows[PLAYER1_UUID]["source"] == "manual_uuid" and rows[PLAYER1_UUID]["is_linked_user"] is True

    # 取消授权沿用现有二次确认 / 立即撤销 / 缓冲 / 取消缓冲逻辑
    revoked = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth_id}?mode=immediate",
        headers=author_headers,
        json=confirmation(),
    )
    assert revoked.status_code == 204
    assert client.get(f"/api/users/lookup/{GHOST_UUID}", headers=lookup_headers).json()["models"] == []
    # 撤销后再次手动授权：复用同一行并恢复 active 与来源
    regranted = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert regranted.status_code == 201
    assert regranted.json()["id"] == auth_id and regranted.json()["status"] == "active"
    assert regranted.json()["source"] == "manual_uuid"
    assert [m["id"] for m in client.get(f"/api/users/lookup/{GHOST_UUID}", headers=lookup_headers).json()["models"]] == [model_id]
    buffered = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth_id}?mode=buffer",
        headers=author_headers,
        json=confirmation(),
    )
    assert buffered.status_code == 204
    pending = {row["player_uuid"]: row for row in client.get(f"/api/models/{model_id}/authorizations", headers=author_headers).json()}
    assert pending[GHOST_UUID]["status"] == "pending_revoke"
    assert client.get(f"/api/users/lookup/{GHOST_UUID}", headers=lookup_headers).json()["models"][0]["id"] == model_id
    cancelled = client.post(
        f"/api/models/{model_id}/authorizations/{auth_id}/cancel-revoke", headers=author_headers
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "active"
    assert pending[GHOST_UUID]["source"] == "manual_uuid"

    # 不出现任何购买 / 订单 / 支付接口
    paths = client.get("/openapi.json").json()["paths"]
    for path in paths:
        lowered = path.lower()
        assert not any(word in lowered for word in ("order", "payment", "purchase", "checkout", "price", "shop", "billing"))


def test_author_role_has_full_player_capabilities_but_player_cannot_use_author_api(app, client, add_user):
    author_headers = _author_headers(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    model = upload_model(client, author_token, "作者也可领取的公开模型", b"author-player", is_public=True).json()

    assert client.get("/api/models/mine", headers=author_headers).json() == []
    claimed = client.post(f"/api/market/models/{model['id']}/claim", headers=author_headers)
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["already_authorized"] is False
    mine = client.get("/api/models/mine", headers=author_headers)
    assert mine.status_code == 200 and [m["id"] for m in mine.json()] == [model["id"]]
    cards = client.get("/api/models/mine/cards", headers=author_headers)
    assert cards.status_code == 200 and [m["id"] for m in cards.json()] == [model["id"]]
    # 作者重复领取仍幂等，不重复插入授权
    again = client.post(f"/api/market/models/{model['id']}/claim", headers=author_headers)
    assert again.status_code == 200 and again.json()["already_authorized"] is True
    with app.state.session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(Authorization)
            .where(Authorization.model_id == model["id"], Authorization.player_uuid == AUTHOR_UUID)
        ) == 1

    player_headers = _player_headers(client, add_user)
    assert client.get("/api/models", headers=player_headers).status_code == 403
    assert client.post(
        "/api/models",
        headers=player_headers,
        json={"name": "玩家不能登记", "url": "https://example.com/x.ysm", "sha256_hash": "a" * 64, "file_size": 1, "is_public": False},
    ).status_code == 403
    assert client.get(f"/api/models/{model['id']}/authorizations", headers=player_headers).status_code == 403


def test_market_is_authorized_tracks_current_verified_uuid_and_duplicate_claim_is_idempotent(app, client, add_user):
    author_headers = _author_headers(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    public = upload_model(client, author_token, "领取状态模型", b"claim-state", is_public=True).json()
    model_id = public["id"]
    first_headers = _player_headers(client, add_user, "state_player_one", PLAYER1_UUID)
    second_headers = _player_headers(client, add_user, "state_player_two", PLAYER2_UUID)
    unverified_headers = _player_headers(client, add_user, "state_player_unverified", "77777777-7777-4777-8777-777777777777", verified=False)

    def detail(headers=None):
        return client.get(f"/api/market/models/{model_id}", headers=headers).json() if headers else client.get(f"/api/market/models/{model_id}").json()

    def listing(headers=None):
        data = client.get("/api/market/models?page_size=50", headers=headers).json() if headers else client.get("/api/market/models?page_size=50").json()
        return next(item for item in data["items"] if item["id"] == model_id)

    assert detail()["is_authorized"] is False
    assert listing()["is_authorized"] is False
    assert detail(first_headers)["is_authorized"] is False
    assert listing(first_headers)["is_authorized"] is False
    assert detail(second_headers)["is_authorized"] is False
    assert detail(unverified_headers)["is_authorized"] is False

    claimed = client.post(f"/api/market/models/{model_id}/claim", headers=first_headers)
    assert claimed.status_code == 200 and claimed.json()["already_authorized"] is False
    auth_id = claimed.json()["authorization"]["id"]
    assert claimed.json()["authorization"]["source"] == "self_claim"
    # is_authorized 随 JWT 变化，市场列表 / 详情禁止缓存跨用户复用
    assert client.get(f"/api/market/models/{model_id}", headers=first_headers).headers["cache-control"] == "no-store"
    assert client.get("/api/market/models?page_size=50", headers=first_headers).headers["cache-control"] == "no-store"
    assert detail(first_headers)["is_authorized"] is True
    assert listing(first_headers)["is_authorized"] is True
    assert detail(second_headers)["is_authorized"] is False
    assert detail(unverified_headers)["is_authorized"] is False

    # 重复领取：200 + already_authorized=true（明确“已授权”），不插入新行
    again = client.post(f"/api/market/models/{model_id}/claim", headers=first_headers)
    assert again.status_code == 200 and again.json()["already_authorized"] is True
    assert again.json()["authorization"]["id"] == auth_id
    with app.state.session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(Authorization)
            .where(Authorization.model_id == model_id, Authorization.player_uuid == PLAYER1_UUID)
        ) == 1

    # pending_revoke 在缓冲期内仍视为已授权：按钮保持已领取，claim 不重置撤销计划
    buffered = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth_id}?mode=buffer",
        headers=author_headers,
        json=confirmation(),
    )
    assert buffered.status_code == 204
    assert detail(first_headers)["is_authorized"] is True
    still = client.post(f"/api/market/models/{model_id}/claim", headers=first_headers)
    assert still.status_code == 200 and still.json()["already_authorized"] is True
    assert still.json()["authorization"]["status"] == "pending_revoke"
    with app.state.session_factory() as db:
        row = db.get(Authorization, auth_id)
        assert row.status == "pending_revoke" and row.source == "self_claim"

    # 手动 UUID 授权同样令已注册玩家在公开市场显示 is_authorized=true
    second = upload_model(client, author_token, "手动授权后已领取模型", b"manual-claimed", is_public=True).json()
    linked_player_id = add_user("state_player_three", role="player", minecraft_uuid="88888888-8888-4888-8888-888888888888")
    third_headers = bearer(login_token(client, "state_player_three"))
    granted = client.post(
        f"/api/models/{second['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": "88888888-8888-4888-8888-888888888888"},
    )
    assert granted.status_code == 201 and granted.json()["source"] == "manual_uuid"
    assert granted.json()["is_linked_user"] is True and granted.json()["user_id"] == linked_player_id
    assert client.get(f"/api/market/models/{second['id']}", headers=third_headers).json()["is_authorized"] is True
    again_manual = client.post(f"/api/market/models/{second['id']}/claim", headers=third_headers)
    assert again_manual.status_code == 200 and again_manual.json()["already_authorized"] is True
    with app.state.session_factory() as db:
        assert db.scalar(select(Authorization.source).where(Authorization.id == granted.json()["id"])) == "manual_uuid"


def test_avatar_templates_build_expected_urls(settings):
    primary, fallback = avatar_provider_urls(settings, PLAYER1_UUID)
    assert primary == f"https://minotar.net/helm/{PLAYER1_UUID}/64.png"
    assert fallback == f"https://crafatar.com/avatars/{PLAYER1_UUID}?size=64&overlay"
    custom = settings.model_copy(
        update={
            "avatar_primary_url_template": "https://avatar.example.test/primary/{uuid}.png",
            "avatar_fallback_url_template": "https://avatar.example.test/fallback/{uuid}?size=64",
        }
    )
    custom_primary, custom_fallback = avatar_provider_urls(custom, PLAYER2_UUID)
    assert custom_primary == f"https://avatar.example.test/primary/{PLAYER2_UUID}.png"
    assert custom_fallback == f"https://avatar.example.test/fallback/{PLAYER2_UUID}?size=64"


def test_avatar_proxy_fallback_cache_failure_placeholder_and_api_fields(app, client, add_user):
    verified_id = add_user("avatar_verified", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="AvatarOne")
    second_id = add_user("avatar_second", role="player", minecraft_uuid=PLAYER2_UUID, minecraft_name="AvatarTwo")
    unverified_id = add_user("avatar_unverified", role="player", minecraft_uuid=None)
    calls: list[str] = []
    mode = {"second_fail": False}
    image_bytes = b"\x89PNG\r\n\x1a\n" + b"mock-avatar"

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "minotar" in request.url.host:
            return httpx.Response(503, text="primary unavailable")
        if "crafatar" in request.url.host and not mode["second_fail"]:
            return httpx.Response(200, content=image_bytes, headers={"content-type": "image/png"})
        return httpx.Response(503, text="fallback unavailable")

    app.state.avatar_cache.clear()
    app.state.avatar_http_transport = httpx.MockTransport(handler)
    primary, fallback = avatar_provider_urls(app.state.settings, PLAYER1_UUID)
    first = client.get(f"/api/avatars/{verified_id}")
    assert first.status_code == 200 and first.content == image_bytes
    assert first.headers["content-type"].startswith("image/png")
    assert calls == [primary, fallback]
    second = client.get(f"/api/avatars/{verified_id}")
    assert second.status_code == 200 and second.content == image_bytes
    assert calls == [primary, fallback]  # 成功结果短时缓存，不重复请求第三方

    # 主 / 回退都不可用：返回 404（页面不报错，前端回退字母占位），失败结果短时缓存
    mode["second_fail"] = True
    second_primary, second_fallback = avatar_provider_urls(app.state.settings, PLAYER2_UUID)
    before = len(calls)
    failed = client.get(f"/api/avatars/{second_id}")
    assert failed.status_code == 404
    assert calls[before:] == [second_primary, second_fallback]
    before2 = len(calls)
    assert client.get(f"/api/avatars/{second_id}").status_code == 404
    assert len(calls) == before2

    # 未验证 / 不存在用户不请求外部头像服务
    before3 = len(calls)
    assert client.get(f"/api/avatars/{unverified_id}").status_code == 404
    assert client.get("/api/avatars/999999").status_code == 404
    assert len(calls) == before3

    # API 返回头像代理 URL（不含完整 UUID），用户 / 管理员 / 市场 / 作者公开资料字段齐全
    author_id = add_user("avatar_author", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="AvatarAuthor")
    author_headers = bearer(login_token(client, "avatar_author"))
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    model = upload_model(client, author_token, "头像展示模型", b"avatar-model", is_public=True).json()
    admin_headers = _admin_headers(client, add_user, "avatar_admin")
    assert client.get("/api/profile", headers=author_headers).json()["avatar_url"] == f"/api/avatars/{author_id}"
    assert client.get("/api/auth/me", headers=author_headers).json()["avatar_url"] == f"/api/avatars/{author_id}"
    detail = client.get(f"/api/market/models/{model['id']}").json()
    assert detail["author_avatar_url"] == f"/api/avatars/{author_id}"
    public_author = client.get(f"/api/authors/{author_id}")
    assert public_author.status_code == 200
    assert public_author.json()["avatar_url"] == f"/api/avatars/{author_id}"
    assert AUTHOR_UUID not in public_author.text
    users = client.get("/api/admin/users", headers=admin_headers).json()
    assert next(u for u in users if u["id"] == author_id)["avatar_url"] == f"/api/avatars/{author_id}"
    # 未验证账号没有头像 URL（前端字母占位）
    assert client.get("/api/profile", headers=bearer(login_token(client, "avatar_unverified"))).json()["avatar_url"] is None
