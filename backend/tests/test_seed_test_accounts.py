"""本地测试账号种子：固定密码三个账号、保留现有管理员、端到端流程与启动开关。"""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.main import create_app
from app.models import User
from app.services.test_accounts import (
    TEST_ACCOUNTS,
    TEST_ADMIN,
    TEST_AUTHOR,
    TEST_PLAYER,
    seed_test_accounts,
)
from support import bearer, login, login_token, make_ysm, upload_model


def _seed(app, *, reset_passwords: bool = False):
    with app.state.session_factory() as db:
        return seed_test_accounts(db, app.state.settings, reset_passwords=reset_passwords)


def test_seed_test_accounts_creates_documented_accounts_and_is_idempotent(app, client):
    result = _seed(app)
    assert result["created"] == ["admin", "test_author", "test_player"]
    assert result["updated"] == [] and result["skipped"] == []

    # 三个账号都可以直接用用户名密码登录
    for spec in TEST_ACCOUNTS:
        response = login(client, spec.username, spec.password)
        assert response.status_code == 200, (spec.username, response.text)
        user = response.json()["user"]
        assert user["username"] == spec.username
        assert user["role"] == spec.role
        assert user["status"] == "active"
        assert user["minecraft_uuid"] == spec.minecraft_uuid
        assert user["minecraft_verified"] is (spec.minecraft_uuid is not None)
        if spec.minecraft_uuid:
            assert user["minecraft_name"] == spec.minecraft_name

    with app.state.session_factory() as db:
        admin_hash = db.scalar(select(User.password_hash).where(User.username == "admin"))
        author = db.scalar(select(User).where(User.username == "test_author"))
        player = db.scalar(select(User).where(User.username == "test_player"))
        assert author.role == "author" and author.status == "active"
        assert author.minecraft_verified_at is not None and author.minecraft_uuid == TEST_AUTHOR.minecraft_uuid
        assert player.role == "player" and player.status == "active"
        assert player.minecraft_verified_at is not None and player.minecraft_uuid == TEST_PLAYER.minecraft_uuid

    # 幂等：再次执行不覆盖密码 / 不报错；admin 哈希不变
    again = _seed(app)
    assert again["created"] == [] and again["updated"] == []
    assert again["skipped"] == ["admin", "test_author", "test_player"]
    with app.state.session_factory() as db:
        assert db.scalar(select(User.password_hash).where(User.username == "admin")) == admin_hash
    for spec in TEST_ACCOUNTS:
        assert login(client, spec.username, spec.password).status_code == 200


def test_seed_preserves_existing_admin_and_only_reset_updates_test_accounts(app, client, add_user):
    add_user("admin", password="ExistingAdmin#2026")
    add_user("test_author", role="player", password="OldAuthorPass#2026", minecraft_uuid=None)

    first = _seed(app)
    assert first["created"] == ["test_player"]
    assert first["updated"] == []
    assert first["skipped"] == ["admin", "test_author"]
    # 现有管理员账号 / 密码保持不变；默认测试密码不能登录该管理员
    assert login(client, "admin", "ExistingAdmin#2026").status_code == 200
    assert login(client, "admin", TEST_ADMIN.password).status_code == 401
    # 未指定重置时不改动已存在的 test_author
    assert login(client, "test_author", "OldAuthorPass#2026").status_code == 200
    assert login(client, "test_author", TEST_AUTHOR.password).status_code == 401
    assert login(client, "test_player", TEST_PLAYER.password).status_code == 200

    reset = _seed(app, reset_passwords=True)
    assert reset["created"] == []
    assert reset["updated"] == ["test_author", "test_player"]
    # reset_passwords 也不会改动现有管理员
    assert login(client, "admin", "ExistingAdmin#2026").status_code == 200
    assert login(client, "admin", TEST_ADMIN.password).status_code == 401
    # test_author 被恢复为文档中的已验证作者测试账号
    assert login(client, "test_author", "OldAuthorPass#2026").status_code == 401
    author_login = login(client, "test_author", TEST_AUTHOR.password)
    assert author_login.status_code == 200
    author_data = author_login.json()["user"]
    assert author_data["role"] == "author" and author_data["minecraft_verified"] is True
    assert author_data["minecraft_uuid"] == TEST_AUTHOR.minecraft_uuid


def test_seed_test_accounts_setting_runs_on_startup(workdir):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(workdir / 'seeded.db').as_posix()}",
        secret_key="seed-startup-test-secret-key-0123456789-abcdefghijklmnopqrstuvwxyz",
        bcrypt_rounds=4,
        upload_dir=workdir / "uploads",
        storage_base_dir=workdir,
        max_upload_bytes=64 * 1024,
        seed_test_accounts=True,
        dev_test_login_enabled=True,
        cleanup_background_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        for spec in TEST_ACCOUNTS:
            response = login(client, spec.username, spec.password)
            assert response.status_code == 200, (spec.username, response.text)
            assert response.json()["user"]["role"] == spec.role


def test_seeded_accounts_author_update_authorize_player_claim_notify_admin_lists(app, client):
    result = _seed(app)
    assert set(result["created"]) == {"admin", "test_author", "test_player"}
    author_token = login_token(client, TEST_AUTHOR.username, TEST_AUTHOR.password)
    player_token = login_token(client, TEST_PLAYER.username, TEST_PLAYER.password)
    admin_token = login_token(client, TEST_ADMIN.username, TEST_ADMIN.password)
    author_headers = bearer(author_token)
    player_headers = bearer(player_token)
    admin_headers = bearer(admin_token)

    # 作者上传公开模型 → 更新元数据 → 重新上传文件（新增版本）
    first_bytes = make_ysm(b"seed-e2e-public-v1")
    second_bytes = make_ysm(b"seed-e2e-public-v2")
    created = upload_model(
        client,
        author_token,
        "测试作者公开模型",
        first_bytes,
        is_public=True,
        version="1.0",
        description="测试账号端到端公开模型",
        wrap=False,
    )
    assert created.status_code == 201, created.text
    public_model = created.json()
    assert public_model["author_name"] == TEST_AUTHOR.minecraft_name
    assert public_model["is_public"] is True

    patched = client.patch(
        f"/api/models/{public_model['id']}",
        headers=author_headers,
        json={"description": "更新后的简介", "version": "1.0.1"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["description"] == "更新后的简介" and patched.json()["version"] == "1.0.1"
    updated = client.post(
        f"/api/models/{public_model['id']}/file",
        headers=author_headers,
        data={"version": "1.1", "description": "重新上传后的版本"},
        files={"file": ("model.ysm", second_bytes, "application/octet-stream")},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["sha256_hash"] == hashlib.sha256(second_bytes).hexdigest()
    assert updated.json()["file_size"] == len(second_bytes)
    assert [v["version"] for v in client.get(f"/api/models/{public_model['id']}/versions", headers=author_headers).json()] == [
        "1.1",
        "1.0.1",
    ]

    # 作者上传私有模型并按测试玩家 UUID 授权
    private_model = upload_model(
        client, author_token, "测试作者私有模型", b"seed-e2e-private", is_public=False, wrap=True
    )
    assert private_model.status_code == 201
    private_id = private_model.json()["id"]
    granted = client.post(
        f"/api/models/{private_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": TEST_PLAYER.minecraft_uuid},
    )
    assert granted.status_code == 201, granted.text
    assert granted.json()["user_id"] == login(client, TEST_PLAYER.username, TEST_PLAYER.password).json()["user"]["id"]

    # 玩家通过公开市场自助领取公开模型；/mine 同时有领取与作者按 UUID 授权的模型
    market = client.get("/api/market/models")
    assert market.status_code == 200
    assert any(item["id"] == public_model["id"] for item in market.json()["items"])
    claim = client.post(f"/api/market/models/{public_model['id']}/claim", headers=player_headers)
    assert claim.status_code == 200, claim.text
    assert claim.json()["already_authorized"] is False
    again = client.post(f"/api/market/models/{public_model['id']}/claim", headers=player_headers)
    assert again.status_code == 200 and again.json()["already_authorized"] is True
    mine = client.get("/api/models/mine", headers=player_headers).json()
    assert [item["id"] for item in mine] == [public_model["id"], private_id]
    download = client.get(f"/api/models/{public_model['id']}/download", headers=player_headers)
    assert download.status_code == 200 and download.content == second_bytes

    # 玩家通知：按 UUID 授权 + 自助领取两条授权通知
    notifications = client.get("/api/notifications", headers=player_headers)
    assert notifications.status_code == 200
    payload = notifications.json()
    assert payload["unread_count"] >= 2
    granted_types = [item for item in payload["items"] if item["type"] == "authorization_granted"]
    assert {item["model_id"] for item in granted_types} >= {public_model["id"], private_id}
    marked = client.post(f"/api/notifications/{payload['items'][0]['id']}/read", headers=player_headers)
    assert marked.status_code == 200 and marked.json()["is_read"] is True

    # 管理员查看用户 / 作者 / 模型列表：三个种子账号及授权关系均可见
    users = client.get("/api/admin/users", headers=admin_headers)
    assert users.status_code == 200
    by_name = {row["username"]: row for row in users.json()}
    assert {"admin", "test_author", "test_player"} <= set(by_name)
    assert by_name["admin"]["role"] == "admin"
    assert by_name["test_author"]["role"] == "author" and by_name["test_author"]["status"] == "active"
    assert by_name["test_author"]["model_count"] == 2
    assert by_name["test_player"]["minecraft_verified"] is True
    assert by_name["test_player"]["minecraft_uuid"] == TEST_PLAYER.minecraft_uuid
    assert {a["model_id"] for a in by_name["test_player"]["authorized_models"]} >= {public_model["id"], private_id}
    authors = client.get("/api/admin/users?role=author", headers=admin_headers).json()
    assert any(row["username"] == "test_author" and row["model_count"] == 2 for row in authors)
    models = client.get("/api/admin/models?q=测试作者", headers=admin_headers)
    assert models.status_code == 200
    page = models.json()
    assert page["total"] == 2
    assert {item["author_username"] for item in page["items"]} == {"test_author"}
    assert page["items"][0]["total_authorization_count"] >= 1
    detail = client.get(f"/api/admin/models/{public_model['id']}", headers=admin_headers)
    assert detail.status_code == 200 and detail.json()["name"] == "测试作者公开模型"
    admin_notifications = client.get("/api/admin/notifications", headers=admin_headers)
    assert admin_notifications.status_code == 200
    assert admin_notifications.json()["total"] >= 2
    assert any(item["username"] == "test_player" for item in admin_notifications.json()["items"])
