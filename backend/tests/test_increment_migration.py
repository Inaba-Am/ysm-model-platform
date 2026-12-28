"""阶段一增量：旧库迁移脚本/幂等 init_database、增量设置校验、新 API 契约。"""

from __future__ import annotations

import os
import subprocess
import sys

from sqlalchemy import create_engine, inspect, text

from app.config import BACKEND_DIR
from support import bearer


def _legacy_db(workdir, name="legacy_phase1.db"):
    db_path = workdir / name
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, username VARCHAR(64) NOT NULL UNIQUE, "
                "password_hash VARCHAR(255) NOT NULL, minecraft_uuid VARCHAR(36), "
                "minecraft_name VARCHAR(64), minecraft_verified_at DATETIME, "
                "role VARCHAR(16) NOT NULL, status VARCHAR(16) NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE models ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, author_id INTEGER NOT NULL, "
                "name VARCHAR(128) NOT NULL, source_type VARCHAR(16) NOT NULL, download_url TEXT, "
                "local_path TEXT, sha256_hash VARCHAR(64) NOT NULL, file_size BIGINT NOT NULL, "
                "created_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE authorizations ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, model_id INTEGER NOT NULL, "
                "player_uuid VARCHAR(36) NOT NULL, user_id INTEGER, created_at DATETIME NOT NULL, "
                "CONSTRAINT uq_authorization_model_player UNIQUE (model_id, player_uuid))"
            )
        )
        conn.execute(
            text("CREATE TABLE system_settings (key VARCHAR(64) PRIMARY KEY, value TEXT NOT NULL)")
        )
        conn.execute(
            text(
                "INSERT INTO users (username, password_hash, minecraft_uuid, minecraft_name, "
                "minecraft_verified_at, role, status, created_at) VALUES "
                "('legacy_admin', '$2b$04$not.real.hash', NULL, NULL, NULL, 'admin', 'active', "
                "'2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO users (username, password_hash, minecraft_uuid, minecraft_name, "
                "minecraft_verified_at, role, status, created_at) VALUES "
                "('legacy_player', '!oauth!legacy', '123e4567-e89b-12d3-a456-426614174000', "
                "'LegacyPlayer', '2026-01-02 00:00:00', 'player', 'active', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO models (author_id, name, source_type, download_url, local_path, "
                "sha256_hash, file_size, created_at) VALUES "
                "(1, '旧外链模型', 'url', 'https://cdn.example.com/legacy.ysm', NULL, :sha, 123, "
                "'2026-01-03 00:00:00')"
            ),
            {"sha": "a" * 64},
        )
        conn.execute(
            text(
                "INSERT INTO models (author_id, name, source_type, download_url, local_path, "
                "sha256_hash, file_size, created_at) VALUES "
                "(1, '旧上传模型', 'upload', NULL, 'legacy.ysm', :sha, 456, '2026-01-04 00:00:00')"
            ),
            {"sha": "b" * 64},
        )
        conn.execute(
            text(
                "INSERT INTO authorizations (model_id, player_uuid, user_id, created_at) VALUES "
                "(1, '123e4567-e89b-12d3-a456-426614174000', 2, '2026-01-05 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO system_settings (key, value) VALUES "
                "('microsoft_client_id', '11111111-2222-4333-8444-555555555555'), "
                "('storage_root', './storage')"
            )
        )
    return db_path, engine


def test_init_database_upgrades_phase1_models_authorizations_and_backfills_versions(workdir):
    from app.database import init_database

    _db_path, engine = _legacy_db(workdir)
    try:
        init_database(engine)
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"model_versions", "notifications"} <= tables
        model_columns = {c["name"] for c in inspector.get_columns("models")}
        assert {
            "description",
            "version",
            "is_public",
            "cover_image_path",
            "updated_at",
            "status",
            "delete_after",
            "deleted_at",
            "purge_after",
            "purged_at",
        } <= model_columns
        auth_columns = {c["name"] for c in inspector.get_columns("authorizations")}
        assert {"status", "revoke_after", "revoked_at", "purge_after", "purged_at"} <= auth_columns
        assert "deleted_at" in {c["name"] for c in inspector.get_columns("users")}
        with engine.begin() as conn:
            users = conn.execute(text("SELECT username, deleted_at FROM users ORDER BY id")).all()
            assert [u.username for u in users] == ["legacy_admin", "legacy_player"]
            assert all(u.deleted_at is None for u in users)
            models = conn.execute(
                text(
                    "SELECT id, name, description, version, is_public, status, updated_at, created_at "
                    "FROM models ORDER BY id"
                )
            ).all()
            assert len(models) == 2
            assert all(m.description == "" and m.version == "未标注" for m in models)
            assert all((not m.is_public) and m.status == "active" for m in models)
            assert all(m.updated_at == m.created_at for m in models)
            auths = conn.execute(text("SELECT status, revoke_after, revoked_at FROM authorizations")).all()
            assert len(auths) == 1 and auths[0].status == "active" and auths[0].revoke_after is None
            versions = conn.execute(
                text(
                    "SELECT model_id, version, is_current, file_deleted_at, sha256_hash FROM model_versions "
                    "ORDER BY model_id"
                )
            ).all()
            assert [(v.model_id, v.version, v.is_current, v.file_deleted_at) for v in versions] == [
                (1, "未标注", 1, None),
                (2, "未标注", 1, None),
            ]
            # 旧 OAuth / 存储配置不变
            settings = dict(
                conn.execute(text("SELECT key, value FROM system_settings")).all()
            )
            assert settings["microsoft_client_id"] == "11111111-2222-4333-8444-555555555555"
            assert settings["storage_root"] == "./storage"
        # 幂等：重复执行不重复插入版本
        init_database(engine)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM model_versions")).scalar_one() == 2
            assert conn.execute(text("SELECT COUNT(*) FROM models")).scalar_one() == 2
    finally:
        engine.dispose()


def test_migrate_phase2_script_is_idempotent_and_preserves_data(workdir):
    db_path, engine = _legacy_db(workdir, "legacy_script.db")
    engine.dispose()
    env = os.environ.copy()
    env.update(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "SECRET_KEY": "unit-test-secret-key-for-migration-script",
            "STORAGE_BASE_DIR": str(workdir),
        }
    )
    script = BACKEND_DIR / "scripts" / "migrate_phase2.py"
    command = [
        sys.executable,
        "-B",
        str(script),
        "--database-url",
        f"sqlite:///{db_path.as_posix()}",
    ]
    for _ in range(2):
        completed = subprocess.run(
            command,
            cwd=str(BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
        assert "阶段一增量迁移完成" in completed.stdout
        assert "用户 2 · 模型 2 · 授权 1 · 版本记录 2" in completed.stdout
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    try:
        with engine.begin() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 2
            assert conn.execute(text("SELECT COUNT(*) FROM models")).scalar_one() == 2
            assert conn.execute(text("SELECT COUNT(*) FROM authorizations")).scalar_one() == 1
            assert conn.execute(text("SELECT COUNT(*) FROM model_versions")).scalar_one() == 2
    finally:
        engine.dispose()


def test_increment_settings_validation_and_persistence(client, add_user):
    add_user("rootadmin")
    from support import login_token

    headers = bearer(login_token(client, "rootadmin"))
    bad_values = [
        {"model_version_retention_mode": "forever"},
        {"model_version_retention_count": -1},
        {"model_version_retention_days": -1},
        {"max_model_upload_bytes": 0},
        {"max_cover_upload_bytes": 0},
    ]
    for payload in bad_values:
        response = client.put("/api/admin/settings", headers=headers, json=payload)
        assert response.status_code == 422, payload
    saved = client.put(
        "/api/admin/settings",
        headers=headers,
        json={
            "max_model_upload_bytes": 12_345_678,
            "max_cover_upload_bytes": 2_345_678,
            "model_version_retention_mode": "days",
            "model_version_retention_count": 5,
            "model_version_retention_days": 45,
        },
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()
    assert data["max_model_upload_bytes"] == 12_345_678
    assert data["max_cover_upload_bytes"] == 2_345_678
    assert data["model_version_retention_mode"] == "days"
    assert data["model_version_retention_count"] == 5
    assert data["model_version_retention_days"] == 45
    # 保存增量设置不影响 OAuth / 存储设置
    assert data["microsoft_oauth_enabled"] is False and data["microsoft_client_id"] == ""
    assert data["storage_root"] == "./storage"
    again = client.get("/api/admin/settings", headers=headers).json()
    assert again["model_version_retention_days"] == 45


def test_openapi_contains_increment_contract(client):
    spec = client.get("/openapi.json").json()["paths"]
    required = {
        "/api/market/models": {"get"},
        "/api/market/models/{model_id}": {"get"},
        "/api/market/models/{model_id}/claim": {"post"},
        "/api/models/{model_id}": {"get", "patch", "delete"},
        "/api/models/{model_id}/file": {"post"},
        "/api/models/{model_id}/cover": {"post", "delete", "get"},
        "/api/models/{model_id}/versions": {"get"},
        "/api/models/{model_id}/versions/{version_id}/download": {"get"},
        "/api/models/{model_id}/cancel-delete": {"post"},
        "/api/models/{model_id}/authorizations/{authorization_id}/cancel-revoke": {"post"},
        "/api/notifications": {"get"},
        "/api/notifications/unread-count": {"get"},
        "/api/notifications/{notification_id}/read": {"post"},
        "/api/notifications/read-all": {"post"},
        "/api/admin/users/{user_id}": {"patch", "delete"},
        "/api/admin/users/{user_id}/reset-password": {"post"},
        "/api/admin/users/{user_id}/authorizations": {"get"},
        "/api/admin/models": {"get"},
        "/api/admin/models/{model_id}": {"get", "delete"},
        "/api/admin/models/{model_id}/transfer": {"post"},
        "/api/admin/models/{model_id}/takedown": {"post"},
        "/api/admin/models/{model_id}/restore-takedown": {"post"},
        "/api/admin/authorizations/{authorization_id}": {"delete"},
        "/api/admin/authorizations/{authorization_id}/cancel-revoke": {"post"},
        "/api/admin/queues": {"get"},
        "/api/admin/cleanup/run": {"post"},
        "/api/admin/notifications": {"get"},
    }
    for path, methods in required.items():
        assert path in spec, path
        assert methods <= set(spec[path].keys()), (path, spec[path].keys())
