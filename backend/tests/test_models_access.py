"""阶段一验收：模型上传/登记、SHA-256、授权、玩家列表、API Key 查询、受控下载。"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from sqlalchemy import func, select

from app.models import Authorization, Model, User
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    PLAYER3_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
    ysm_bytes,
)

GHOST_UUID = "523e4567-e89b-12d3-a456-426614174004"
MANUAL_SHA = "a" * 64


def _admin_token(client, add_user, username: str = "rootadmin") -> str:
    add_user(username)
    return login_token(client, username)


def _author_token(client, add_user, username: str = "author_one", mc_uuid: str | None = AUTHOR_UUID) -> tuple[int, str]:
    user_id = add_user(username, role="author", minecraft_uuid=mc_uuid)
    return user_id, login_token(client, username)


# ----------------------------- 上传 / 外链登记 -----------------------------


def test_upload_model_streams_hash_size_and_random_storage_name(app, client, settings, add_user):
    admin_id = add_user("rootadmin")
    token = login_token(client, "rootadmin")
    content = b"YSM-MODEL-CONTENT-" + bytes(range(256)) * 40
    stored_content = ysm_bytes(content)
    expected_sha = hashlib.sha256(stored_content).hexdigest()

    response = upload_model(client, token, "星穹列车 · 限定涂装", content, filename="my model.YSM")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "星穹列车 · 限定涂装"
    assert body["author_id"] == admin_id
    assert body["source_type"] == "upload"
    assert body["sha256_hash"] == expected_sha
    assert body["file_size"] == len(stored_content)
    assert body["download_url"] == f"http://testserver/api/models/{body['id']}/download"
    assert body["created_at"]
    assert "local_path" not in body
    assert "YSM-MODEL-CONTENT" not in response.text

    with app.state.session_factory() as db:
        model = db.get(Model, body["id"])
        assert model is not None
        assert model.local_path is not None
        # 服务端随机命名 + 仅保留安全后缀，不采用客户端文件名
        assert re.fullmatch(r"models/[0-9a-f]{32}\.ysm", model.local_path)
        assert model.download_url is None
        storage_root = settings.storage_base_dir / "storage"
        stored = storage_root / model.local_path
        assert stored.is_file()
        assert stored.is_relative_to((storage_root / "models").resolve())
        assert stored.read_bytes() == stored_content
        assert list((storage_root / "models").glob("*.part")) == []
        # 新上传不再写入旧版 UPLOAD_DIR
        assert not settings.upload_dir.exists() or list(settings.upload_dir.glob("*")) == []


def test_upload_with_traversal_filename_stays_inside_upload_dir(workdir, app, client, settings, add_user):
    add_user("rootadmin")
    token = login_token(client, "rootadmin")
    rejected = upload_model(client, token, "路径穿越测试", b"harmless-bytes", filename="../../evil.sh")
    assert rejected.status_code == 422
    assert "ysm" in rejected.json()["detail"].lower()
    response = upload_model(client, token, "路径穿越测试", b"harmless-bytes", filename="../../evil.ysm")
    assert response.status_code == 201, response.text
    with app.state.session_factory() as db:
        stored_path = db.get(Model, response.json()["id"]).local_path
    assert stored_path.startswith("models/") and "\\" not in stored_path and ".." not in Path(stored_path).parts
    assert stored_path.endswith(".ysm")
    storage_root = (settings.storage_base_dir / "storage").resolve()
    stored = (storage_root / stored_path).resolve()
    assert stored.is_file() and stored.is_relative_to((storage_root / "models").resolve())
    assert not (workdir / "evil.sh").exists()
    assert not (settings.upload_dir.parent / "evil.sh").exists()


def test_upload_validation_cleans_up_temp_files(app, client, settings, add_user):
    add_user("rootadmin")
    token = login_token(client, "rootadmin")
    headers = bearer(token)

    empty = upload_model(client, token, "空文件", b"", wrap=False)
    assert empty.status_code == 400

    too_large = upload_model(client, token, "超大文件", b"x" * (settings.max_upload_bytes + 1))
    assert too_large.status_code == 413
    assert "上限" in too_large.json()["detail"]

    assert upload_model(client, token, "   ", b"ok").status_code == 422
    assert upload_model(client, token, "bad/name", b"ok").status_code == 422
    assert upload_model(client, token, "bad\\name", b"ok").status_code == 422
    assert upload_model(client, token, "bad\x00name", b"ok").status_code == 422
    assert upload_model(client, token, "名" * 129, b"ok").status_code == 422
    missing_file = client.post("/api/models/upload", headers=headers, data={"name": "没有文件"})
    assert missing_file.status_code == 422
    missing_name = client.post(
        "/api/models/upload",
        headers=headers,
        files={"file": ("a.ysm", b"data", "application/octet-stream")},
    )
    assert missing_name.status_code == 422

    # 失败的上传不得留下 .part、临时文件或数据库记录
    models_dir = settings.storage_base_dir / "storage" / "models"
    assert list(models_dir.iterdir()) == []
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Model)) == 0


def test_url_registration_auto_hashes_and_follows_redirect(client, add_user, remote_server):
    _, token = _author_token(client, add_user)
    url = remote_server.base_url + "/model.ysm"
    response = client.post(
        "/api/models", headers=bearer(token), json={"name": "远端模型", "url": url, "is_public": False}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_type"] == "url"
    assert body["download_url"] == url
    assert body["sha256_hash"] == remote_server.sha256
    assert body["file_size"] == len(remote_server.payload)

    redirected = client.post(
        "/api/models",
        headers=bearer(token),
        json={
            "name": "重定向外链模型",
            "url": remote_server.base_url + "/redirect-to-model",
            "is_public": False,
            "confirm_duplicate": True,
        },
    )
    assert redirected.status_code == 201, redirected.text
    assert redirected.json()["sha256_hash"] == remote_server.sha256
    assert redirected.json()["file_size"] == len(remote_server.payload)
    assert redirected.json()["download_url"] == remote_server.base_url + "/redirect-to-model"
    assert redirected.json()["duplicate_sha256"] is True
    assert redirected.json()["duplicate_count"] == 1


def test_url_registration_manual_hash_and_size_skips_fetch(client, add_user, remote_server):
    _, token = _author_token(client, add_user)
    # 即使地址不可访问 / 返回 404，只要同时给出哈希与大小就不抓取
    manual = client.post(
        "/api/models",
        headers=bearer(token),
        json={
            "name": "手动哈希模型",
            "download_url": remote_server.base_url + "/missing",
            "sha256_hash": "A" * 64,
            "file_size": 4242,
            "is_public": False,
        },
    )
    assert manual.status_code == 201, manual.text
    body = manual.json()
    assert body["sha256_hash"] == "a" * 64
    assert body["file_size"] == 4242
    assert body["download_url"] == remote_server.base_url + "/missing"


def test_url_registration_error_handling(app, client, add_user, remote_server):
    _, token = _author_token(client, add_user)
    headers = bearer(token)
    valid_url = remote_server.base_url + "/model.ysm"

    # 提供了哈希但缺少大小 → 仍抓取；哈希与真实内容不一致必须拒绝
    mismatch = client.post(
        "/api/models",
        headers=headers,
        json={"name": "错哈希", "url": valid_url, "sha256_hash": "0" * 64, "is_public": False},
    )
    assert mismatch.status_code == 422
    assert "不一致" in mismatch.json()["detail"]

    # 提供了正确哈希但未给大小 → 自动补齐真实大小
    sha_only = client.post(
        "/api/models",
        headers=headers,
        json={
            "name": "只给哈希",
            "url": valid_url,
            "sha256_hash": remote_server.sha256,
            "is_public": False,
        },
    )
    assert sha_only.status_code == 201, sha_only.text
    assert sha_only.json()["file_size"] == len(remote_server.payload)

    not_found = client.post(
        "/api/models",
        headers=headers,
        json={"name": "404", "url": remote_server.base_url + "/missing", "is_public": False},
    )
    assert not_found.status_code == 422
    assert "HTTP 404" in not_found.json()["detail"]

    too_big = client.post(
        "/api/models",
        headers=headers,
        json={"name": "太大", "url": remote_server.base_url + "/huge", "is_public": False},
    )
    assert too_big.status_code == 422
    assert "上限" in too_big.json()["detail"]

    for bad_url in ["ftp://example.com/a.ysm", "javascript:alert(1)", "file:///etc/passwd", "not a url", "http://"]:
        bad = client.post(
            "/api/models", headers=headers, json={"name": "坏地址", "url": bad_url, "is_public": False}
        )
        assert bad.status_code == 422, bad_url

    assert client.post("/api/models", headers=headers, json={"name": " ", "url": valid_url, "is_public": False}).status_code == 422
    assert client.post("/api/models", headers=headers, json={"name": "坏哈希", "url": valid_url, "sha256_hash": "xyz", "file_size": 1, "is_public": False}).status_code == 422
    assert client.post("/api/models", headers=headers, json={"name": "负大小", "url": valid_url, "sha256_hash": "a" * 64, "file_size": -1, "is_public": False}).status_code == 422
    # 只有哈希、没有大小，且服务器禁用远程抓取 → 明确报错
    app.state.settings.remote_hash_enabled = False
    try:
        disabled = client.post(
            "/api/models",
            headers=headers,
            json={
                "name": "禁用抓取",
                "url": valid_url,
                "sha256_hash": remote_server.sha256,
                "is_public": False,
            },
        )
        assert disabled.status_code == 422
        assert "关闭" in disabled.json()["detail"]
        manual = client.post(
            "/api/models",
            headers=headers,
                json={
                    "name": "手动提供完整信息",
                    "url": valid_url,
                    "sha256_hash": remote_server.sha256,
                    "file_size": 1,
                    "is_public": False,
                    "confirm_duplicate": True,
                },
        )
        assert manual.status_code == 201
    finally:
        app.state.settings.remote_hash_enabled = True

    with app.state.session_factory() as db:
        names = set(db.scalars(select(Model.name)).all())
    assert names == {"手动提供完整信息", "只给哈希"}


# ----------------------------- 角色与所有权边界 -----------------------------


def test_author_and_admin_model_permissions_and_delete(app, client, settings, add_user):
    _, author1 = _author_token(client, add_user, "author_one")
    _, author2 = _author_token(client, add_user, "author_two", mc_uuid=None)
    admin_token = _admin_token(client, add_user)
    player_id = add_user("buyer", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "buyer")

    created = upload_model(client, author1, "作者一的模型", b"author-one-model-bytes")
    assert created.status_code == 201
    model_id = created.json()["id"]

    # 另一位作者：列表为空，不能读取 / 授权 / 删除别人的模型
    assert client.get("/api/models", headers=bearer(author2)).json() == []
    assert client.get(f"/api/models/{model_id}", headers=bearer(author2)).status_code == 403
    assert client.post(f"/api/models/{model_id}/authorizations", headers=bearer(author2), json={"minecraft_uuid": PLAYER1_UUID}).status_code == 403
    assert client.get(f"/api/models/{model_id}/authorizations", headers=bearer(author2)).status_code == 403
    assert client.request("DELETE", f"/api/models/{model_id}", headers=bearer(author2), json=confirmation(str(model_id))).status_code == 403

    # 玩家不能使用作者/管理接口
    assert client.get("/api/models", headers=bearer(player_token)).status_code == 403
    assert client.post("/api/models", headers=bearer(player_token), json={"name": "x", "url": "https://example.com/a", "sha256_hash": "a" * 64, "file_size": 1, "is_public": False}).status_code == 403
    assert upload_model(client, player_token, "x", b"x").status_code == 403
    assert client.post(f"/api/models/{model_id}/authorizations", headers=bearer(player_token), json={"minecraft_uuid": PLAYER1_UUID}).status_code == 403

    # 作者只看自己的；管理员看全部并可管理
    own_list = client.get("/api/models", headers=bearer(author1)).json()
    assert [m["id"] for m in own_list] == [model_id]
    admin_list = client.get("/api/models", headers=bearer(admin_token)).json()
    assert [m["id"] for m in admin_list] == [model_id]
    assert client.get(f"/api/models/{model_id}", headers=bearer(admin_token)).json()["name"] == "作者一的模型"

    admin_model = upload_model(client, admin_token, "管理员登记的模型", b"admin-bytes")
    assert admin_model.status_code == 201
    assert [m["id"] for m in client.get("/api/models", headers=bearer(author1)).json()] == [model_id]
    assert len(client.get("/api/models", headers=bearer(admin_token)).json()) == 2
    assert client.get(f"/api/models/{admin_model.json()['id']}", headers=bearer(author1)).status_code == 403

    with app.state.session_factory() as db:
        stored_name = db.get(Model, model_id).local_path
    stored_path = settings.storage_base_dir / "storage" / stored_name
    assert stored_path.is_file()
    assert client.request("DELETE", f"/api/models/{model_id}", headers=bearer(author1), json=confirmation(str(model_id))).status_code == 204
    # 阶段一增量：立即删除只撤销访问并做状态标记，7 天清理宽限期后才物理移除文件
    assert stored_path.is_file()
    with app.state.session_factory() as db:
        assert db.get(Model, model_id).status == "deleted"
    assert client.get(f"/api/models/{model_id}", headers=bearer(admin_token)).status_code == 404
    assert client.request("DELETE", f"/api/models/{model_id}", headers=bearer(admin_token), json=confirmation(str(model_id))).status_code == 404
    # 管理员删除其他作者的模型
    assert client.request("DELETE", f"/api/models/{admin_model.json()['id']}", headers=bearer(admin_token), json=confirmation(str(admin_model.json()['id']))).status_code == 204


# ----------------------------- 授权 / /mine -----------------------------


def test_grant_list_mine_revoke_and_cascade(app, client, add_user):
    author_id, author = _author_token(client, add_user)
    player1_id = add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID)
    player1 = login_token(client, "player_one")
    add_user("player_two", role="player", minecraft_uuid=PLAYER2_UUID)
    player2 = login_token(client, "player_two")
    add_user("player_three", role="player", minecraft_uuid=PLAYER3_UUID)
    player3 = login_token(client, "player_three")

    model_a_content = b"model-A-content"
    model_a_resp = upload_model(client, author, "模型 A · 上传", model_a_content)
    assert model_a_resp.status_code == 201
    model_a = model_a_resp.json()
    model_b_resp = client.post(
        "/api/models",
        headers=bearer(author),
        json={"name": "模型 B · 外链", "url": "https://cdn.example.com/models/b.ysm", "sha256_hash": "b" * 64, "file_size": 12345, "is_public": False},
    )
    assert model_b_resp.status_code == 201
    model_b = model_b_resp.json()

    # 初始没有任何授权
    assert client.get("/api/models/mine", headers=bearer(player1)).json() == []

    # 授权支持无连字符 / 大小写任意，并关联已注册账号的 user_id
    undashed_upper = PLAYER1_UUID.replace("-", "").upper()
    g1 = client.post(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author), json={"minecraft_uuid": undashed_upper})
    assert g1.status_code == 201, g1.text
    auth_a1 = g1.json()
    assert auth_a1["model_id"] == model_a["id"]
    assert auth_a1["player_uuid"] == PLAYER1_UUID
    assert auth_a1["user_id"] == player1_id
    assert auth_a1["created_at"]

    duplicate = client.post(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author), json={"minecraft_uuid": PLAYER1_UUID.lower()})
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == auth_a1["id"]

    g2 = client.post(f"/api/models/{model_b['id']}/authorizations", headers=bearer(author), json={"minecraft_uuid": PLAYER1_UUID})
    assert g2.status_code == 201, g2.text
    g3 = client.post(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author), json={"player_uuid": PLAYER2_UUID})
    assert g3.status_code == 201, g3.text  # 兼容 player_uuid 字段别名
    assert g3.json()["user_id"] is not None
    assert client.post(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author), json={"minecraft_uuid": "bad"}).status_code == 422
    assert client.post("/api/models/99999/authorizations", headers=bearer(author), json={"minecraft_uuid": PLAYER1_UUID}).status_code == 404

    # /api/models/mine：仅返回授权列表，按模型 id 升序，字段集合与契约一致
    mine1 = client.get("/api/models/mine", headers=bearer(player1))
    assert mine1.status_code == 200
    items1 = mine1.json()
    assert [item["id"] for item in items1] == [model_a["id"], model_b["id"]]
    expected_keys = {"id", "name", "source_type", "download_url", "sha256_hash", "file_size"}
    for item in items1:
        assert set(item.keys()) == expected_keys
    assert items1[0] == {
        "id": model_a["id"],
        "name": "模型 A · 上传",
        "source_type": "upload",
        "download_url": f"http://testserver/api/models/{model_a['id']}/download",
        "sha256_hash": hashlib.sha256(ysm_bytes(model_a_content)).hexdigest(),
        "file_size": len(ysm_bytes(model_a_content)),
    }
    assert items1[1] == {
        "id": model_b["id"],
        "name": "模型 B · 外链",
        "source_type": "url",
        "download_url": "https://cdn.example.com/models/b.ysm",
        "sha256_hash": "b" * 64,
        "file_size": 12345,
    }
    assert [item["id"] for item in client.get("/api/models/mine", headers=bearer(player2)).json()] == [model_a["id"]]
    assert client.get("/api/models/mine", headers=bearer(player3)).json() == []
    # 作者本人未被授权任何模型
    assert client.get("/api/models/mine", headers=bearer(author)).json() == []
    # 未登录不能拉取
    assert client.get("/api/models/mine").status_code == 401

    # 授权记录列表仅作者/管理员可见
    listed = client.get(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author))
    assert listed.status_code == 200
    assert [a["player_uuid"] for a in listed.json()] == [PLAYER1_UUID, PLAYER2_UUID]
    assert client.get(f"/api/models/{model_a['id']}/authorizations", headers=bearer(player1)).status_code == 403
    assert client.get("/api/models/99999/authorizations", headers=bearer(author)).status_code == 404

    # 撤销：不能跨模型错误路径撤销；正确路径 204 后立即从 /mine 消失
    auth_b1_id = g2.json()["id"]
    wrong_path = client.request("DELETE", f"/api/models/{model_a['id']}/authorizations/{auth_b1_id}", headers=bearer(author), json=confirmation())
    assert wrong_path.status_code == 404
    assert client.request("DELETE", f"/api/models/{model_b['id']}/authorizations/{auth_b1_id}", headers=bearer(author), json=confirmation()).status_code == 204
    assert client.request("DELETE", f"/api/models/{model_b['id']}/authorizations/{auth_b1_id}", headers=bearer(author), json=confirmation()).status_code == 404
    assert [item["id"] for item in client.get("/api/models/mine", headers=bearer(player1)).json()] == [model_a["id"]]
    assert client.get("/api/models/mine", headers=bearer(player2)).json()[0]["id"] == model_a["id"]

    # 先按 UUID 授权给尚未注册的玩家，之后注册的同 UUID 账号自动生效
    ghost_grant = client.post(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author), json={"minecraft_uuid": GHOST_UUID})
    assert ghost_grant.status_code == 201
    assert ghost_grant.json()["user_id"] is None
    add_user("ghost_player", role="player", minecraft_uuid=GHOST_UUID)
    ghost_token = login_token(client, "ghost_player")
    assert [item["id"] for item in client.get("/api/models/mine", headers=bearer(ghost_token)).json()] == [model_a["id"]]

    # 阶段一增量：删除模型为软删除（立即撤销访问与关联授权），文件与墓碑行保留到定时清理
    with app.state.session_factory() as db:
        stored_path = Path(app.state.settings.storage_base_dir) / "storage" / db.get(Model, model_a["id"]).local_path
        assert db.scalar(select(func.count()).select_from(Authorization).where(Authorization.model_id == model_a["id"])) == 3
    assert stored_path.is_file()
    assert client.request("DELETE", f"/api/models/{model_a['id']}", headers=bearer(author), json=confirmation(str(model_a['id']))).status_code == 204
    assert stored_path.is_file()
    with app.state.session_factory() as db:
        assert db.get(Model, model_a["id"]).status == "deleted"
        auths = db.scalars(select(Authorization).where(Authorization.model_id == model_a["id"])).all()
        assert len(auths) == 3 and all(a.status == "revoked" for a in auths)
    assert client.get("/api/models/mine", headers=bearer(player1)).json() == []
    assert client.get("/api/models/mine", headers=bearer(ghost_token)).json() == []


# ----------------------------- lookup + X-API-Key -----------------------------


def test_lookup_requires_api_key_and_returns_only_id_and_name(app, client, add_user):
    author_id, author = _author_token(client, add_user)
    admin_token = _admin_token(client, add_user)
    add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID)
    player1 = login_token(client, "player_one")
    add_user("player_two", role="player", minecraft_uuid=PLAYER2_UUID)
    player2 = login_token(client, "player_two")

    model_a = upload_model(client, author, "模型甲", b"jia").json()
    model_b = client.post(
        "/api/models",
        headers=bearer(author),
        json={"name": "模型乙", "url": "https://cdn.example.com/yi.ysm", "sha256_hash": MANUAL_SHA, "file_size": 10, "is_public": False},
    ).json()
    for model_id, player_uuid in [
        (model_a["id"], PLAYER1_UUID),
        (model_b["id"], PLAYER1_UUID),
        (model_a["id"], PLAYER2_UUID),
    ]:
        granted = client.post(f"/api/models/{model_id}/authorizations", headers=bearer(author), json={"minecraft_uuid": player_uuid})
        assert granted.status_code == 201

    key_resp = client.post("/api/admin/api-keys", headers=bearer(admin_token), json={"name": "lobby-server"})
    assert key_resp.status_code == 201
    key = key_resp.json()["api_key"]
    key_id = key_resp.json()["id"]
    lookup_url = "/api/users/lookup/" + PLAYER1_UUID.replace("-", "").upper()

    # 缺少 / 错误 / 用错凭证类型都 401
    assert client.get(lookup_url).status_code == 401
    assert client.get(lookup_url, headers={"X-API-Key": "ysm_wrong"}).status_code == 401
    assert client.get(lookup_url, headers=bearer(admin_token)).status_code == 401
    assert client.get(lookup_url, headers={"X-API-Key": admin_token}).status_code == 401
    assert client.get(lookup_url, headers={"Authorization": f"ApiKey {key}"}).status_code == 401

    ok = client.get(lookup_url, headers={"X-API-Key": key})
    assert ok.status_code == 200, ok.text
    assert ok.json() == {
        "uuid": PLAYER1_UUID,
        "models": [{"id": model_a["id"], "name": "模型甲"}, {"id": model_b["id"], "name": "模型乙"}],
    }
    for item in ok.json()["models"]:
        assert set(item.keys()) == {"id", "name"}

    other = client.get("/api/users/lookup/" + PLAYER2_UUID, headers={"X-API-Key": key})
    assert other.status_code == 200
    assert other.json() == {"uuid": PLAYER2_UUID, "models": [{"id": model_a["id"], "name": "模型甲"}]}
    nobody = client.get("/api/users/lookup/" + PLAYER3_UUID, headers={"X-API-Key": key})
    assert nobody.status_code == 200 and nobody.json() == {"uuid": PLAYER3_UUID, "models": []}
    bad_uuid = client.get("/api/users/lookup/not-a-uuid", headers={"X-API-Key": key})
    assert bad_uuid.status_code == 422
    assert "UUID" in bad_uuid.json()["detail"]

    # 禁用后立即失效；其他 Key 不受影响
    second = client.post("/api/admin/api-keys", headers=bearer(admin_token), json={"name": "second"}).json()
    disabled = client.patch(f"/api/admin/api-keys/{key_id}", headers=bearer(admin_token), json={"enabled": False})
    assert disabled.status_code == 200 and disabled.json()["enabled"] is False
    assert client.get(lookup_url, headers={"X-API-Key": key}).status_code == 401
    assert client.get(lookup_url, headers={"X-API-Key": second["api_key"]}).status_code == 200
    reenabled = client.patch(f"/api/admin/api-keys/{key_id}", headers=bearer(admin_token), json={"enabled": True})
    assert reenabled.status_code == 200
    assert client.get(lookup_url, headers={"X-API-Key": key}).status_code == 200

    # 撤销授权后查询结果同步变化
    auths = client.get(f"/api/models/{model_a['id']}/authorizations", headers=bearer(author)).json()
    auth_a1 = next(a for a in auths if a["player_uuid"] == PLAYER1_UUID)
    assert client.request("DELETE", f"/api/models/{model_a['id']}/authorizations/{auth_a1['id']}", headers=bearer(author), json=confirmation()).status_code == 204
    after_revoke = client.get(lookup_url, headers={"X-API-Key": key}).json()
    assert after_revoke["models"] == [{"id": model_b["id"], "name": "模型乙"}]
    # 删除剩余模型后查询返回空数组
    assert client.request("DELETE", f"/api/models/{model_b['id']}", headers=bearer(author), json=confirmation(str(model_b['id']))).status_code == 204
    assert client.get(lookup_url, headers={"X-API-Key": key}).json() == {"uuid": PLAYER1_UUID, "models": []}


# ----------------------------- 受控下载 -----------------------------


def test_controlled_download_upload_external_and_authorization(app, client, settings, add_user):
    _, author = _author_token(client, add_user)
    admin_token = _admin_token(client, add_user)
    add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID)
    player1 = login_token(client, "player_one")
    add_user("player_two", role="player", minecraft_uuid=PLAYER2_UUID)
    player2 = login_token(client, "player_two")

    content = b"CONTROLLED-UPLOAD-" + bytes(range(256)) * 16
    model = upload_model(client, author, "受控模型 · 星穹", content).json()
    external_url = "https://cdn.example.com/models/external.ysm"
    external = client.post(
        "/api/models",
        headers=bearer(author),
        json={"name": "外链模型", "url": external_url, "sha256_hash": MANUAL_SHA, "file_size": 99, "is_public": False},
    ).json()
    for model_id in (model["id"], external["id"]):
        assert client.post(f"/api/models/{model_id}/authorizations", headers=bearer(author), json={"minecraft_uuid": PLAYER1_UUID}).status_code == 201

    # 上传本体：只有已认证且获授权（或是作者/管理员）的用户可以通过 Bearer 下载
    download_url = f"/api/models/{model['id']}/download"
    ok = client.get(download_url, headers=bearer(player1))
    assert ok.status_code == 200
    assert ok.content == ysm_bytes(content)
    assert ok.headers["content-type"].startswith("application/octet-stream")
    assert ok.headers["content-length"] == str(len(ysm_bytes(content)))
    assert ok.headers["content-disposition"].startswith("attachment;")
    assert client.get(download_url, headers=bearer(author)).content == ysm_bytes(content)
    assert client.get(download_url, headers=bearer(admin_token)).content == ysm_bytes(content)
    assert client.get(download_url, headers=bearer(player2)).status_code == 403
    assert client.get(download_url).status_code == 401
    assert client.get(download_url, headers={"Authorization": "Bearer broken"}).status_code == 401
    assert client.get("/api/models/99999/download", headers=bearer(player1)).status_code == 404

    # 外链模型：获授权者得到 307 跳转到登记的原始 URL；未授权者 403
    ext_download = f"/api/models/{external['id']}/download"
    redirect = client.get(ext_download, headers=bearer(player1), follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"] == external_url
    assert client.get(ext_download, headers=bearer(player2), follow_redirects=False).status_code == 403
    assert client.get(ext_download, follow_redirects=False).status_code == 401
    assert client.get(ext_download, headers=bearer(author), follow_redirects=False).status_code == 307

    # 撤销授权后受控下载立即拒绝
    auths = client.get(f"/api/models/{model['id']}/authorizations", headers=bearer(author)).json()
    auth_id = next(a["id"] for a in auths if a["player_uuid"] == PLAYER1_UUID)
    assert client.request("DELETE", f"/api/models/{model['id']}/authorizations/{auth_id}", headers=bearer(author), json=confirmation()).status_code == 204
    ext_auths = client.get(f"/api/models/{external['id']}/authorizations", headers=bearer(author)).json()
    ext_auth_id = next(a["id"] for a in ext_auths if a["player_uuid"] == PLAYER1_UUID)
    assert client.request("DELETE", f"/api/models/{external['id']}/authorizations/{ext_auth_id}", headers=bearer(author), json=confirmation()).status_code == 204
    assert client.get(download_url, headers=bearer(player1)).status_code == 403
    assert client.get(ext_download, headers=bearer(player1), follow_redirects=False).status_code == 403

    # 存储中的文件被外部移除时，下载返回明确的 404 并记录错误
    with app.state.session_factory() as db:
        stored_name = db.get(Model, model["id"]).local_path
    (settings.storage_base_dir / "storage" / stored_name).unlink()
    missing = client.get(download_url, headers=bearer(author))
    assert missing.status_code == 404
    assert "不存在" in missing.json()["detail"]
