"""阶段三 Phase 3B 后端增量：服务端模组专用 lookup + 受控下载（仅 API Key，按 UUID 有效授权）。

覆盖：旧 /api/users/lookup 契约不回归；私有模型只对已授权 UUID 可见；下载地址不泄露到公开 / 旧接口；
下载二次校验 API Key + 授权 + 可用性；撤销 / 过期 / 删除 / 无授权 / 外链边界；响应哈希与字节一致。
"""

from __future__ import annotations

import hashlib
from datetime import timedelta

from sqlalchemy import select

from app.models import Authorization, Model, utcnow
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
EXTERNAL_URL = "https://models.example.invalid/private-external.ysm"


def _key(client, add_user) -> tuple[dict, dict]:
    add_user("admin1", role="admin", minecraft_uuid=ADMIN_UUID, minecraft_name="Admin1")
    admin_headers = bearer(login_token(client, "admin1"))
    response = client.post("/api/admin/api-keys", headers=admin_headers, json={"name": "stage3b-server"})
    assert response.status_code == 201, response.text
    body = response.json()
    return {"X-API-Key": body["api_key"]}, body


def _grant(client, author_jwt: str, model_id: int, minecraft_uuid: str) -> dict:
    response = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=bearer(author_jwt),
        json={"minecraft_uuid": minecraft_uuid},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _revoke(client, author_jwt: str, model_id: int, auth_id: int, mode: str = "immediate") -> None:
    response = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth_id}?mode={mode}",
        headers=bearer(author_jwt),
        json=confirmation(str(model_id), immediate=(mode == "immediate")),
    )
    assert response.status_code == 204, response.text


def test_server_lookup_requires_api_key_returns_full_metadata_and_old_lookup_stays_minimal(client, add_user):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    add_user("player2", role="player", minecraft_uuid=PLAYER2_UUID, minecraft_name="Player2")
    author_jwt = login_token(client, "author1")
    key_headers, key_body = _key(client, add_user)

    payload = make_ysm(b"stage3b-server-private")
    private = upload_model(client, author_jwt, "私有待同步", payload, wrap=False, version="1.4.2").json()
    public_unclaimed = upload_model(
        client, author_jwt, "公开未授权", b"public-unclaimed", is_public=True, version="9.9"
    ).json()
    other = upload_model(client, author_jwt, "只给玩家2", b"other", version="1.0").json()
    _grant(client, author_jwt, private["id"], PLAYER1_UUID)
    _grant(client, author_jwt, other["id"], PLAYER2_UUID)
    expected_sha = hashlib.sha256(payload).hexdigest()

    # 旧 lookup：精确原契约，不带 version / hash / download_url / requires_api_key
    old = client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers=key_headers)
    assert old.status_code == 200, old.text
    assert old.headers.get("cache-control") != "no-store" or old.json() == {
        "uuid": PLAYER1_UUID,
        "models": [{"id": private["id"], "name": "私有待同步"}],
    }
    assert set(old.json()) == {"uuid", "models"}
    assert set(old.json()["models"][0]) == {"id", "name"}
    assert "download_url" not in old.text and "sha256_hash" not in old.text and "1.4.2" not in old.text

    # 未授权 / 错误 / 禁用 Key 一律 401，且不泄露任何响应字段
    for headers in ({}, {"X-API-Key": "ysm_invalid_key"}, {"X-API-Key": key_body["api_key"] + "x"}):
        denied = client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers=headers)
        assert denied.status_code == 401, denied.text
    assert "download_url" not in denied.text and key_body["api_key"] not in denied.text
    disabled = client.patch(f"/api/admin/api-keys/{key_body['id']}", headers=bearer(login_token(client, "admin1")), json={"enabled": False})
    assert disabled.status_code == 200
    assert client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers=key_headers).status_code == 401
    reenabled = client.patch(f"/api/admin/api-keys/{key_body['id']}", headers=bearer(login_token(client, "admin1")), json={"enabled": True})
    assert reenabled.status_code == 200

    lookup = client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers=key_headers)
    assert lookup.status_code == 200, lookup.text
    assert lookup.headers.get("cache-control") == "no-store"
    body = lookup.json()
    assert set(body) == {"uuid", "models"}
    assert body["uuid"] == PLAYER1_UUID
    assert [m["id"] for m in body["models"]] == [private["id"]]
    item = body["models"][0]
    assert set(item) == {
        "id", "name", "version", "source_type", "file_size", "sha256_hash", "download_url", "requires_api_key"
    }
    assert item["name"] == "私有待同步" and item["version"] == "1.4.2"
    assert item["source_type"] == "upload"
    assert item["file_size"] == len(payload) and item["sha256_hash"] == expected_sha
    assert item["download_url"] == f"/api/server/models/{private['id']}/download?player_uuid={PLAYER1_UUID}"
    assert item["requires_api_key"] is True
    assert "公开未授权" not in lookup.text and "只给玩家2" not in lookup.text
    assert "local_path" not in lookup.text and "storage/" not in lookup.text and "author" not in lookup.text

    # 其他 UUID 的 lookup 只返回各自授权（无授权则为空），不泄露下载地址
    lookup2 = client.get(f"/api/server/lookup/{PLAYER2_UUID}", headers=key_headers).json()
    assert [m["id"] for m in lookup2["models"]] == [other["id"]]
    unassigned = client.get("/api/server/lookup/323e4567-e89b-12d3-a456-426614174099", headers=key_headers).json()
    assert unassigned == {"uuid": "323e4567-e89b-12d3-a456-426614174099", "models": []}
    assert client.get("/api/server/lookup/not-a-uuid", headers=key_headers).status_code == 422


def test_external_url_only_revealed_to_api_key_lookup_for_authorized_uuid(client, add_user):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    add_user("player1", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="Player1")
    author_jwt = login_token(client, "author1")
    key_headers, _ = _key(client, add_user)
    external = client.post(
        "/api/models",
        headers=bearer(author_jwt),
        json={
            "name": "外链私有模型",
            "url": EXTERNAL_URL,
            "is_public": False,
            "sha256_hash": "c" * 64,
            "file_size": 4096,
            "version": "external-v1",
        },
    )
    assert external.status_code == 201, external.text
    model = external.json()
    _grant(client, author_jwt, model["id"], PLAYER1_UUID)

    # 旧 lookup / 市场公开接口 / 未授权 UUID 都拿不到外链或元数据
    old = client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers=key_headers)
    assert old.json() == {"uuid": PLAYER1_UUID, "models": [{"id": model["id"], "name": "外链私有模型"}]}
    assert EXTERNAL_URL not in old.text and "external-v1" not in old.text
    market = client.get("/api/market/models")
    assert market.status_code == 200 and EXTERNAL_URL not in market.text and "外链私有模型" not in market.text
    other = client.get(f"/api/server/lookup/{PLAYER2_UUID}", headers=key_headers)
    assert other.json()["models"] == [] and EXTERNAL_URL not in other.text
    assert client.get(f"/api/server/lookup/{PLAYER1_UUID}").status_code == 401

    server = client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers=key_headers)
    assert server.status_code == 200
    item = server.json()["models"][0]
    assert item["source_type"] == "url"
    assert item["download_url"] == EXTERNAL_URL
    assert item["requires_api_key"] is False
    assert item["version"] == "external-v1" and item["file_size"] == 4096 and item["sha256_hash"] == "c" * 64

    # 受控站内下载端点只服务上传模型；外链返回 409 要求服务端模组直连外链且不带平台 Key
    conflict = client.get(
        f"/api/server/models/{model['id']}/download", params={"player_uuid": PLAYER1_UUID}, headers=key_headers
    )
    assert conflict.status_code == 409
    assert EXTERNAL_URL not in conflict.text


def test_server_download_enforces_key_authorization_and_lifecycle(client, app, add_user, caplog):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    author_jwt = login_token(client, "author1")
    key_headers, key_body = _key(client, add_user)
    payload = make_ysm(b"stage3b-controlled-download" * 20)
    model = upload_model(client, author_jwt, "服务端下载模型", payload, wrap=False, version="2.0").json()
    auth = _grant(client, author_jwt, model["id"], PLAYER1_UUID)
    url = f"/api/server/models/{model['id']}/download"
    params = {"player_uuid": PLAYER1_UUID}

    # 缺少 / 错误 API Key → 401
    assert client.get(url, params=params).status_code == 401
    assert client.get(url, params=params, headers={"X-API-Key": "ysm_wrong"}).status_code == 401

    # 仅知道模型 id 但无有效授权 / UUID 不匹配 → 404（不确认模型是否存在）
    assert client.get(url, params={"player_uuid": PLAYER2_UUID}, headers=key_headers).status_code == 404
    assert client.get("/api/server/models/999999/download", params=params, headers=key_headers).status_code == 404
    assert client.get(url, params={"player_uuid": "bad"}, headers=key_headers).status_code == 422
    assert client.get(url, headers=key_headers).status_code == 422

    with caplog.at_level("DEBUG"):
        ok = client.get(url, params=params, headers=key_headers)
    assert ok.status_code == 200, ok.text
    assert ok.content == payload
    assert ok.headers.get("cache-control") == "no-store"
    assert ok.headers.get("x-content-sha256") == hashlib.sha256(payload).hexdigest()
    assert "local_path" not in ok.text and "storage/" not in ok.text
    assert key_body["api_key"] not in caplog.text

    # 撤销缓冲期内仍有效；到期后立即拒绝；显式恢复授权缓冲可重新可用
    _revoke(client, author_jwt, model["id"], auth["id"], mode="buffer")
    assert client.get(url, params=params, headers=key_headers).status_code == 200
    with app.state.session_factory() as db:
        row = db.get(Authorization, auth["id"])
        row.revoke_after = utcnow() - timedelta(seconds=5)
        db.commit()
    assert client.get(url, params=params, headers=key_headers).status_code == 404
    assert client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers=key_headers).json()["models"] == []

    # 立即撤销后 404
    auth2 = _grant(client, author_jwt, model["id"], PLAYER1_UUID)
    assert client.get(url, params=params, headers=key_headers).status_code == 200
    _revoke(client, author_jwt, model["id"], auth2["id"], mode="immediate")
    assert client.get(url, params=params, headers=key_headers).status_code == 404

    # 管理员下架 taken_down 仍可对有效授权者下载；删除（immediate）后 404
    _grant(client, author_jwt, model["id"], PLAYER1_UUID)
    takedown = client.post(
        f"/api/admin/models/{model['id']}/takedown",
        headers=bearer(login_token(client, "admin1")),
        json={"revoke_authorizations": False, "confirmation": confirmation(str(model["id"]))},
    )
    assert takedown.status_code == 200, takedown.text
    assert client.get(url, params=params, headers=key_headers).status_code == 200
    with app.state.session_factory() as db:
        db_model = db.get(Model, model["id"])
        db_model.status = "deleted"
        db_model.deleted_at = utcnow()
        db.commit()
    assert client.get(url, params=params, headers=key_headers).status_code == 404
    assert client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers=key_headers).json()["models"] == []
    assert key_body["api_key"] not in caplog.text


def test_server_download_missing_local_file_is_404_without_path_leak(client, app, add_user):
    add_user("author1", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="Author1")
    author_jwt = login_token(client, "author1")
    key_headers, _ = _key(client, add_user)
    model = upload_model(client, author_jwt, "丢失文件模型", b"missing-file", version="1.0").json()
    _grant(client, author_jwt, model["id"], PLAYER1_UUID)
    with app.state.session_factory() as db:
        row = db.get(Model, model["id"])
        row.local_path = "models/does-not-exist.ysm"
        db.commit()
    response = client.get(
        f"/api/server/models/{model['id']}/download",
        params={"player_uuid": PLAYER1_UUID},
        headers=key_headers,
    )
    assert response.status_code == 404
    assert "does-not-exist" not in response.text and "storage/" not in response.text
