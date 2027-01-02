"""本地账号密码登录（管理员 / 历史账号）、JWT、审批、API Key、运维 CLI 回归测试。"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from sqlalchemy import select

from app.cli import main as cli_main
from app.models import ApiKey, User
from app.security import hash_api_key, verify_password
from support import (
    AUTHOR_UUID,
    NEW_PASSWORD,
    PASSWORD,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login,
    login_token,
)


def test_manual_uuid_registration_endpoint_is_gone(app, client):
    payload = {
        "username": "steve",
        "password": "Str0ngPass!2026",
        "minecraft_uuid": PLAYER1_UUID,
        "role": "player",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 410
    assert "Microsoft OAuth" in response.json()["detail"]
    assert "UUID" in response.json()["detail"]
    with app.state.session_factory() as db:
        assert db.scalars(select(User)).all() == []


def test_password_login_issues_seven_day_jwt_and_me_exposes_verified_profile(app, client, add_user, settings):
    user_id = add_user("alice", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="AliceMC", verified=True)
    # 登录用户名大小写不敏感
    response = login(client, "ALICE", PASSWORD)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 7 * 86400
    assert body["token"] == body["access_token"]
    assert body["user"]["id"] == user_id
    assert body["user"]["username"] == "alice"
    assert body["user"]["minecraft_name"] == "AliceMC"
    assert body["user"]["minecraft_verified"] is True
    token = body["access_token"]

    payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    assert payload["sub"] == str(user_id)
    assert payload["role"] == "player"
    assert payload["exp"] - payload["iat"] == 7 * 86400
    assert payload["username"] == "alice"

    me = client.get("/api/auth/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json()["minecraft_verified"] is True
    assert "hash" not in me.text.lower()
    assert "password" not in me.text.lower()


def test_local_login_failures_are_generic_401(client, add_user):
    add_user("bob")
    wrong_password = login(client, "bob", "WrongPassword123!")
    assert wrong_password.status_code == 401
    assert wrong_password.json()["detail"] == "用户名或密码错误"
    unknown_user = login(client, "nobody", PASSWORD)
    assert unknown_user.status_code == 401
    assert unknown_user.json()["detail"] == wrong_password.json()["detail"]
    assert "set-cookie" not in wrong_password.headers
    assert "set-cookie" not in unknown_user.headers


def test_legacy_password_is_bcrypt_hashed_never_plaintext(app, client, add_user):
    add_user("carol", role="player", minecraft_uuid=PLAYER1_UUID)
    with app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.username == "carol"))
        assert user is not None
        assert user.password_hash != PASSWORD
        assert user.password_hash.startswith("$2")
        assert len(user.password_hash) == 60
        assert bcrypt.checkpw(PASSWORD.encode(), user.password_hash.encode())


def test_oauth_only_sentinel_hash_cannot_be_used_for_password_login(client, app):
    # 模拟 OAuth-only 账号：password_hash 不是合法 bcrypt，密码登录必须拒绝
    with app.state.session_factory() as db:
        db.add(
            User(
                username="oauthonly",
                password_hash="!oauth!not-a-bcrypt-hash",
                minecraft_uuid=PLAYER1_UUID,
                minecraft_name="OAuthOnly",
                minecraft_verified_at=datetime.now(timezone.utc),
                role="player",
                status="active",
            )
        )
        db.commit()
    assert login(client, "oauthonly", "!oauth!not-a-bcrypt-hash").status_code == 401
    assert login(client, "oauthonly", PASSWORD).status_code == 401


def test_protected_routes_reject_missing_tampered_and_expired_tokens(client, settings, add_user):
    user_id = add_user("dave", role="player", minecraft_uuid=PLAYER1_UUID)
    token = login_token(client, "dave")
    assert client.get("/api/models/mine").status_code == 401
    assert client.get("/api/models/mine", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    tampered = token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb")
    tampered_resp = client.get("/api/models/mine", headers=bearer(tampered))
    assert tampered_resp.status_code == 401
    assert tampered_resp.headers.get("www-authenticate") == "Bearer"

    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {"sub": str(user_id), "username": "dave", "role": "player", "iat": now - timedelta(days=8), "exp": now - timedelta(seconds=5)},
        settings.secret_key,
        algorithm="HS256",
    )
    expired_resp = client.get("/api/models/mine", headers=bearer(expired))
    assert expired_resp.status_code == 401
    assert "过期" in expired_resp.json()["detail"]
    forged = jwt.encode({"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=1)}, "wrong-secret", algorithm="HS256")
    assert client.get("/api/models/mine", headers=bearer(forged)).status_code == 401


def test_pending_author_password_login_blocked_until_admin_approves(client, add_user):
    add_user("rootadmin")
    admin_token = login_token(client, "rootadmin")
    author_id = add_user("writer", role="author", status="pending", minecraft_uuid=AUTHOR_UUID, minecraft_name="WriterMC")

    pending_login = login(client, "writer", PASSWORD)
    assert pending_login.status_code == 403 and "审批" in pending_login.json()["detail"]
    assert login(client, "writer", "WrongPassword!1").status_code == 401

    pending_list = client.get("/api/admin/users?role=author&status=pending", headers=bearer(admin_token))
    assert pending_list.status_code == 200
    row = next(u for u in pending_list.json() if u["username"] == "writer")
    assert row["minecraft_verified"] is True and row["minecraft_name"] == "WriterMC"

    assert client.post(f"/api/admin/users/{author_id}/approve", headers={"Authorization": "Bearer invalid"}).status_code == 401
    add_user("plainplayer", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "plainplayer")
    assert client.post(f"/api/admin/users/{author_id}/approve", headers=bearer(player_token)).status_code == 403
    assert client.get("/api/admin/users", headers=bearer(player_token)).status_code == 403

    approved = client.post(f"/api/admin/users/{author_id}/approve", headers=bearer(admin_token))
    assert approved.status_code == 200 and approved.json()["status"] == "active"
    again = client.post(f"/api/admin/users/{author_id}/approve", headers=bearer(admin_token))
    assert again.status_code == 200 and again.json()["status"] == "active"

    author_token = login_token(client, "writer")
    assert client.get("/api/models", headers=bearer(author_token)).status_code == 200
    assert client.get("/api/admin/settings", headers=bearer(author_token)).status_code == 403
    assert client.post("/api/admin/api-keys", json={"name": "x"}, headers=bearer(author_token)).status_code == 403


def test_admin_can_reject_pending_author_and_non_authors_are_not_approvable(client, add_user):
    add_user("rootadmin")
    admin_token = login_token(client, "rootadmin")
    author_id = add_user("pendingone", role="author", status="pending")
    assert client.post(f"/api/admin/users/{author_id}/reject", headers=bearer(admin_token), json=confirmation("pendingone")).status_code == 204
    assert login(client, "pendingone").status_code == 401
    assert client.post(f"/api/admin/users/{author_id}/approve", headers=bearer(admin_token)).status_code == 404

    player_id = add_user("normalplayer", role="player", status="active", minecraft_uuid=PLAYER1_UUID)
    assert client.post(f"/api/admin/users/{player_id}/approve", headers=bearer(admin_token)).status_code == 400
    active_author_id = add_user("activewriter", role="author", status="active")
    assert client.post(f"/api/admin/users/{active_author_id}/reject", headers=bearer(admin_token)).status_code == 409
    approved_author = client.post(f"/api/admin/users/{active_author_id}/approve", headers=bearer(admin_token))
    assert approved_author.status_code == 200 and approved_author.json()["status"] == "active"
    assert client.post("/api/admin/users/99999/approve", headers=bearer(admin_token)).status_code == 404


def test_default_settings_and_auto_approve_toggle(client, add_user, settings):
    add_user("rootadmin")
    admin_token = login_token(client, "rootadmin")
    headers = bearer(admin_token)
    initial = client.get("/api/admin/settings", headers=headers)
    assert initial.status_code == 200
    initial_data = initial.json()
    assert isinstance(initial_data.pop("storage_available_bytes"), int)
    assert initial_data == {
        "auto_approve_authors": False,
        "microsoft_oauth_enabled": False,
        "microsoft_client_id": "",
        "microsoft_tenant_id": "",
        "microsoft_redirect_uri": "",
        "microsoft_has_client_secret": False,
        "microsoft_oauth_ready": False,
        "storage_root": "./storage",
        "storage_root_effective": str((settings.storage_base_dir / "storage").resolve()),
        "storage_used_bytes": 0,
        "storage_legacy_file_count": 0,
        "max_model_upload_bytes": settings.max_upload_bytes,
        "max_cover_upload_bytes": settings.max_cover_upload_bytes,
        "max_authorizations_per_player": settings.max_authorizations_per_player,
        "model_version_retention_mode": "count",
        "model_version_retention_count": 3,
        "model_version_retention_days": 30,
        "duplicate_sha256_block_upload": False,
        "public_base_url": "",
        "PUBLIC_BASE_URL": "",
    }

    toggled = client.put("/api/admin/settings", json={"auto_approve_authors": True}, headers=headers)
    assert toggled.status_code == 200 and toggled.json()["auto_approve_authors"] is True
    assert client.get("/api/admin/settings", headers=headers).json()["auto_approve_authors"] is True
    off = client.patch("/api/admin/settings", json={"auto_approve_authors": False}, headers=headers)
    assert off.status_code == 200 and off.json()["auto_approve_authors"] is False
    assert client.put("/api/admin/settings", json={"auto_approve_authors": "maybe"}, headers=headers).status_code == 422
    assert client.put("/api/admin/settings", json={"auto_approve_authors": True, "extra": 1}, headers=headers).status_code == 422
    add_user("plainplayer", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "plainplayer")
    assert client.put("/api/admin/settings", json={"auto_approve_authors": True}, headers=bearer(player_token)).status_code == 403


def test_api_key_lifecycle_hash_only_and_admin_only(client, app, add_user):
    add_user("rootadmin")
    admin_token = login_token(client, "rootadmin")
    headers = bearer(admin_token)

    created = client.post("/api/admin/api-keys", json={"name": "  主服务器 / lobby-1  "}, headers=headers)
    assert created.status_code == 201, created.text
    body = created.json()
    plain = body["api_key"]
    assert plain.startswith("ysm_") and len(plain) > 40
    assert body["prefix"] == plain[:12]
    assert body["enabled"] is True and body["name"] == "主服务器 / lobby-1"
    assert "key_hash" not in body

    with app.state.session_factory() as db:
        record = db.get(ApiKey, body["id"])
        assert record is not None and record.key_hash == hash_api_key(plain)
        assert record.key_hash == hashlib.sha256(plain.encode()).hexdigest()
        assert plain not in record.key_hash
        assert not hasattr(record, "key_raw")
    listed = client.get("/api/admin/api-keys", headers=headers)
    assert listed.status_code == 200 and plain not in listed.text and "key_hash" not in listed.text
    assert [k["id"] for k in listed.json()] == [body["id"]]
    assert client.get("/api/admin/api-keys").status_code == 401
    add_user("keyless_player", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "keyless_player")
    assert client.post("/api/admin/api-keys", json={"name": "evil"}, headers=bearer(player_token)).status_code == 403
    assert client.patch(f"/api/admin/api-keys/{body['id']}", json={"enabled": False}, headers=bearer(player_token)).status_code == 403
    assert client.post("/api/admin/api-keys", json={"name": "   "}, headers=headers).status_code == 422
    assert client.post("/api/admin/api-keys", json={"name": "x" * 65}, headers=headers).status_code == 422
    assert client.patch("/api/admin/api-keys/999", json={"enabled": False}, headers=headers).status_code == 404


def test_cli_creates_admin_resets_password_and_migrated_schema(workdir, monkeypatch):
    db_path = workdir / "cli.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("UPLOAD_DIR", str(workdir / "cli-uploads"))
    monkeypatch.setenv("STORAGE_BASE_DIR", str(workdir))
    monkeypatch.setenv("BCRYPT_ROUNDS", "4")

    assert cli_main(["init-db"]) == 0
    created = cli_main(
        [
            "create-admin",
            "--username",
            "OpsAdmin",
            "--password",
            "CliPassw0rd!",
            "--minecraft-uuid",
            AUTHOR_UUID.replace("-", "").upper(),
        ]
    )
    assert created == 0
    assert cli_main(["create-admin", "--username", "opsadmin", "--password", "OtherPassw0rd!"]) == 1
    assert cli_main(["create-admin", "--username", "x", "--password", "CliPassw0rd!"]) == 2
    assert cli_main(["reset-password", "--username", "ghost", "--password", "AnotherPass123!"]) == 1

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT username, password_hash, role, status, minecraft_uuid, minecraft_verified_at FROM users").fetchall()
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        setting = dict(conn.execute("SELECT key, value FROM system_settings").fetchall())
    assert {"users", "models", "authorizations", "system_settings", "api_keys", "oauth_states", "oauth_login_codes"} <= tables
    assert len(rows) == 1
    username, password_hash, role, status, mc_uuid, verified_at = rows[0]
    assert username == "opsadmin" and role == "admin" and status == "active" and mc_uuid == AUTHOR_UUID
    # CLI 创建的管理员是本地密码账号，不会被误标为微软已验证
    assert verified_at is None
    assert password_hash != "CliPassw0rd!" and verify_password("CliPassw0rd!", password_hash)
    assert setting["auto_approve_authors"] == "false"
    assert setting["microsoft_oauth_enabled"] == "false"
    assert setting["microsoft_client_id"] == "" and setting["microsoft_tenant_id"] == "" and setting["microsoft_redirect_uri"] == ""
    assert setting["microsoft_client_secret_encrypted"] == ""
    assert setting["storage_root"] == "./storage"
    assert (workdir / "storage" / "models").is_dir()
    assert (workdir / "storage" / "covers").is_dir()
    assert (workdir / "storage" / "tmp").is_dir()

    assert cli_main(["reset-password", "--username", "opsadmin", "--password", NEW_PASSWORD]) == 0
    with sqlite3.connect(db_path) as conn:
        new_hash = conn.execute("SELECT password_hash FROM users WHERE username='opsadmin'").fetchone()[0]
    assert new_hash != password_hash and verify_password(NEW_PASSWORD, new_hash) and not verify_password("CliPassw0rd!", new_hash)
