"""部署适配回归：EdgeOne 入口、Neon PostgreSQL 配置 / 迁移、Cloudflare R2 对象存储抽象与本地回退。"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from fastapi import FastAPI, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text
from sqlalchemy.pool import NullPool

from app.config import BACKEND_DIR, DEFAULT_DATABASE_URL, Settings, load_settings, normalize_database_url
from app.database import build_engine, build_session_factory
from app.main import configure_app, create_app
from app.models import Authorization, Model, User, utcnow
from app.security import hash_password
from app.services.object_storage import (
    LocalObjectStorage,
    R2ObjectStorage,
    get_object_storage,
)
from app.services.storage import EmptyUploadError, InvalidUploadError, UploadTooLargeError
from app.services.storage_config import StorageConfigError
from support import (
    AUTHOR_UUID,
    PASSWORD,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login_token,
    make_png,
    make_ysm,
    upload_model,
)

REPO_ROOT = BACKEND_DIR.parent
R2_VALUES = {
    "r2_endpoint": "https://account.r2.cloudflarestorage.com",
    "r2_access_key_id": "TEST_ACCESS_KEY_ONLY",
    "r2_secret_access_key": "TEST_SECRET_KEY_ONLY",
    "r2_bucket": "yes-test-bucket",
}


# ----------------------------- 数据库：SQLite 回退 / Neon 转换 / 连接池 -----------------------------


def test_database_url_normalizes_neon_pooled_and_direct_variants_and_keeps_sqlite_fallback(monkeypatch):
    for raw in (
        "postgres://user:p%40ss@ep-example-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
        "postgresql://user:p%40ss@ep-example-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
        "postgresql+psycopg://user:p%40ss@ep-example-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
        "postgresql+asyncpg://user:p%40ss@ep-example-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
    ):
        normalized = normalize_database_url(raw)
        assert normalized.startswith("postgresql+psycopg://user:p%40ss@ep-example-pooler.us-east-2.aws.neon.tech/neondb?")
        assert normalized.endswith("sslmode=require&channel_binding=require")
        assert "asyncpg" not in normalized

    for key in (
        "DATABASE_URL",
        "DATABASE_URL_UNPOOLED",
        "R2_ENDPOINT",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET",
    ):
        monkeypatch.delenv(key, raising=False)
    sqlite_default = Settings(_env_file=None)
    assert sqlite_default.database_url == DEFAULT_DATABASE_URL
    assert sqlite_default.sqlalchemy_database_url.startswith("sqlite:///")
    assert sqlite_default.is_sqlite is True
    assert Path(sqlite_default.sqlalchemy_database_url[len("sqlite:///"):]).is_absolute()
    assert sqlite_default.r2_enabled is False
    assert sqlite_default.migration_database_url == sqlite_default.sqlalchemy_database_url

    monkeypatch.setenv("DATABASE_URL", "postgres://neon_user:neon_pass@ep-pooler.neon.tech/neondb?sslmode=require")
    pooled = Settings(_env_file=None)
    assert pooled.is_sqlite is False
    assert pooled.sqlalchemy_database_url == "postgresql+psycopg://neon_user:neon_pass@ep-pooler.neon.tech/neondb?sslmode=require"
    # 未单独设置 unpooled 时迁移回退到 DATABASE_URL
    assert pooled.migration_database_url == pooled.sqlalchemy_database_url

    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "postgresql://neon_user:neon_pass@ep-direct.neon.tech/neondb?sslmode=require")
    migration = Settings(_env_file=None)
    assert "ep-pooler" in migration.sqlalchemy_database_url
    assert "ep-direct" in migration.migration_database_url
    assert migration.migration_database_url.startswith("postgresql+psycopg://")

    # 相对 SQLite URL 锚定 backend 目录，仓库根 uvicorn 与 backend 内启动指向同一文件
    relative = Settings(_env_file=None, database_url="sqlite:///./data/yes.db")
    assert relative.sqlalchemy_database_url == f"sqlite:///{(BACKEND_DIR / 'data' / 'yes.db').resolve().as_posix()}"
    assert load_settings(database_url="postgresql://u:p@ep.neon.tech/db").is_sqlite is False


def test_engine_pool_parameters_for_neon_pooled_runtime_and_unpooled_migration(monkeypatch):
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    settings = Settings(
        _env_file=None,
        database_url="postgres://neon_user:neon_pass@ep-pooler.neon.tech/neondb?sslmode=require",
        database_pool_size=2,
        database_max_overflow=3,
        database_pool_recycle_seconds=300,
        database_pool_timeout_seconds=10,
        database_connect_timeout_seconds=10,
    )
    engine = build_engine(settings)
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.pool._pre_ping is True
        assert engine.pool.size() == 2
        assert engine.pool._max_overflow == 3
        assert engine.pool._recycle == 300
        assert engine.pool._timeout == 10
    finally:
        engine.dispose()

    monkeypatch.setenv(
        "DATABASE_URL_UNPOOLED",
        "postgresql://neon_user:neon_pass@ep-direct.neon.tech/neondb?sslmode=require",
    )
    migration_settings = load_settings(_env_file=None, database_url=settings.database_url)
    migration_engine = build_engine(migration_settings, migration=True)
    try:
        assert migration_engine.url.drivername == "postgresql+psycopg"
        assert "ep-direct.neon.tech" in str(migration_engine.url)
        assert isinstance(migration_engine.pool, NullPool)
    finally:
        migration_engine.dispose()


def test_migrate_db_cli_uses_migration_url_and_creates_sqlite_schema_without_printing_secrets(
    tmp_path: Path, monkeypatch, capsys
):
    from app.cli import main as cli_main

    direct_db = tmp_path / "migrate-target.db"
    runtime_db = tmp_path / "runtime-unused.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{runtime_db.as_posix()}")
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", f"sqlite:///{direct_db.as_posix()}")
    assert cli_main(["migrate-db"]) == 0
    output = capsys.readouterr().out
    assert "数据库迁移完成" in output
    assert "unpooled/direct" in output
    assert str(direct_db) not in output and str(runtime_db) not in output
    assert direct_db.is_file()
    engine = build_engine(Settings(_env_file=None, database_url=f"sqlite:///{direct_db.as_posix()}"))
    try:
        tables = set(sa_inspect(engine).get_table_names())
        assert {"users", "models", "model_versions", "authorizations", "system_settings"} <= tables
    finally:
        engine.dispose()


# ----------------------------- R2 存储层与路由集成 -----------------------------


class FakeS3Client:
    """最小 S3/R2 内存替身：记录上传 / HEAD / GET / DELETE / 预签名调用。"""

    def __init__(self):
        self.objects: dict[tuple[str, str], dict] = {}
        self.calls: list[tuple] = []
        self.get_calls: list[tuple[str, str]] = []

    def upload_fileobj(self, fileobj, bucket, key, ExtraArgs=None):
        data = fileobj.read()
        self.calls.append(("upload_fileobj", bucket, key, ExtraArgs))
        self.objects[(bucket, key)] = {"body": data, "content_type": (ExtraArgs or {}).get("ContentType")}

    def head_object(self, Bucket, Key):
        self.calls.append(("head_object", Bucket, Key))
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {"ContentLength": len(self.objects[(Bucket, Key)]["body"])}

    def get_object(self, Bucket, Key):
        self.calls.append(("get_object", Bucket, Key))
        self.get_calls.append((Bucket, Key))
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject")
        item = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(item["body"]), "ContentLength": len(item["body"])}

    def delete_object(self, Bucket, Key):
        self.calls.append(("delete_object", Bucket, Key))
        self.objects.pop((Bucket, Key), None)

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn, HttpMethod=None):
        self.calls.append(("generate_presigned_url", ClientMethod, Params, ExpiresIn))
        assert ClientMethod == "get_object"
        return (
            f"https://r2.example.invalid/{Params['Bucket']}/{Params['Key']}"
            f"?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=fake-signature"
        )


def _add_user(app, username: str, *, role: str = "admin", minecraft_uuid: str | None = None) -> int:
    with app.state.session_factory() as db:
        user = User(
            username=username,
            password_hash=hash_password(PASSWORD, rounds=4),
            role=role,
            status="active",
            minecraft_uuid=minecraft_uuid,
            minecraft_verified_at=utcnow() if minecraft_uuid else None,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id


def test_r2_storage_abstraction_uploads_to_private_bucket_generates_presigned_urls_and_proxies_server_download(
    settings, workdir, monkeypatch
):
    fake = FakeS3Client()
    captured: dict = {}

    def fake_boto_client(service, **kwargs):
        captured.update(kwargs)
        assert service == "s3"
        return fake

    monkeypatch.setattr("boto3.client", fake_boto_client)
    r2_settings = settings.model_copy(update=R2_VALUES)
    app = create_app(r2_settings)
    with TestClient(app) as client:
        # R2 模式不依赖本地 storage 目录，也不在本地磁盘创建它
        assert not (workdir / "storage").exists()
        _add_user(app, "r2admin", role="admin", minecraft_uuid=AUTHOR_UUID)
        _add_user(app, "r2player", role="player", minecraft_uuid=PLAYER1_UUID)
        admin_jwt = login_token(client, "r2admin")
        with app.state.session_factory() as db:
            assert isinstance(get_object_storage(db, r2_settings), R2ObjectStorage)
        admin_settings = client.get("/api/admin/settings", headers=bearer(admin_jwt))
        assert admin_settings.status_code == 200, admin_settings.text
        settings_body = admin_settings.json()
        assert settings_body["storage_root"] == "r2"
        assert settings_body["storage_root_effective"] == f"r2://{R2_VALUES['r2_bucket']}"
        assert settings_body["storage_available_bytes"] is None
        assert settings_body["storage_used_bytes"] == 0
        assert R2_VALUES["r2_access_key_id"] not in admin_settings.text
        assert R2_VALUES["r2_secret_access_key"] not in admin_settings.text
        assert client.put(
            "/api/admin/settings", headers=bearer(admin_jwt), json={"storage_root": "./local-should-not-work"}
        ).status_code == 409
        assert client.post(
            "/api/admin/storage/migrate", headers=bearer(admin_jwt), json={}
        ).status_code == 409
        assert not (workdir / "storage").exists()

        model_payload = make_ysm(b"cloudflare-r2-model-payload")
        response = upload_model(client, admin_jwt, "R2 托管模型", model_payload, wrap=False, is_public=True)
        assert response.status_code == 201, response.text
        model_id = response.json()["id"]
        with app.state.session_factory() as db:
            stored = db.get(Model, model_id)
            model_key = stored.local_path
            assert model_key and model_key.startswith("models/") and model_key.endswith(".ysm")
        bucket = R2_VALUES["r2_bucket"]
        assert (bucket, model_key) in fake.objects
        assert fake.objects[(bucket, model_key)]["body"] == model_payload
        assert fake.objects[(bucket, model_key)]["content_type"] == "application/octet-stream"
        assert captured["endpoint_url"] == R2_VALUES["r2_endpoint"]
        assert captured["region_name"] == "auto"
        assert captured["aws_access_key_id"] == R2_VALUES["r2_access_key_id"]
        assert captured["aws_secret_access_key"] == R2_VALUES["r2_secret_access_key"]
        assert "ACL" not in (fake.calls[-1][-1] if isinstance(fake.calls[-1][-1], dict) else {})

        cover_response = client.post(
            f"/api/models/{model_id}/cover",
            headers=bearer(admin_jwt),
            files={"file": ("cover.png", make_png(), "image/png")},
        )
        assert cover_response.status_code == 200, cover_response.text
        with app.state.session_factory() as db:
            stored = db.get(Model, model_id)
            cover_key = stored.cover_image_path
            assert cover_key and cover_key.startswith("covers/") and cover_key.endswith(".png")
        assert (bucket, cover_key) in fake.objects

        # 普通网页下载 / 封面：私有 R2 桶通过短期预签名 URL 307，不公开桶本身
        web_download = client.get(
            f"/api/models/{model_id}/download", headers=bearer(admin_jwt), follow_redirects=False
        )
        assert web_download.status_code == 307, web_download.text
        location = web_download.headers["location"]
        assert location.startswith(f"https://r2.example.invalid/{bucket}/{model_key}?")
        assert "X-Amz-Expires=300" in location and "X-Amz-Signature=fake-signature" in location
        cover_get = client.get(
            f"/api/models/{model_id}/cover", headers=bearer(admin_jwt), follow_redirects=False
        )
        assert cover_get.status_code == 307
        assert cover_get.headers["location"].startswith(f"https://r2.example.invalid/{bucket}/{cover_key}?")
        assert cover_get.headers.get("cache-control") == "private, max-age=60"
        # 公开市场返回同源相对 cover_url；匿名访客也能拿到公开模型封面的预签名 307（含有效期）
        market_cover = client.get(f"/api/market/models/{model_id}")
        assert market_cover.status_code == 200
        assert market_cover.json()["cover_url"] == f"/api/models/{model_id}/cover"
        anon_cover_redirect = client.get(market_cover.json()["cover_url"], follow_redirects=False)
        assert anon_cover_redirect.status_code == 307
        assert anon_cover_redirect.headers["location"].startswith(
            f"https://r2.example.invalid/{bucket}/{cover_key}?"
        )
        assert "X-Amz-Expires=300" in anon_cover_redirect.headers["location"]

        # 授权 + API Key + Forge 服务端 lookup / 受控下载：服务端模组不跟随重定向，必须由后端代理流返回 200 原始字节
        grant = client.post(
            f"/api/models/{model_id}/authorizations",
            headers=bearer(admin_jwt),
            json={"minecraft_uuid": PLAYER1_UUID},
        )
        assert grant.status_code == 201, grant.text
        # 客户端令牌受控下载：R2 模式下由后端鉴权后 307 到预签名 URL（客户端模组会跟随；跨域不携带令牌头）
        player_jwt = login_token(client, "r2player")
        token_response = client.post(
            "/api/auth/client-tokens", headers=bearer(player_jwt), json={"label": "r2-client"}
        )
        assert token_response.status_code == 201, token_response.text
        client_token = token_response.json()["token"]
        client_download = client.get(
            f"/api/client/models/{model_id}/download",
            headers={"Authorization": f"Bearer {client_token}", "X-Minecraft-UUID": PLAYER1_UUID},
            follow_redirects=False,
        )
        assert client_download.status_code == 307, client_download.text
        assert client_download.headers["location"].startswith(
            f"https://r2.example.invalid/{bucket}/{model_key}?"
        )
        assert client_token not in client_download.headers["location"]
        wrong_uuid_download = client.get(
            f"/api/client/models/{model_id}/download",
            headers={
                "Authorization": f"Bearer {client_token}",
                "X-Minecraft-UUID": "223e4567-e89b-12d3-a456-426614174001",
            },
            follow_redirects=False,
        )
        assert wrong_uuid_download.status_code == 403

        key_response = client.post("/api/admin/api-keys", headers=bearer(admin_jwt), json={"name": "r2-server-mod"})
        assert key_response.status_code == 201, key_response.text
        api_key = key_response.json()["api_key"]
        lookup = client.get(f"/api/server/lookup/{PLAYER1_UUID}", headers={"X-API-Key": api_key})
        assert lookup.status_code == 200, lookup.text
        item = lookup.json()["models"][0]
        assert item["id"] == model_id
        assert item["sha256_hash"] == hashlib.sha256(model_payload).hexdigest()
        assert item["download_url"] == f"/api/server/models/{model_id}/download?player_uuid={PLAYER1_UUID}"
        server_download = client.get(
            item["download_url"], headers={"X-API-Key": api_key}, follow_redirects=False
        )
        assert server_download.status_code == 200, server_download.text
        assert not server_download.is_redirect
        assert "location" not in server_download.headers
        assert server_download.content == model_payload
        assert server_download.headers["x-content-sha256"] == hashlib.sha256(model_payload).hexdigest()
        assert server_download.headers.get("cache-control") == "no-store"
        assert (bucket, model_key) in fake.get_calls
        assert api_key not in server_download.text

        # 删除封面 / 删除模型后清理：R2 对应对象被删除，不触碰本地磁盘
        delete_cover = client.request(
            "DELETE",
            f"/api/models/{model_id}/cover",
            headers=bearer(admin_jwt),
            json=confirmation(str(model_id)),
        )
        assert delete_cover.status_code == 204, delete_cover.text
        assert (bucket, cover_key) not in fake.objects
        assert not (workdir / "storage").exists()

        delete_model = client.request(
            "DELETE",
            f"/api/models/{model_id}?mode=immediate",
            headers=bearer(admin_jwt),
            json=confirmation(str(model_id)),
        )
        assert delete_model.status_code in (200, 204), delete_model.text
        with app.state.session_factory() as db:
            stored = db.get(Model, model_id)
            if stored.status != "deleted":
                stored.status = "deleted"
                stored.deleted_at = utcnow()
            stored.purge_after = utcnow() - timedelta(days=1)
            db.commit()
        cleanup = client.post("/api/admin/cleanup/run", headers=bearer(admin_jwt), json=confirmation("清理"))
        assert cleanup.status_code == 200, cleanup.text
        assert (bucket, model_key) not in fake.objects
        assert not (workdir / "storage").exists()


def test_r2_object_storage_validates_streamed_uploads_and_real_boto3_presign_is_private(tmp_path, monkeypatch):
    fake = FakeS3Client()
    r2_settings = Settings(_env_file=None, **R2_VALUES, r2_presign_ttl_seconds=120)
    storage = R2ObjectStorage(r2_settings, client=fake)
    bucket = R2_VALUES["r2_bucket"]

    async def run_checks():
        valid = UploadFile(file=io.BytesIO(make_ysm(b"streamed")), filename="valid.ysm")
        stored = await storage.store_model(valid, 1024)
        assert stored.file_size == len(make_ysm(b"streamed"))
        assert stored.sha256 == hashlib.sha256(make_ysm(b"streamed")).hexdigest()
        assert (bucket, f"models/{stored.stored_name}") in fake.objects

        bad = UploadFile(file=io.BytesIO(b"not-a-ysm"), filename="bad.ysm")
        with pytest.raises(InvalidUploadError):
            await storage.store_model(bad, 1024)
        too_large = UploadFile(file=io.BytesIO(make_ysm(b"x" * 100)), filename="large.ysm")
        with pytest.raises(UploadTooLargeError):
            await storage.store_model(too_large, 32)
        empty = UploadFile(file=io.BytesIO(b""), filename="empty.ysm")
        with pytest.raises(EmptyUploadError):
            await storage.store_model(empty, 1024)
        bad_cover = UploadFile(file=io.BytesIO(b"not-an-image"), filename="bad.png")
        with pytest.raises(InvalidUploadError):
            await storage.store_cover(bad_cover, 1024)
        good_cover = UploadFile(file=io.BytesIO(make_png()), filename="good.png")
        cover = await storage.store_cover(good_cover, 1024)
        assert (bucket, f"covers/{cover.stored_name}") in fake.objects
        assert cover.content_type == "image/png"
        # 只有合法上传进入 R2；失败上传不产生残留对象
        assert len(fake.objects) == 2

    asyncio.run(run_checks())

    url = storage.presigned_download_url("models/example.ysm", expires_in=120)
    assert url and "yes-test-bucket" in url and "models/example.ysm" in url
    assert "X-Amz-Signature=fake-signature" in url
    assert storage.presigned_download_url("../outside.ysm") is None
    assert storage.presigned_download_url("legacy-bare.ysm") is None
    assert storage.presigned_download_url("models/../covers/x.png") is None
    assert storage.delete("../outside.ysm") is None
    assert not any(call[0] == "delete_object" for call in fake.calls if len(call) == 3 and call[2] == "../outside.ysm")

    # 真实 boto3 生成预签名 URL（离线，不发网络请求）：路径仅含模型 key，不公开桶，短时有效
    real = R2ObjectStorage(r2_settings)
    real_url = real.presigned_download_url("models/real-key.ysm")
    assert real_url is not None and real_url.startswith("https://account.r2.cloudflarestorage.com/")
    assert "yes-test-bucket/models/real-key.ysm" in real_url
    assert "X-Amz-Expires=120" in real_url and "X-Amz-Signature=" in real_url
    assert R2_VALUES["r2_access_key_id"] in real_url and R2_VALUES["r2_secret_access_key"] not in real_url
    assert real.presigned_download_url("../secret") is None

    partial = r2_settings.model_copy(update={"r2_bucket": ""})
    assert partial.r2_partial is True and partial.r2_enabled is False
    with pytest.raises(StorageConfigError):
        get_object_storage(None, partial)  # type: ignore[arg-type]


def test_local_storage_fallback_is_default_and_serves_downloads_as_bytes(settings, workdir):
    local_settings = settings.model_copy(
        update={"r2_endpoint": "", "r2_access_key_id": "", "r2_secret_access_key": "", "r2_bucket": ""}
    )
    app = create_app(local_settings)
    with TestClient(app) as client:
        _add_user(app, "localadmin", role="admin", minecraft_uuid=AUTHOR_UUID)
        token = login_token(client, "localadmin")
        with app.state.session_factory() as db:
            backend = get_object_storage(db, local_settings)
            assert isinstance(backend, LocalObjectStorage)
            assert backend.kind == "local"
        payload = make_ysm(b"local-fallback")
        response = upload_model(client, token, "本地回退模型", payload, wrap=False)
        assert response.status_code == 201, response.text
        model_id = response.json()["id"]
        with app.state.session_factory() as db:
            stored = db.get(Model, model_id)
            key = stored.local_path
            assert key and key.startswith("models/")
        assert (workdir / "storage" / key).is_file()
        assert (workdir / "storage" / key).read_bytes() == payload
        download = client.get(f"/api/models/{model_id}/download", headers=bearer(token), follow_redirects=False)
        assert download.status_code == 200
        assert download.content == payload
        assert "location" not in download.headers


# ----------------------------- 启动 / CORS / EdgeOne 入口唯一性 -----------------------------


def test_partial_r2_configuration_fails_startup_and_default_local_layout_remains(settings, workdir):
    partial_settings = settings.model_copy(update={"r2_endpoint": "https://account.r2.cloudflarestorage.com"})
    app = create_app(partial_settings)
    with pytest.raises(RuntimeError, match="R2 存储配置不完整"):
        with TestClient(app):
            pass
    assert not (workdir / "storage").exists()

    default_app = create_app(settings)
    with TestClient(default_app) as client:
        assert client.get("/api/health").status_code == 200
        assert (workdir / "storage" / "models").is_dir()
        with default_app.state.session_factory() as db:
            assert isinstance(get_object_storage(db, settings), LocalObjectStorage)


def test_cors_allows_configured_frontend_origins_and_is_off_for_same_origin_default(settings):
    default_app = create_app(settings)
    with TestClient(default_app) as client:
        response = client.get("/api/health", headers={"Origin": "https://frontend.example"})
        assert "access-control-allow-origin" not in response.headers

    cors_settings = settings.model_copy(update={"cors_allow_origins": "https://frontend.example, https://admin.example/"})
    cors_app = create_app(cors_settings)
    with TestClient(cors_app) as client:
        response = client.get("/api/health", headers={"Origin": "https://frontend.example"})
        assert response.headers.get("access-control-allow-origin") == "https://frontend.example"
        assert "access-control-allow-credentials" not in response.headers
        preflight = client.options(
            "/api/server/lookup/123e4567-e89b-12d3-a456-426614174000",
            headers={
                "Origin": "https://frontend.example",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization,x-api-key,x-minecraft-uuid",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == "https://frontend.example"
        allowed = preflight.headers.get("access-control-allow-headers", "").lower()
        assert "x-api-key" in allowed and "x-minecraft-uuid" in allowed
        denied = client.get("/api/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in denied.headers


def test_only_one_edgeone_fastapi_entry_literal_and_cloud_function_exposes_existing_routes(monkeypatch, workdir):
    ignored_parts = {".venv", ".test_runs", "__pycache__", "build", "run", ".gradle", "node_modules", ".tools", ".smoke"}
    # 拆分字面量，避免测试文件本身被 EdgeOne 入口扫描误识别为额外的入口
    literal = "app = " + "FastAPI("
    hits: list[Path] = []
    for path in REPO_ROOT.rglob("*.py"):
        if any(part in ignored_parts for part in path.parts):
            continue
        try:
            text_content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if literal in text_content:
            hits.append(path.relative_to(REPO_ROOT))
    assert hits == [Path("cloud-functions") / "[[default]].py"]

    entry_path = REPO_ROOT / "cloud-functions" / "[[default]].py"
    requirements = (REPO_ROOT / "cloud-functions" / "requirements.txt").read_text(encoding="utf-8")
    for dependency in ("fastapi", "uvicorn", "SQLAlchemy", "psycopg", "boto3"):
        assert dependency in requirements
    edgeone = json.loads((REPO_ROOT / "edgeone.json").read_text(encoding="utf-8"))
    includes = edgeone["cloudFunctions"]["python"]["includeFiles"]
    assert "backend/app/**" in includes
    assert "cloud-functions/backend/app/**" in includes
    assert edgeone["cloudFunctions"]["python"]["maxDuration"] == 120

    # EdgeOne Python 运行时只自动打包 cloud-functions/ 内的辅助模块；校验部署镜像与 backend/app 完全一致
    source_app = REPO_ROOT / "backend" / "app"
    mirror_app = REPO_ROOT / "cloud-functions" / "backend" / "app"
    source_files = {
        path.relative_to(source_app)
        for path in source_app.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}
    }
    mirror_files = {
        path.relative_to(mirror_app)
        for path in mirror_app.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}
    }
    assert mirror_files == source_files
    for rel in source_files:
        assert (mirror_app / rel).read_bytes() == (source_app / rel).read_bytes(), str(rel)
    for static_name in ("index.html", "app.js", "styles.css", "cover-placeholder.svg"):
        assert (mirror_app / "static" / static_name).is_file()

    spec = importlib.util.spec_from_file_location("yes_edgeone_default_entry", entry_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert isinstance(module.app, FastAPI)
    paths = {getattr(route, "path", "") for route in module.app.routes}
    schema_paths = set(module.app.openapi()["paths"])
    assert {
        "/api/health",
        "/api/models",
        "/api/models/upload",
        "/api/market/models",
        "/api/server/lookup/{minecraft_uuid}",
        "/api/server/models/{model_id}/download",
        "/api/client/models/{model_id}/download",
        "/api/admin/settings",
    } <= schema_paths
    assert "/admin" in paths
    assert module.app.state.settings is not None
    assert module.app.state.session_factory is not None

    # 模拟 EdgeOne 构建产物：cloud-functions 根内容被铺到函数根（[[default]].py 在根，backend/app 作为辅助模块）
    package_root = workdir / "edgeone_package"
    shutil.copytree(REPO_ROOT / "cloud-functions", package_root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    packaged_entry = package_root / "[[default]].py"
    assert (package_root / "backend" / "app" / "main.py").is_file()
    assert (package_root / "backend" / "app" / "static" / "index.html").is_file()
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import importlib.util, pathlib, sys; "
                "p = pathlib.Path('[[default]].py'); "
                "spec = importlib.util.spec_from_file_location('edgeone_packaged_entry', p); "
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
                "paths = {getattr(r, 'path', '') for r in m.app.routes}; "
                "assert '/admin' in paths; "
                "assert '/api/health' in set(m.app.openapi()['paths']); "
                "assert pathlib.Path(m._backend_main.STATIC_DIR).resolve().parts[-3:] == ('backend', 'app', 'static'); "
                "print('PACKAGED_ENTRY_OK')"
            ),
        ],
        cwd=package_root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert probe.returncode == 0, probe.stdout + "\n" + probe.stderr
    assert "PACKAGED_ENTRY_OK" in probe.stdout

    root_main = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
    assert literal not in root_main
    assert "from backend.app.main import app" in root_main

    # 本地 uvicorn main:app 与云函数入口共用同一装配逻辑（路由数量一致）
    local_spec = importlib.util.spec_from_file_location("yes_repo_root_main", REPO_ROOT / "main.py")
    assert local_spec and local_spec.loader
    local_module = importlib.util.module_from_spec(local_spec)
    local_spec.loader.exec_module(local_module)
    assert isinstance(local_module.app, FastAPI)
    assert set(local_module.app.openapi()["paths"]) == schema_paths
    assert {getattr(route, "path", "") for route in local_module.app.routes} == paths


def test_edgeone_requirements_pin_boto3_botocore_and_bundle_docs_runtime_fallback():
    cloud_requirements = (REPO_ROOT / "cloud-functions" / "requirements.txt").read_text(encoding="utf-8")
    requirement_lines = [
        line.strip() for line in cloud_requirements.splitlines() if line.strip() and not line.strip().startswith("#")
    ]
    for expected in ("boto3==1.35.99", "botocore==1.35.99", "s3transfer==0.10.4"):
        assert expected in requirement_lines, expected
    assert not any(line.startswith("boto3==") and line != "boto3==1.35.99" for line in requirement_lines)
    assert not any(line.startswith("botocore==") and line != "botocore==1.35.99" for line in requirement_lines)
    local_requirements = (REPO_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    for expected in ("boto3==1.35.99", "botocore==1.35.99", "s3transfer==0.10.4"):
        assert expected in local_requirements

    edgeone = json.loads((REPO_ROOT / "edgeone.json").read_text(encoding="utf-8"))
    includes = edgeone["cloudFunctions"]["python"]["includeFiles"]
    assert "cloud-functions/vendor/**" in includes
    vendor_root = REPO_ROOT / "cloud-functions" / "vendor"
    botocore_docs = vendor_root / "botocore_extra" / "runtime_docs"
    boto3_docs = vendor_root / "boto3_extra" / "runtime_docs"
    for relative in (
        "__init__.py",
        "docstring.py",
        "service.py",
        "bcdoc/__init__.py",
        "bcdoc/docstringparser.py",
        "bcdoc/restdoc.py",
        "bcdoc/style.py",
    ):
        assert (botocore_docs / relative).is_file(), relative
    for relative in ("__init__.py", "docstring.py", "resource.py", "service.py"):
        assert (boto3_docs / relative).is_file(), relative
    # translator.py 仅用于 Sphinx 文档构建并依赖 docutils/sphinx，不进入运行时 fallback
    assert not (botocore_docs / "translator.py").exists()
    assert (vendor_root / "botocore_extra" / "README.txt").is_file()
    assert (vendor_root / "boto3_extra" / "README.txt").is_file()
    # EdgeOne 构建器可能裁剪名为 docs 的目录：vendor 中不得出现 docs 目录，入口运行时会临时物化
    assert not [p for p in vendor_root.rglob("docs") if p.is_dir()]
    entry = (REPO_ROOT / "cloud-functions" / "[[default]].py").read_text(encoding="utf-8")
    assert "_ensure_optional_dependency_docs()" in entry
    assert '("botocore", "botocore_extra"), ("boto3", "boto3_extra")' in entry
    assert "[edgeone-bootstrap]" in entry and "vendor_found=" in entry and "injected=" in entry


def test_backend_app_imports_without_boto3_or_botocore_for_lazy_r2_loading():
    # 方向 B：模块顶层不再导入 boto3/botocore；即使运行环境完全缺少这两个依赖，Web 入口也能加载
    script = (
        "import sys\n"
        "class BlockBoto:\n"
        "    def find_spec(self, fullname, path=None, target=None):\n"
        "        if fullname.split('.')[0] in ('boto3', 'botocore'):\n"
        "            raise ModuleNotFoundError(f'No module named {fullname!r}')\n"
        "        return None\n"
        "sys.meta_path.insert(0, BlockBoto())\n"
        "import backend.app.main as m\n"
        "assert 'boto3' not in sys.modules and 'botocore' not in sys.modules\n"
        "assert '/api/health' in set(m.app.openapi()['paths'])\n"
        "assert '/admin' in {getattr(r, 'path', '') for r in m.app.routes}\n"
        "print('LAZY_BOTO_OK')\n"
    )
    probe = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert probe.returncode == 0, probe.stdout + "\n" + probe.stderr
    assert "LAZY_BOTO_OK" in probe.stdout
    storage_source = (REPO_ROOT / "backend" / "app" / "services" / "object_storage.py").read_text(encoding="utf-8")
    top_lines = storage_source.splitlines()[:60]
    assert not any(line.strip().startswith(("import boto3", "from botocore")) for line in top_lines)
    mirror_source = (REPO_ROOT / "cloud-functions" / "backend" / "app" / "services" / "object_storage.py").read_text(
        encoding="utf-8"
    )
    assert mirror_source == storage_source


def test_edgeone_static_bundle_fallback_serves_admin_when_non_py_static_files_are_missing(workdir: Path):
    package_root = workdir / "edgeone_static_missing"
    shutil.copytree(
        REPO_ROOT / "cloud-functions",
        package_root,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    static_dir = package_root / "backend" / "app" / "static"
    removed = []
    for path in list(static_dir.rglob("*")):
        if path.is_file() and path.suffix != ".py":
            removed.append(path.name)
            path.unlink()
    assert set(removed) == {"index.html", "app.js", "styles.css", "cover-placeholder.svg"}
    assert not any(path.is_file() for path in static_dir.rglob("*"))
    assert (package_root / "vendor" / "edgeone_static_bundle.py").is_file()

    env = dict(os.environ)
    env.update(
        {
            "DATABASE_URL": f"sqlite:///{(workdir / 'static-fallback.db').as_posix()}",
            "STORAGE_BASE_DIR": str(workdir),
            "UPLOAD_DIR": str(workdir / "legacy-uploads"),
            "CLEANUP_BACKGROUND_ENABLED": "false",
            "DEV_TEST_LOGIN_ENABLED": "false",
            "SEED_TEST_ACCOUNTS": "false",
        }
    )
    static_sizes = {
        name: (REPO_ROOT / "backend" / "app" / "static" / name).stat().st_size
        for name in ("index.html", "app.js", "styles.css", "cover-placeholder.svg")
    }
    asset_checks = (
        f"[('/admin/', {static_sizes['index.html']}), ('/admin/index.html', {static_sizes['index.html']}), "
        f"('/admin/app.js', {static_sizes['app.js']}), ('/admin/styles.css', {static_sizes['styles.css']}), "
        f"('/admin/cover-placeholder.svg', {static_sizes['cover-placeholder.svg']})]"
    )
    script = (
        "import importlib.util, pathlib\n"
        "from fastapi.testclient import TestClient\n"
        "p = pathlib.Path('[[default]].py')\n"
        "spec = importlib.util.spec_from_file_location('edgeone_static_missing_entry', p)\n"
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
        "with TestClient(m.app) as c:\n"
        "    assert c.get('/api/health').status_code == 200\n"
        "    redirect = c.get('/admin', follow_redirects=False)\n"
        "    assert redirect.status_code == 307 and redirect.headers['location'].endswith('/admin/')\n"
        f"    for path, size in {asset_checks}:\n"
        "        r = c.get(path, follow_redirects=False)\n"
        "        assert r.status_code == 200, (path, r.status_code, r.text[:100])\n"
        "        assert len(r.content) == size, (path, len(r.content))\n"
        "    assert '<title>YSM' in c.get('/admin/').text\n"
        "    print('ADMIN_STATIC_FALLBACK_OK', m._backend_main.STATIC_DIR)\n"
    )
    probe = subprocess.run(
        [sys.executable, "-c", script],
        cwd=package_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert probe.returncode == 0, probe.stdout + "\n" + probe.stderr
    assert "ADMIN_STATIC_FALLBACK_OK" in probe.stdout
    assert "static_bundle_found=true" in probe.stdout and "materialized=true" in probe.stdout
    assert "static_dir_source=python_bundle" in probe.stdout
    # 正常本地 /admin 挂载行为（含无尾斜杠重定向）在仓库源目录下同样可用
    assert (REPO_ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8").find('RedirectResponse(url="/admin/")') >= 0
