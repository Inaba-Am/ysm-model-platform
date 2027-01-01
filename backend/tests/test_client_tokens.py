"""阶段二修订：独立客户端令牌（client_tokens）与 /api/client/* 专用接口回归。

覆盖：明文只返回一次 / 数据库只存哈希、只能管理自己的令牌、撤销与重新生成立即生效、
令牌绑定 UUID 与 X-Minecraft-UUID 强校验、网页 JWT 与客户端令牌严格区分、
授权模型列表只返回当前 UUID 有效授权、受控下载二次校验授权且不泄露外链 / 路径。
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select

from app.models import ClientToken, utcnow
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login_token,
    make_ysm,
    upload_model,
)

ADMIN_UUID = "623e4567-e89b-12d3-a456-426614174005"
TOKEN_PREFIX = "ysm_client_"


def _client_headers(token: str, minecraft_uuid: str = PLAYER1_UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Minecraft-UUID": minecraft_uuid}


def _issue(client, web_jwt: str, label: str | None = None) -> dict:
    payload = {} if label is None else {"label": label}
    response = client.post("/api/auth/client-tokens", headers=bearer(web_jwt), json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _grant(client, author_jwt: str, model_id: int, minecraft_uuid: str) -> dict:
    response = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=bearer(author_jwt),
        json={"minecraft_uuid": minecraft_uuid},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _revoke_auth(client, author_jwt: str, model_id: int, auth_id: int) -> None:
    response = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth_id}?mode=immediate",
        headers=bearer(author_jwt),
        json=confirmation(str(model_id)),
    )
    assert response.status_code == 204, response.text


def test_issue_stores_only_hash_and_plaintext_is_returned_once(app, client, add_user, caplog):
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    jwt = login_token(client, "player1")

    with caplog.at_level("INFO"):
        created = _issue(client, jwt, "我的电脑")
    plain = created["token"]
    assert plain.startswith(TOKEN_PREFIX)
    assert len(plain) > 40
    assert created["label"] == "我的电脑"
    assert created["prefix"] == plain[: len(TOKEN_PREFIX) + 8]
    assert created["minecraft_uuid"] == PLAYER1_UUID
    assert created["status"] == "active" and created["is_active"] is True
    assert created["last_used_at"] is None and created["revoked_at"] is None
    assert plain not in caplog.text, "明文令牌不能写入日志"

    # 数据库只存 SHA-256 哈希，不存明文
    with app.state.session_factory() as db:
        row = db.get(ClientToken, created["id"])
        assert row is not None
        stored_hash = row.token_hash
        assert stored_hash == hashlib.sha256(plain.encode("utf-8")).hexdigest()
        assert stored_hash != plain
        assert stored_hash != created["prefix"]
        assert row.user_id is not None
        assert row.status == "active"
        columns = {c.name for c in ClientToken.__table__.columns}
        assert "token" not in columns and "plain_token" not in columns

    # 列表只返回元数据（标签 / 前缀 / 时间 / 状态），绝不回传明文或哈希
    listing = client.get("/api/auth/client-tokens", headers=bearer(jwt))
    assert listing.status_code == 200
    items = listing.json()
    assert len(items) == 1
    item = items[0]
    assert item["id"] == created["id"]
    assert item["label"] == "我的电脑"
    assert item["prefix"] == created["prefix"]
    assert item["minecraft_uuid"] == PLAYER1_UUID
    assert item["status"] == "active"
    assert "token" not in item and "token_hash" not in item
    assert plain not in listing.text
    assert stored_hash not in listing.text

    # 默认标签
    default_created = _issue(client, jwt)
    assert default_created["label"] == "客户端令牌"
    assert default_created["token"] != plain

    # 标签校验
    too_long = client.post(
        "/api/auth/client-tokens", headers=bearer(jwt), json={"label": "x" * 65}
    )
    assert too_long.status_code == 422
    control = client.post(
        "/api/auth/client-tokens", headers=bearer(jwt), json={"label": "bad\nlabel"}
    )
    assert control.status_code == 422
    extra = client.post(
        "/api/auth/client-tokens", headers=bearer(jwt), json={"label": "ok", "user_id": 1}
    )
    assert extra.status_code == 422

    # 未完成正版验证（没有已验证 UUID）的账号不能生成客户端令牌
    add_user("legacy", role="player", minecraft_uuid=None, verified=False)
    legacy_jwt = login_token(client, "legacy")
    refused = client.post("/api/auth/client-tokens", headers=bearer(legacy_jwt), json={})
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "minecraft_not_verified"
    assert client.get("/api/auth/client-tokens", headers=bearer(legacy_jwt)).json() == []


def test_client_auth_requires_token_and_matching_game_uuid(app, client, add_user):
    user_id = add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    jwt = login_token(client, "player1")
    plain = _issue(client, jwt)["token"]

    # 令牌 + 正确 UUID → 通过；响应只有账号与令牌摘要，不含明文 / 哈希
    ok = client.get("/api/client/me", headers=_client_headers(plain))
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["user"]["id"] == user_id
    assert body["user"]["minecraft_uuid"] == PLAYER1_UUID
    assert body["user"]["minecraft_verified"] is True
    assert body["token"]["minecraft_uuid"] == PLAYER1_UUID
    assert body["token"]["status"] == "active"
    assert plain not in ok.text
    assert ok.headers.get("cache-control") == "no-store"
    with app.state.session_factory() as db:
        row = db.scalar(select(ClientToken).where(ClientToken.user_id == user_id))
        assert row.last_used_at is not None, "校验通过后必须更新 last_used_at"

    # UUID 不匹配 → 403 且不泄露令牌信息
    mismatch = client.get("/api/client/me", headers=_client_headers(plain, PLAYER2_UUID))
    assert mismatch.status_code == 403
    assert mismatch.json()["detail"]["code"] == "client_token_uuid_mismatch"
    assert mismatch.json()["detail"]["message"] == "该令牌属于其他正版账号"
    assert plain not in mismatch.text

    # 缺少 / 非法 X-Minecraft-UUID
    missing = client.get("/api/client/me", headers={"Authorization": f"Bearer {plain}"})
    assert missing.status_code == 401
    assert missing.json()["detail"]["code"] == "minecraft_uuid_required"
    invalid_uuid = client.get("/api/client/me", headers=_client_headers(plain, "not-a-uuid"))
    assert invalid_uuid.status_code == 401
    assert invalid_uuid.json()["detail"]["code"] == "minecraft_uuid_invalid"

    # 无令牌 / 未知令牌 / 网页 JWT 冒充客户端令牌 → 401
    assert client.get("/api/client/me", headers={"X-Minecraft-UUID": PLAYER1_UUID}).status_code == 401
    assert client.get("/api/client/me", headers=_client_headers("ysm_client_unknown0000")).status_code == 401
    web_jwt_as_client = client.get("/api/client/me", headers=_client_headers(jwt))
    assert web_jwt_as_client.status_code == 401
    assert web_jwt_as_client.json()["detail"]["code"] == "client_token_invalid"
    assert jwt not in web_jwt_as_client.text

    # 客户端令牌不能当网页 JWT 用：网页接口保持 JWT-only
    for path in (
        "/api/auth/me",
        "/api/models/mine",
        "/api/models/mine/cards",
        "/api/auth/client-tokens",
        "/api/profile",
    ):
        response = client.get(path, headers=_client_headers(plain))
        assert response.status_code == 401, f"{path} must reject client tokens with 401"

    # 撤销后立即失败（last_used_at 不再更新）
    with app.state.session_factory() as db:
        row = db.scalar(select(ClientToken).where(ClientToken.user_id == user_id))
        used_at = row.last_used_at
    tokens = client.get("/api/auth/client-tokens", headers=bearer(jwt)).json()
    first = next(t for t in tokens if t["prefix"] == plain[: len(TOKEN_PREFIX) + 8])
    revoke_first = client.request("DELETE", f"/api/auth/client-tokens/{first['id']}", headers=bearer(jwt))
    assert revoke_first.status_code == 200
    assert revoke_first.json()["status"] == "revoked" and revoke_first.json()["revoked_at"] is not None
    after = client.get("/api/client/me", headers=_client_headers(plain))
    assert after.status_code == 401
    assert after.json()["detail"]["code"] == "client_token_invalid"
    with app.state.session_factory() as db:
        row = db.scalar(select(ClientToken).where(ClientToken.user_id == user_id, ClientToken.token_hash == hashlib.sha256(plain.encode()).hexdigest()))
        assert row.last_used_at == used_at, "已撤销令牌失败时不应更新 last_used_at"


def test_token_management_ownership_revoke_and_regenerate(client, add_user):
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    add_user("player2", role="player", minecraft_uuid=PLAYER2_UUID, minecraft_name="Player2")
    jwt1 = login_token(client, "player1")
    jwt2 = login_token(client, "player2")

    token_a = _issue(client, jwt1, "玩家1的电脑")
    token_b = _issue(client, jwt2, "玩家2的平板")
    list1 = client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json()
    list2 = client.get("/api/auth/client-tokens", headers=bearer(jwt2)).json()
    assert [t["id"] for t in list1] == [token_a["id"]]
    assert [t["id"] for t in list2] == [token_b["id"]]
    assert token_b["token"] not in str(list1)

    # 只能操作自己的令牌：玩家2 撤销 / 重新生成玩家1 的令牌 → 404，令牌仍然有效
    assert client.request("DELETE", f"/api/auth/client-tokens/{token_a['id']}", headers=bearer(jwt2)).status_code == 404
    assert client.post(f"/api/auth/client-tokens/{token_a['id']}/regenerate", headers=bearer(jwt2)).status_code == 404
    assert client.get("/api/client/me", headers=_client_headers(token_a["token"], PLAYER1_UUID)).status_code == 200

    # 撤销自己的令牌 → 立即失效；重复撤销 / 撤销后重新生成 → 409
    revoke = client.request("DELETE", f"/api/auth/client-tokens/{token_a['id']}", headers=bearer(jwt1))
    assert revoke.status_code == 200
    assert revoke.json()["status"] == "revoked"
    assert "token" not in revoke.json() and "token_hash" not in revoke.json()
    assert client.get("/api/client/me", headers=_client_headers(token_a["token"], PLAYER1_UUID)).status_code == 401
    again = client.request("DELETE", f"/api/auth/client-tokens/{token_a['id']}", headers=bearer(jwt1))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "client_token_revoked"
    regen_revoked = client.post(f"/api/auth/client-tokens/{token_a['id']}/regenerate", headers=bearer(jwt1))
    assert regen_revoked.status_code == 409

    # 重新生成：旧令牌立即失效、新令牌可用、沿用标签并绑定当前已验证 UUID
    token_c = _issue(client, jwt1, "备用设备")
    regenerated = client.post(
        f"/api/auth/client-tokens/{token_c['id']}/regenerate", headers=bearer(jwt1)
    )
    assert regenerated.status_code == 201, regenerated.text
    token_d = regenerated.json()
    assert token_d["token"] != token_c["token"]
    assert token_d["token"].startswith(TOKEN_PREFIX)
    assert token_d["label"] == "备用设备"
    assert token_d["minecraft_uuid"] == PLAYER1_UUID
    assert token_d["status"] == "active" and token_d["is_active"] is True
    assert client.get("/api/client/me", headers=_client_headers(token_c["token"], PLAYER1_UUID)).status_code == 401
    assert client.get("/api/client/me", headers=_client_headers(token_d["token"], PLAYER1_UUID)).status_code == 200

    listing = client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json()
    by_id = {t["id"]: t for t in listing}
    assert by_id[token_c["id"]]["status"] == "revoked"
    assert by_id[token_d["id"]]["status"] == "active"
    assert all("token" not in t and "token_hash" not in t for t in listing)
    assert token_d["token"] not in str(listing)


def test_permanent_delete_own_client_token_requires_confirmation_and_invalidates_immediately(
    app, client, add_user
):
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    add_user("player2", role="player", minecraft_uuid=PLAYER2_UUID, minecraft_name="Player2")
    jwt1 = login_token(client, "player1")
    jwt2 = login_token(client, "player2")

    active = _issue(client, jwt1, "待永久删除的有效令牌")
    revoked = _issue(client, jwt1, "已撤销的历史令牌")
    revoke_resp = client.request("DELETE", f"/api/auth/client-tokens/{revoked['id']}", headers=bearer(jwt1))
    assert revoke_resp.status_code == 200 and revoke_resp.json()["status"] == "revoked"
    active_headers = _client_headers(active["token"], PLAYER1_UUID)
    assert client.get("/api/client/me", headers=active_headers).status_code == 200
    assert client.get("/api/client/me", headers=_client_headers(revoked["token"], PLAYER1_UUID)).status_code == 401

    confirmation_body = {
        "confirm": True,
        "acknowledge_immediate": True,
        "confirm_text": active["label"],
    }

    # 不能删除别人的令牌：即使知道 token_id 并提交正确确认也按不存在处理，令牌仍有效
    other_delete = client.request(
        "DELETE",
        f"/api/auth/client-tokens/{active['id']}/permanent",
        headers=bearer(jwt2),
        json=confirmation_body,
    )
    assert other_delete.status_code == 404
    assert client.get("/api/client/me", headers=active_headers).status_code == 200
    assert active["id"] in [t["id"] for t in client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json()]

    # 二次确认缺失 / 取消 / 文本不匹配 / 未勾选立即删除：均 422 且不删除、不失效
    missing_confirmation = client.request(
        "DELETE", f"/api/auth/client-tokens/{active['id']}/permanent", headers=bearer(jwt1)
    )
    assert missing_confirmation.status_code == 422
    assert missing_confirmation.json()["detail"]["code"] == "confirmation_required"
    cancelled_confirmation = client.request(
        "DELETE",
        f"/api/auth/client-tokens/{active['id']}/permanent",
        headers=bearer(jwt1),
        json={"confirm": False, "acknowledge_immediate": True, "confirm_text": active["label"]},
    )
    assert cancelled_confirmation.status_code == 422
    assert cancelled_confirmation.json()["detail"]["code"] == "confirmation_required"
    wrong_text = client.request(
        "DELETE",
        f"/api/auth/client-tokens/{active['id']}/permanent",
        headers=bearer(jwt1),
        json={"confirm": True, "acknowledge_immediate": True, "confirm_text": "错误名称"},
    )
    assert wrong_text.status_code == 422
    assert wrong_text.json()["detail"]["code"] == "confirmation_text_mismatch"
    no_immediate = client.request(
        "DELETE",
        f"/api/auth/client-tokens/{active['id']}/permanent",
        headers=bearer(jwt1),
        json={"confirm": True, "acknowledge_immediate": False, "confirm_text": active["label"]},
    )
    assert no_immediate.status_code == 422
    assert no_immediate.json()["detail"]["code"] == "confirmation_immediate_required"
    assert client.get("/api/client/me", headers=active_headers).status_code == 200
    assert {t["id"] for t in client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json()} == {
        active["id"],
        revoked["id"],
    }

    # 有效令牌永久删除成功：物理删除、列表消失、旧令牌立即 401
    deleted = client.request(
        "DELETE",
        f"/api/auth/client-tokens/{active['id']}/permanent",
        headers=bearer(jwt1),
        json=confirmation_body,
    )
    assert deleted.status_code == 204 and deleted.content == b""
    after_listing = client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json()
    assert [t["id"] for t in after_listing] == [revoked["id"]]
    assert active["token"] not in str(after_listing)
    invalidated = client.get("/api/client/me", headers=active_headers)
    assert invalidated.status_code == 401
    assert invalidated.json()["detail"]["code"] == "client_token_invalid"
    assert client.get("/api/client/models/mine", headers=active_headers).status_code == 401
    with app.state.session_factory() as db:
        assert db.get(ClientToken, active["id"]) is None
        remaining = db.get(ClientToken, revoked["id"])
        assert remaining is not None and remaining.status == "revoked"

    # 已撤销的令牌同样允许永久删除（用撤销后的标签 / 前缀 / ID 作为确认文本均可）
    deleted_revoked = client.request(
        "DELETE",
        f"/api/auth/client-tokens/{revoked['id']}/permanent",
        headers=bearer(jwt1),
        json={"confirm": True, "acknowledge_immediate": True, "confirm_text": str(revoked["id"])},
    )
    assert deleted_revoked.status_code == 204, deleted_revoked.text
    assert client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json() == []
    with app.state.session_factory() as db:
        assert db.get(ClientToken, revoked["id"]) is None
    # 再次删除同一令牌 / 未登录 → 404 / 401
    assert (
        client.request(
            "DELETE",
            f"/api/auth/client-tokens/{revoked['id']}/permanent",
            headers=bearer(jwt1),
            json={"confirm": True, "acknowledge_immediate": True, "confirm_text": str(revoked["id"])},
        ).status_code
        == 404
    )
    assert (
        client.request(
            "DELETE",
            f"/api/auth/client-tokens/{active['id']}/permanent",
            json=confirmation_body,
        ).status_code
        == 401
    )


def test_client_model_list_only_returns_effective_authorizations_for_uuid(client, add_user):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    add_user("player2", role="player", minecraft_uuid=PLAYER2_UUID, minecraft_name="Player2")
    author_jwt = login_token(client, "author1")
    jwt1 = login_token(client, "player1")
    jwt2 = login_token(client, "player2")

    private_auth = upload_model(client, author_jwt, "私有已授权", b"private-auth", version="v1").json()
    private_unauth = upload_model(client, author_jwt, "私有未授权", b"private-unauth", version="v1").json()
    public_unclaimed = upload_model(
        client, author_jwt, "公开未领取", b"public-unclaimed", is_public=True, version="v1"
    ).json()
    public_claimed = upload_model(
        client, author_jwt, "公开已领取", b"public-claimed", is_public=True, version="v2"
    ).json()
    other_player = upload_model(client, author_jwt, "授权给玩家2", b"other-player", version="v1").json()
    revoked_model = upload_model(client, author_jwt, "已撤销授权", b"revoked", version="v1").json()
    external_url = "https://models.example.invalid/secret-external.ysm"
    url_model = client.post(
        "/api/models",
        headers=bearer(author_jwt),
        json={
            "name": "外链已授权",
            "url": external_url,
            "is_public": False,
            "sha256_hash": "a" * 64,
            "file_size": 4096,
            "version": "v3",
        },
    )
    assert url_model.status_code == 201, url_model.text
    url_model = url_model.json()

    _grant(client, author_jwt, private_auth["id"], PLAYER1_UUID)
    _grant(client, author_jwt, public_claimed["id"], PLAYER1_UUID)
    _grant(client, author_jwt, other_player["id"], PLAYER2_UUID)
    _grant(client, author_jwt, url_model["id"], PLAYER1_UUID)
    revoked_auth = _grant(client, author_jwt, revoked_model["id"], PLAYER1_UUID)
    _revoke_auth(client, author_jwt, revoked_model["id"], revoked_auth["id"])

    token1 = _issue(client, jwt1)["token"]
    response = client.get("/api/client/models/mine", headers=_client_headers(token1))
    assert response.status_code == 200, response.text
    assert response.headers.get("cache-control") == "no-store"
    items = response.json()
    ids = {item["id"] for item in items}
    assert ids == {private_auth["id"], public_claimed["id"], url_model["id"]}, ids
    assert private_unauth["id"] not in ids
    assert public_unclaimed["id"] not in ids
    assert other_player["id"] not in ids
    assert revoked_model["id"] not in ids
    id_order = [item["id"] for item in items]
    assert id_order == sorted(id_order), "列表应按模型 id 升序"

    # 字段契约 + 受控下载地址（外链真实 URL 不出现在列表中）
    for item in items:
        assert set(item) == {
            "id", "name", "version", "source_type", "file_size", "sha256_hash", "download_url", "updated_at"
        }
        assert item["download_url"] == f"http://testserver/api/client/models/{item['id']}/download"
    by_id = {item["id"]: item for item in items}
    assert by_id[url_model["id"]]["source_type"] == "url"
    assert by_id[url_model["id"]]["version"] == "v3"
    assert by_id[public_claimed["id"]]["version"] == "v2"
    assert external_url not in response.text
    assert "secret-external" not in response.text
    assert "/storage/" not in response.text and "local_path" not in response.text
    assert "私有未授权" not in response.text and "授权给玩家2" not in response.text

    # 玩家2 只能看到自己 UUID 的授权
    token2 = _issue(client, jwt2)["token"]
    items2 = client.get("/api/client/models/mine", headers=_client_headers(token2, PLAYER2_UUID)).json()
    assert {item["id"] for item in items2} == {other_player["id"]}

    # 令牌 UUID 不匹配时列表接口同样拒绝
    mismatch = client.get("/api/client/models/mine", headers=_client_headers(token1, PLAYER2_UUID))
    assert mismatch.status_code == 403
    assert mismatch.json()["detail"]["code"] == "client_token_uuid_mismatch"


def test_client_download_enforces_authorization_and_uuid(client, add_user):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    user1_id = add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    add_user("admin1", role="admin", minecraft_uuid=ADMIN_UUID, minecraft_name="Admin1")
    author_jwt = login_token(client, "author1")
    jwt1 = login_token(client, "player1")
    admin_jwt = login_token(client, "admin1")

    payload = make_ysm(b"client-download-payload")
    authorized = upload_model(client, author_jwt, "授权模型", payload, wrap=False).json()
    unauthorized = upload_model(client, author_jwt, "未授权模型", b"nope").json()
    external_url = "https://models.example.invalid/private-external.ysm"
    url_authorized = client.post(
        "/api/models",
        headers=bearer(author_jwt),
        json={
            "name": "外链授权",
            "url": external_url,
            "is_public": False,
            "sha256_hash": "b" * 64,
            "file_size": 2048,
        },
    ).json()
    url_unauthorized = client.post(
        "/api/models",
        headers=bearer(author_jwt),
        json={
            "name": "外链未授权",
            "url": "https://models.example.invalid/unauthorized-secret.ysm",
            "is_public": False,
            "sha256_hash": "c" * 64,
            "file_size": 2048,
        },
    ).json()
    grant1 = _grant(client, author_jwt, authorized["id"], PLAYER1_UUID)
    _grant(client, author_jwt, url_authorized["id"], PLAYER1_UUID)

    token1 = _issue(client, jwt1)["token"]

    # 有授权上传模型 → 200 附件字节
    ok = client.get(f"/api/client/models/{authorized['id']}/download", headers=_client_headers(token1))
    assert ok.status_code == 200, ok.text
    assert ok.content == payload
    assert ok.headers["content-type"] == "application/octet-stream"
    assert "attachment" in ok.headers.get("content-disposition", "")
    assert ok.headers.get("cache-control") == "no-store"

    # 有授权外链模型 → 307 到外链（只有鉴权通过才暴露真实 URL）
    redirect = client.get(
        f"/api/client/models/{url_authorized['id']}/download",
        headers=_client_headers(token1),
        follow_redirects=False,
    )
    assert redirect.status_code == 307
    assert redirect.headers["location"] == external_url

    # 未授权（私有 / 外链）→ 403，不能凭模型 ID 下载，也不泄露外链
    for model in (unauthorized, url_unauthorized):
        denied = client.get(
            f"/api/client/models/{model['id']}/download", headers=_client_headers(token1)
        )
        assert denied.status_code == 403
        assert denied.json()["detail"] == "未获授权下载该模型"
        assert external_url not in denied.text
        assert "unauthorized-secret" not in denied.text
        assert "/storage/" not in denied.text

    assert client.get("/api/client/models/999999/download", headers=_client_headers(token1)).status_code == 404

    # 令牌 UUID 不匹配 / 网页 JWT / 客户端令牌误用网页下载接口 → 拒绝
    mismatch = client.get(
        f"/api/client/models/{authorized['id']}/download", headers=_client_headers(token1, PLAYER2_UUID)
    )
    assert mismatch.status_code == 403 and mismatch.json()["detail"]["code"] == "client_token_uuid_mismatch"
    assert client.get(
        f"/api/client/models/{authorized['id']}/download", headers=_client_headers(author_jwt, AUTHOR_UUID)
    ).status_code == 401
    web_download = client.get(
        f"/api/models/{authorized['id']}/download", headers=_client_headers(token1)
    )
    assert web_download.status_code == 401, "客户端令牌不能调用网页下载接口"

    # 管理员令牌不绕过授权（按令牌绑定 UUID 查询）
    admin_token = _issue(client, admin_jwt)["token"]
    assert client.get(
        "/api/client/models/mine", headers=_client_headers(admin_token, ADMIN_UUID)
    ).json() == []
    assert client.get(
        f"/api/client/models/{authorized['id']}/download", headers=_client_headers(admin_token, ADMIN_UUID)
    ).status_code == 403

    # 先立即撤销授权 → 下载与列表都立即失败
    _revoke_auth(client, author_jwt, authorized["id"], grant1["id"])
    after_revoke = client.get(
        f"/api/client/models/{authorized['id']}/download", headers=_client_headers(token1)
    )
    assert after_revoke.status_code == 403
    ids_after = {item["id"] for item in client.get("/api/client/models/mine", headers=_client_headers(token1)).json()}
    assert authorized["id"] not in ids_after
    assert url_authorized["id"] in ids_after

    # 撤销客户端令牌 → 后续同步 / 下载立即 401
    tokens = client.get("/api/auth/client-tokens", headers=bearer(jwt1)).json()
    revoke = client.request("DELETE", f"/api/auth/client-tokens/{tokens[0]['id']}", headers=bearer(jwt1))
    assert revoke.status_code == 200
    assert client.get(
        f"/api/client/models/{url_authorized['id']}/download", headers=_client_headers(token1)
    ).status_code == 401
    assert client.get("/api/client/models/mine", headers=_client_headers(token1)).status_code == 401


def test_client_token_fails_when_account_disabled_or_deleted(app, client, add_user):
    add_user("admin1", role="admin", verified=False)
    user_id = add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    admin_jwt = login_token(client, "admin1")
    jwt1 = login_token(client, "player1")
    token = _issue(client, jwt1)["token"]
    assert client.get("/api/client/me", headers=_client_headers(token)).status_code == 200

    # 禁用账号 → 403，令牌不能继续使用
    disabled = client.patch(
        f"/api/admin/users/{user_id}", headers=bearer(admin_jwt), json={"status": "disabled"}
    )
    assert disabled.status_code == 200, disabled.text
    refused = client.get("/api/client/me", headers=_client_headers(token))
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "client_account_disabled"
    assert token not in refused.text

    # 启用后恢复；软删除账号后 → 401
    assert client.patch(
        f"/api/admin/users/{user_id}", headers=bearer(admin_jwt), json={"status": "active"}
    ).status_code == 200
    assert client.get("/api/client/me", headers=_client_headers(token)).status_code == 200
    deleted = client.request(
        "DELETE",
        f"/api/admin/users/{user_id}",
        headers=bearer(admin_jwt),
        json={
            "confirm": True,
            "confirm_text": "player1",
            "acknowledge_immediate": True,
        },
    )
    assert deleted.status_code == 204, deleted.text
    after_delete = client.get("/api/client/me", headers=_client_headers(token))
    assert after_delete.status_code == 401


def test_buffered_authorization_revocation_remains_effective_until_expiry(app, client, add_user):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    author_jwt = login_token(client, "author1")
    jwt1 = login_token(client, "player1")
    model = upload_model(client, author_jwt, "缓冲撤销模型", b"buffered").json()
    grant = _grant(client, author_jwt, model["id"], PLAYER1_UUID)
    token = _issue(client, jwt1)["token"]
    assert client.get(f"/api/client/models/{model['id']}/download", headers=_client_headers(token)).status_code == 200

    # 7 天缓冲撤销：缓冲期内客户端仍能列出 / 下载
    buffered = client.request(
        "DELETE",
        f"/api/models/{model['id']}/authorizations/{grant['id']}?mode=buffer",
        headers=bearer(author_jwt),
        json={"confirm": True, "acknowledge_immediate": False},
    )
    assert buffered.status_code == 204, buffered.text
    assert model["id"] in {
        item["id"] for item in client.get("/api/client/models/mine", headers=_client_headers(token)).json()
    }
    assert client.get(f"/api/client/models/{model['id']}/download", headers=_client_headers(token)).status_code == 200

    # 把到期时间调到过去（模拟 7 天到期、清理任务尚未运行）→ 客户端立即失效
    with app.state.session_factory() as db:
        from app.models import Authorization

        row = db.get(Authorization, grant["id"])
        row.revoke_after = utcnow().replace(year=utcnow().year - 1)
        db.commit()
    assert model["id"] not in {
        item["id"] for item in client.get("/api/client/models/mine", headers=_client_headers(token)).json()
    }
    assert client.get(f"/api/client/models/{model['id']}/download", headers=_client_headers(token)).status_code == 403


def test_client_token_openapi_contract(client):
    """OpenAPI 契约：客户端令牌管理接口与 /api/client/* 专用接口都已注册。"""
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/auth/client-tokens",
        "/api/auth/client-tokens/{token_id}",
        "/api/auth/client-tokens/{token_id}/regenerate",
        "/api/auth/client-tokens/{token_id}/permanent",
        "/api/client/me",
        "/api/client/models/mine",
        "/api/client/models/{model_id}/download",
    ):
        assert path in paths, f"missing OpenAPI path {path}"
    # 网页账号管理的 JWT 接口与客户端接口分属不同路径空间
    assert "/api/auth/me" in paths and "/api/models/mine" in paths
