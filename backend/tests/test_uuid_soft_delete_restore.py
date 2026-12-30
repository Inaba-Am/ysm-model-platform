"""软删除账号不再占用 Minecraft UUID；管理员可恢复被误删账号。"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import init_database
from app.models import User
from support import bearer, confirmation, login_token

REAL_UUID = "f6bf60f6-3856-4afd-a8e4-1249e8210bb2"
UUID_B = "aaaaaaaa-1111-4111-8111-111111111111"
UUID_C = "bbbbbbbb-2222-4222-8222-222222222222"
UUID_D = "cccccccc-3333-4333-8333-333333333333"
UUID_E = "dddddddd-4444-4444-8444-444444444444"


def _admin_headers(client, add_user, name: str = "uuid_fix_admin") -> dict[str, str]:
    add_user(name, role="admin")
    return bearer(login_token(client, name))


def _sim(client, uuid_value: str, name: str) -> dict:
    response = client.post(
        "/api/auth/dev-login/simulate-microsoft",
        json={"minecraft_uuid": uuid_value, "minecraft_name": name},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _soft_delete(client, headers: dict[str, str], user_id: int, username: str) -> None:
    response = client.request(
        "DELETE",
        f"/api/admin/users/{user_id}",
        headers=headers,
        json=confirmation(username),
    )
    assert response.status_code == 204, response.text


def test_fresh_schema_uses_partial_uuid_index_only_for_non_deleted_rows(settings, client):
    engine = create_engine(settings.database_url, future=True)
    try:
        indexes = {idx["name"]: idx for idx in inspect(engine).get_indexes("users")}
        assert "uq_users_verified_minecraft_uuid" not in indexes
        assert bool(indexes["uq_users_minecraft_uuid_active"]["unique"])
        with engine.begin() as conn:
            index_sql = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='index' AND name='uq_users_minecraft_uuid_active'")
            ).scalar_one()
            assert "ON users (minecraft_uuid) WHERE deleted_at IS NULL" in index_sql
        insert_sql = text(
            "INSERT INTO users (username, password_hash, minecraft_uuid, minecraft_name, "
            "minecraft_verified_at, role, status, created_at, deleted_at, display_name) VALUES "
            "(:username, '!oauth!test', :uuid_value, :display, '2026-01-01 00:00:00', 'player', :status, "
            "'2026-01-01 00:00:00', :deleted_at, :display)"
        )
        with engine.begin() as conn:
            conn.execute(insert_sql, {"username": "dup_one", "uuid_value": REAL_UUID, "display": "DupOne", "status": "active", "deleted_at": None})
        # 未删除的两个账号不能共享同一 UUID
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(insert_sql, {"username": "dup_two", "uuid_value": REAL_UUID, "display": "DupTwo", "status": "active", "deleted_at": None})
        # 软删除后不再占用 UUID，新未删除账号可以使用；已删除墓碑行可保留同一 UUID
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE users SET status='deleted', deleted_at='2026-01-02 00:00:00' WHERE username='dup_one'")
            )
            conn.execute(insert_sql, {"username": "dup_three", "uuid_value": REAL_UUID, "display": "DupThree", "status": "active", "deleted_at": None})
            conn.execute(insert_sql, {"username": "dup_four", "uuid_value": REAL_UUID, "display": "DupFour", "status": "deleted", "deleted_at": "2026-01-03 00:00:00"})
            rows = conn.execute(
                text("SELECT username, status FROM users WHERE minecraft_uuid=:u ORDER BY id"),
                {"u": REAL_UUID},
            ).all()
            assert [(r.username, r.status) for r in rows] == [
                ("dup_one", "deleted"),
                ("dup_three", "active"),
                ("dup_four", "deleted"),
            ]
        # 幂等迁移不重建旧索引、不破坏新索引
        init_database(engine)
        indexes_again = {idx["name"]: idx for idx in inspect(engine).get_indexes("users")}
        assert "uq_users_verified_minecraft_uuid" not in indexes_again
        assert "uq_users_minecraft_uuid_active" in indexes_again
    finally:
        engine.dispose()


def test_migration_drops_old_verified_only_index_and_allows_active_after_deleted_tombstone(workdir):
    db_path = workdir / "old_uuid_index.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE users ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, username VARCHAR(64) NOT NULL UNIQUE, "
                    "password_hash VARCHAR(255) NOT NULL, minecraft_uuid VARCHAR(36), "
                    "minecraft_name VARCHAR(64), minecraft_verified_at DATETIME, deleted_at DATETIME, "
                    "role VARCHAR(16) NOT NULL, status VARCHAR(16) NOT NULL, created_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX uq_users_verified_minecraft_uuid "
                    "ON users (minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO users (username, password_hash, minecraft_uuid, minecraft_name, "
                    "minecraft_verified_at, deleted_at, role, status, created_at) VALUES "
                    "('ambiel_f6bf60', '!oauth!old', :uuid_value, 'Ambiel', '2026-12-30 02:53:57', "
                    "'2026-12-30 03:17:04', 'player', 'deleted', '2026-12-30 02:53:57')"
                ),
                {"uuid_value": REAL_UUID},
            )
        init_database(engine)
        indexes = {idx["name"]: idx for idx in inspect(engine).get_indexes("users")}
        assert "uq_users_verified_minecraft_uuid" not in indexes
        assert bool(indexes["uq_users_minecraft_uuid_active"]["unique"])
        with engine.begin() as conn:
            index_sql = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='index' AND name='uq_users_minecraft_uuid_active'")
            ).scalar_one()
            assert "WHERE deleted_at IS NULL" in index_sql
            # 旧墓碑仍保留 UUID 与 verified_at；新未删除账号可使用同一 UUID
            conn.execute(
                text(
                    "INSERT INTO users (username, password_hash, minecraft_uuid, minecraft_name, "
                    "minecraft_verified_at, role, status, created_at, display_name) VALUES "
                    "('ambiel_f6bf60_1', '!oauth!new', :uuid_value, 'Ambiel', '2026-12-31 00:00:00', "
                    "'player', 'active', '2026-12-31 00:00:00', 'Ambiel')"
                ),
                {"uuid_value": REAL_UUID},
            )
            rows = conn.execute(
                text("SELECT username, status, deleted_at FROM users WHERE minecraft_uuid=:u ORDER BY id"),
                {"u": REAL_UUID},
            ).all()
            assert [(r.username, r.status, r.deleted_at is not None) for r in rows] == [
                ("ambiel_f6bf60", "deleted", True),
                ("ambiel_f6bf60_1", "active", False),
            ]
        init_database(engine)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 2
    finally:
        engine.dispose()


def test_soft_deleted_verified_account_no_longer_blocks_dev_reregistration(app, client, add_user):
    headers = _admin_headers(client, add_user)
    first = _sim(client, REAL_UUID, "RealPlayer")
    old_id = first["user"]["id"]
    assert first["user"]["minecraft_verified"] is True
    _soft_delete(client, headers, old_id, first["user"]["username"])

    second = _sim(client, REAL_UUID, "RealPlayer")
    new_id = second["user"]["id"]
    assert new_id != old_id
    assert second["user"]["minecraft_uuid"] == REAL_UUID
    assert second["user"]["minecraft_verified"] is True
    assert second["user"]["status"] == "active"

    with app.state.session_factory() as db:
        old = db.get(User, old_id)
        new = db.get(User, new_id)
        assert old is not None and old.status == "deleted" and old.deleted_at is not None
        assert old.minecraft_uuid == REAL_UUID and old.minecraft_verified_at is not None
        assert new is not None and new.status == "active" and new.deleted_at is None
        assert new.minecraft_uuid == REAL_UUID and new.minecraft_verified_at is not None

    # 默认列表只有新账号；include_deleted 才同时看到墓碑旧账号
    default_rows = client.get("/api/admin/users", headers=headers).json()
    assert [u["id"] for u in default_rows if u["id"] in (old_id, new_id)] == [new_id]
    all_rows = client.get("/api/admin/users?include_deleted=true", headers=headers).json()
    assert {old_id, new_id} <= {u["id"] for u in all_rows}


def test_dev_simulated_login_detaches_legacy_unverified_uuid_claim(app, client, add_user):
    legacy_id = add_user("legacyguy", role="player", minecraft_uuid=UUID_E, verified=False)
    login = _sim(client, UUID_E, "LegacyGuy")
    new_id = login["user"]["id"]
    assert new_id != legacy_id
    assert login["user"]["minecraft_uuid"] == UUID_E and login["user"]["minecraft_verified"] is True
    with app.state.session_factory() as db:
        legacy = db.get(User, legacy_id)
        assert legacy is not None and legacy.deleted_at is None
        assert legacy.minecraft_uuid is None and legacy.minecraft_verified_at is None
    # 历史账号不被删除也不被升级，仍可用原密码登录控制台
    assert client.get("/api/auth/me", headers=bearer(login_token(client, "legacyguy"))).status_code == 200
    # 再次模拟验证登录复用新账号，不重复建号
    again = _sim(client, UUID_E, "LegacyGuy")
    assert again["user"]["id"] == new_id


def test_dev_test_account_binding_ignores_deleted_account_and_reports_active_conflict(client, add_user):
    headers = _admin_headers(client, add_user)
    deleted = _sim(client, REAL_UUID, "BoundGuy")
    _soft_delete(client, headers, deleted["user"]["id"], deleted["user"]["username"])

    bound = client.patch(
        "/api/admin/dev-test-accounts/user",
        headers=headers,
        json={"minecraft_uuid": REAL_UUID, "minecraft_name": "BoundGuy"},
    )
    assert bound.status_code == 200, bound.text
    assert bound.json()["minecraft_uuid"] == REAL_UUID and bound.json()["minecraft_verified"] is True

    # 已被未删除的 TestUser 占用后，其他账号再绑定必须 409（活跃账号仍受唯一约束保护）
    conflict = client.patch(
        "/api/admin/dev-test-accounts/author",
        headers=headers,
        json={"minecraft_uuid": REAL_UUID, "minecraft_name": "OtherGuy"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "minecraft_uuid_conflict"
    assert "test_player" in conflict.json()["detail"]["message"]


def test_admin_restore_reactivates_account_and_preserves_tokens_and_authorization(app, client, add_user):
    headers = _admin_headers(client, add_user)
    login = _sim(client, REAL_UUID, "RestoreMe")
    user_id = login["user"]["id"]
    username = login["user"]["username"]
    old_jwt = login["access_token"]
    issued = client.post("/api/auth/client-tokens", headers=bearer(old_jwt), json={"label": "restore-test"})
    assert issued.status_code == 201, issued.text
    client_token = issued.json()["token"]
    client_headers = {"Authorization": f"Bearer {client_token}", "X-Minecraft-UUID": REAL_UUID}

    _soft_delete(client, headers, user_id, username)
    assert client.get("/api/auth/me", headers=bearer(old_jwt)).status_code == 401
    assert client.get("/api/client/me", headers=client_headers).status_code == 401
    assert client.get(f"/api/admin/users?status=deleted", headers=headers).json()[0]["id"] == user_id

    restored = client.post(f"/api/admin/users/{user_id}/restore", headers=headers)
    assert restored.status_code == 200, restored.text
    body = restored.json()
    assert body["id"] == user_id
    assert body["username"] == username
    assert body["status"] == "active" and body["deleted_at"] is None
    assert body["minecraft_uuid"] == REAL_UUID and body["minecraft_verified"] is True
    assert body["display_name"] == "RestoreMe"

    # 原 JWT 与仍为 active 的客户端令牌恢复可用；默认用户列表重新显示
    assert client.get("/api/auth/me", headers=bearer(old_jwt)).json()["id"] == user_id
    assert client.get("/api/client/me", headers=client_headers).status_code == 200
    assert user_id in {u["id"] for u in client.get("/api/admin/users", headers=headers).json()}
    # 幂等：再次恢复返回同一账号
    again = client.post(f"/api/admin/users/{user_id}/restore", headers=headers)
    assert again.status_code == 200 and again.json()["id"] == user_id and again.json()["status"] == "active"

    # 权限与不存在
    other = _sim(client, UUID_B, "OtherPlayer")
    assert client.post(f"/api/admin/users/{user_id}/restore", headers=bearer(other["access_token"])).status_code == 403
    assert client.post(f"/api/admin/users/{user_id}/restore").status_code == 401
    assert client.post("/api/admin/users/999999/restore", headers=headers).status_code == 404
    with app.state.session_factory() as db:
        row = db.get(User, user_id)
        assert row is not None and row.deleted_at is None and row.status == "active"


def test_restore_rejects_reassigned_uuid_conflict_and_uniquifies_display_name(app, client, add_user):
    headers = _admin_headers(client, add_user)

    # UUID 已被恢复后新注册的活跃账号占用 → 旧墓碑账号不可恢复
    old = _sim(client, REAL_UUID, "TwinName")
    old_id = old["user"]["id"]
    _soft_delete(client, headers, old_id, old["user"]["username"])
    replacement = _sim(client, REAL_UUID, "TwinName")
    new_id = replacement["user"]["id"]
    assert new_id != old_id
    conflict = client.post(f"/api/admin/users/{old_id}/restore", headers=headers)
    assert conflict.status_code == 409
    detail = conflict.json()["detail"]
    assert detail["code"] == "minecraft_uuid_conflict"
    assert replacement["user"]["username"] in detail["message"]
    with app.state.session_factory() as db:
        old_row = db.get(User, old_id)
        new_row = db.get(User, new_id)
        assert old_row is not None and old_row.status == "deleted" and old_row.deleted_at is not None
        assert new_row is not None and new_row.status == "active" and new_row.deleted_at is None
        assert new_row.minecraft_uuid == REAL_UUID

    # 显示名被另一个活跃账号占用（不同 UUID）→ 自动加后缀，不阻塞恢复
    first = _sim(client, UUID_B, "DupDisplay")
    first_id = first["user"]["id"]
    _soft_delete(client, headers, first_id, first["user"]["username"])
    second = _sim(client, UUID_C, "DupDisplay")
    assert second["user"]["display_name"] == "DupDisplay"

    restored = client.post(f"/api/admin/users/{first_id}/restore", headers=headers)
    assert restored.status_code == 200, restored.text
    restored_body = restored.json()
    assert restored_body["status"] == "active" and restored_body["deleted_at"] is None
    assert restored_body["minecraft_uuid"] == UUID_B
    assert restored_body["display_name"].startswith("DupDisplay_")
    assert restored_body["display_name"] != second["user"]["display_name"]
    with app.state.session_factory() as db:
        active_names = [
            u.display_name
            for u in db.query(User).filter(User.deleted_at.is_(None), User.id.in_([first_id, second["user"]["id"]])).all()
        ]
        assert len(active_names) == 2 and len(set(active_names)) == 2


def test_restore_conflict_does_not_modify_account(client, add_user):
    headers = _admin_headers(client, add_user)
    old = _sim(client, UUID_D, "StayDeleted")
    old_id = old["user"]["id"]
    _soft_delete(client, headers, old_id, old["user"]["username"])
    replacement = _sim(client, UUID_D, "StayDeleted")
    assert client.post(f"/api/admin/users/{old_id}/restore", headers=headers).status_code == 409
    # 冲突后旧账号保持删除状态，新账号保持可用
    assert client.get("/api/auth/me", headers=bearer(replacement["access_token"])).status_code == 200
    deleted_rows = client.get("/api/admin/users?status=deleted", headers=headers).json()
    assert any(u["id"] == old_id and u["deleted_at"] is not None for u in deleted_rows)


def test_frontend_user_management_loads_deleted_users_and_exposes_restore(client):
    script = client.get("/admin/app.js").text
    assert 'api("/api/admin/users?include_deleted=true")' in script
    assert 'data-action="restore-user"' in script
    assert 'action === "restore-user"' in script
    assert 'async function handleRestoreUser(' in script
    assert "/api/admin/users/${id}/restore" in script
    assert "已软删除（可恢复）" in script
