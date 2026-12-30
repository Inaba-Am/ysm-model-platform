"""阶段三服务端插件 lookup 契约：默认响应保持不变，显式 include=version 才附加版本字段。"""

from __future__ import annotations

from support import PLAYER1_UUID, PLAYER2_UUID, bearer, confirmation, login_token, upload_model


def _setup(client, add_user):
    add_user("stage3_admin", role="admin")
    admin = login_token(client, "stage3_admin")
    add_user("stage3_author", role="author", minecraft_uuid=None)
    author = login_token(client, "stage3_author")
    key = client.post("/api/admin/api-keys", headers=bearer(admin), json={"name": "stage3-paper"}).json()["api_key"]

    model_a = upload_model(client, author, "授权模型甲", b"stage3-model-a", version="1.2.0").json()
    model_b = upload_model(client, author, "授权模型乙", b"stage3-model-b").json()
    model_other = upload_model(client, author, "未授权给甲", b"stage3-model-c", version="9.9.9").json()
    assert model_a["version"] == "1.2.0"
    assert model_b["version"] == "未标注"

    for model_id, uuid in [(model_a["id"], PLAYER1_UUID), (model_b["id"], PLAYER1_UUID), (model_other["id"], PLAYER2_UUID)]:
        granted = client.post(f"/api/models/{model_id}/authorizations", headers=bearer(author), json={"minecraft_uuid": uuid})
        assert granted.status_code == 201, granted.text
    return admin, author, key, model_a, model_b, model_other


def test_lookup_default_contract_is_unchanged(client, add_user):
    _admin, _author, key, model_a, model_b, _other = _setup(client, add_user)
    response = client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers={"X-API-Key": key})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body == {
        "uuid": PLAYER1_UUID,
        "models": [{"id": model_a["id"], "name": "授权模型甲"}, {"id": model_b["id"], "name": "授权模型乙"}],
    }
    for item in body["models"]:
        assert set(item.keys()) == {"id", "name"}


def test_lookup_include_version_returns_all_authorized_models_with_minimal_fields(client, add_user):
    admin, author, key, model_a, model_b, other = _setup(client, add_user)
    response = client.get(
        f"/api/users/lookup/{PLAYER1_UUID.replace('-', '').upper()}?include=version",
        headers={"X-API-Key": key},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body == {
        "uuid": PLAYER1_UUID,
        "models": [
            {"id": model_a["id"], "name": "授权模型甲", "version": "1.2.0"},
            {"id": model_b["id"], "name": "授权模型乙", "version": "未标注"},
        ],
    }
    assert other["id"] not in {item["id"] for item in body["models"]}
    for item in body["models"]:
        assert set(item.keys()) == {"id", "name", "version"}
    for forbidden in ("download_url", "local_path", "sha256_hash", "author_id", "authorizations", "minecraft_uuid"):
        assert forbidden not in response.text

    only_other = client.get(f"/api/users/lookup/{PLAYER2_UUID}?include=version", headers={"X-API-Key": key}).json()
    assert only_other == {"uuid": PLAYER2_UUID, "models": [{"id": other["id"], "name": "未授权给甲", "version": "9.9.9"}]}

    # include=version 仍走同样的有效授权过滤：立即撤销后不再出现。
    auths = client.get(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author)).json()
    auth = next(a for a in auths if a["player_uuid"] == PLAYER1_UUID)
    revoked = client.request(
        "DELETE",
        f"/api/models/{model_a['id']}/authorizations/{auth['id']}",
        headers=bearer(author),
        json=confirmation(),
    )
    assert revoked.status_code == 204
    after = client.get(f"/api/users/lookup/{PLAYER1_UUID}?include=version", headers={"X-API-Key": key}).json()
    assert after["models"] == [{"id": model_b["id"], "name": "授权模型乙", "version": "未标注"}]


def test_lookup_include_version_requires_api_key_and_validates_include(client, add_user):
    _admin, _author, key, _a, _b, _other = _setup(client, add_user)
    url = f"/api/users/lookup/{PLAYER1_UUID}?include=version"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"X-API-Key": "ysm_wrong"}).status_code == 401
    valid = client.get(url, headers={"X-API-Key": key})
    assert valid.status_code == 200
    assert "X-API-Key" not in valid.text

    invalid = client.get(f"/api/users/lookup/{PLAYER1_UUID}?include=secret", headers={"X-API-Key": key})
    assert invalid.status_code == 422
