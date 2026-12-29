"""存储设置与迁移回归：路径校验、固定目录、相对 local_path、复制校验切换、失败回滚、旧版兼容。"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import BACKEND_DIR
from app.models import Model, SystemSetting
from app.services import storage_migration as migration_module
from app.services.storage_config import APP_DIR, STATIC_DIR
from support import AUTHOR_UUID, bearer, confirmation, login_token, upload_model, ysm_bytes


def _admin(client, add_user) -> tuple[int, dict[str, str]]:
    user_id = add_user("rootadmin")
    return user_id, bearer(login_token(client, "rootadmin"))


def _default_root(settings) -> Path:
    return (settings.storage_base_dir / "storage").resolve()


def _setting(db, key: str) -> str:
    row = db.get(SystemSetting, key)
    return row.value if row is not None else ""


def _insert_legacy_upload(app, author_id: int, filename: str, content: bytes, name: str = "旧版上传模型") -> int:
    settings = app.state.settings
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    (settings.upload_dir / filename).write_bytes(content)
    with app.state.session_factory() as db:
        model = Model(
            author_id=author_id,
            name=name,
            source_type="upload",
            download_url=None,
            local_path=filename,
            sha256_hash=hashlib.sha256(content).hexdigest(),
            file_size=len(content),
        )
        db.add(model)
        db.commit()
        db.refresh(model)
        return model.id


def _force_purge(app, client, headers, model_ids) -> None:
    """把软删除模型的清理宽限期调到过去，再通过管理员队列执行清理。"""

    from datetime import timedelta

    from app.models import utcnow

    with app.state.session_factory() as db:
        for model_id in model_ids:
            model = db.get(Model, model_id)
            model.purge_after = utcnow() - timedelta(days=1)
        db.commit()
    response = client.post("/api/admin/cleanup/run", headers=headers, json=confirmation("清理"))
    assert response.status_code == 200, response.text


# ----------------------------- 默认值 / 权限 / 路径校验 -----------------------------


def test_storage_defaults_subdirs_stats_and_admin_only(app, client, settings, add_user):
    headers = _admin(client, add_user)[1]
    data = client.get("/api/admin/settings", headers=headers).json()
    root = _default_root(settings)
    assert data["storage_root"] == "./storage"
    assert data["storage_root_effective"] == str(root)
    assert isinstance(data["storage_available_bytes"], int) and data["storage_available_bytes"] >= 0
    assert data["storage_used_bytes"] == 0
    assert data["storage_legacy_file_count"] == 0
    for name in ("models", "covers", "tmp"):
        assert (root / name).is_dir()
    # 探测写入的临时文件全部清理
    assert list(root.rglob(".yes-write-test-*")) == []
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == "./storage"

    # 仅管理员可读写设置
    add_user("author_x", role="author", minecraft_uuid=AUTHOR_UUID)
    author_headers = bearer(login_token(client, "author_x"))
    add_user("player_x", role="player", minecraft_uuid="123e4567-e89b-12d3-a456-426614174000")
    player_headers = bearer(login_token(client, "player_x"))
    for bad_headers in (author_headers, player_headers):
        assert client.get("/api/admin/settings", headers=bad_headers).status_code == 403
        assert client.put("/api/admin/settings", headers=bad_headers, json={"storage_root": str(settings.storage_base_dir / "hacked")}).status_code == 403
    assert client.put("/api/admin/settings", json={"storage_root": str(settings.storage_base_dir / "nope")}).status_code == 401
    # 数据库路径不在后台修改：未知字段直接 422
    assert client.put("/api/admin/settings", headers=headers, json={"database_url": "sqlite:///C:/hacked.db"}).status_code == 422
    assert client.put("/api/admin/settings", headers=headers, json={"storage_root": str(settings.storage_base_dir / "ok"), "database_url": "x"}).status_code == 422
    assert not (settings.storage_base_dir / "hacked").exists() and not (settings.storage_base_dir / "ok").exists()


def test_storage_root_normalization_auto_create_and_stats(app, client, settings, add_user):
    headers = _admin(client, add_user)[1]
    # 相对路径锚定 backend（测试中为 storage_base_dir），保存为规范化绝对路径
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": "./custom/./deep/store"})
    assert resp.status_code == 200, resp.text
    target = (settings.storage_base_dir / "custom" / "deep" / "store").resolve()
    data = resp.json()
    assert data["storage_root"] == str(target)
    assert data["storage_root_effective"] == str(target)
    for name in ("models", "covers", "tmp"):
        assert (target / name).is_dir()
    assert list(target.rglob(".yes-write-test-*")) == []
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == str(target)

    # 绝对路径、含冗余片段的路径规范化
    abs_target = (settings.storage_base_dir / "absolute-store").resolve()
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": str(abs_target) + os.sep})
    assert resp.status_code == 200 and resp.json()["storage_root_effective"] == str(abs_target)
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": "./normal/./child/../child/sub"})
    # 含 .. 一律拒绝，即使最终仍位于允许范围
    assert resp.status_code == 422 and ".." in resp.json()["detail"]
    assert not (settings.storage_base_dir / "normal").exists()

    # 空字符串表示回到默认 ./storage
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": "   "})
    assert resp.status_code == 200 and resp.json()["storage_root"] == str(_default_root(settings))


def test_storage_root_rejects_traversal_protected_system_static_and_bad_targets(app, client, settings, add_user):
    headers = _admin(client, add_user)[1]
    original = client.get("/api/admin/settings", headers=headers).json()

    bad_paths = [
        "../escape",
        "nested/../../escape",
        str(settings.storage_base_dir / "x" / ".." / "escape"),
        "bad\x00path",
        "bad\npath",
        "~",
        "~/yes-storage",
    ]
    for bad in bad_paths:
        resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": bad})
        assert resp.status_code == 422, (bad, resp.text)

    protected = [
        str(BACKEND_DIR),
        str(APP_DIR),
        str(STATIC_DIR),
        str(STATIC_DIR / "storage"),
        str(APP_DIR / "storage"),
        str(BACKEND_DIR / ".venv"),
        str(BACKEND_DIR / ".venv" / "store"),
        str(Path.home()),
        str(Path.home() / ".ssh"),
    ]
    if os.name == "nt":
        drive = os.environ.get("SystemDrive") or "C:"
        system_root = Path(os.environ.get("SystemRoot") or f"{drive}\\Windows").resolve(strict=False)
        program_files = Path(os.environ.get("ProgramFiles") or f"{drive}\\Program Files").resolve(strict=False)
        program_files_x86 = Path(os.environ.get("ProgramFiles(x86)") or f"{drive}\\Program Files (x86)").resolve(strict=False)
        program_data = Path(os.environ.get("ProgramData") or f"{drive}\\ProgramData").resolve(strict=False)
        protected += [
            str(Path(drive + "\\")),
            str(system_root),
            str(system_root / "System32"),
            str(system_root / "yes-storage-test"),
            str(program_files / "YESStorageTest"),
            str(program_files_x86 / "YESStorageTest"),
            str(program_data / "YESStorageTest"),
        ]
    else:
        protected += ["/", "/etc", "/etc/yes", "/usr", "/bin", "/boot", "/root", "/var", "/opt"]
    for bad in protected:
        resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": bad})
        assert resp.status_code == 422, (bad, resp.text)
        assert "storage_root" in resp.json()["detail"]

    # 路径已存在但不是目录
    not_dir = settings.storage_base_dir / "not-a-directory"
    not_dir.write_text("file", encoding="utf-8")
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": str(not_dir)})
    assert resp.status_code == 422 and "不是目录" in resp.json()["detail"]

    # 固定子目录名被同名文件占用 → 拒绝
    conflict = settings.storage_base_dir / "conflict-store"
    conflict.mkdir()
    (conflict / "models").write_text("i am a file", encoding="utf-8")
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": str(conflict)})
    assert resp.status_code == 422 and "固定子目录 models" in resp.json()["detail"]

    # 父路径是普通文件导致无法创建
    parent_file = settings.storage_base_dir / "parent-file"
    parent_file.write_text("x", encoding="utf-8")
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": str(parent_file / "child")})
    assert resp.status_code == 422 and "无法创建" in resp.json()["detail"]

    # 所有非法保存均不改变当前配置，也没遗留探测文件
    current = client.get("/api/admin/settings", headers=headers).json()
    assert current["storage_root_effective"] == original["storage_root_effective"]
    assert list((_default_root(settings)).rglob(".yes-write-test-*")) == []
    # 迁移入口复用同一校验
    migrate_bad = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(system_root / "nope") if os.name == "nt" else "/etc/yes"})
    assert migrate_bad.status_code == 422
    assert client.post("/api/admin/storage/migrate", headers=headers, json={"unknown": 1}).status_code == 422


def test_storage_usage_stats_track_upload_and_delete(app, client, settings, add_user):
    headers = _admin(client, add_user)[1]
    content = ysm_bytes(b"usage-stats-content" * 100)
    created = upload_model(client, headers["Authorization"].split(" ", 1)[1], "统计模型", content)
    assert created.status_code == 201
    data = client.get("/api/admin/settings", headers=headers).json()
    assert data["storage_used_bytes"] == len(content)
    assert isinstance(data["storage_available_bytes"], int)
    assert client.request("DELETE", f"/api/models/{created.json()['id']}", headers=headers, json=confirmation(str(created.json()['id']))).status_code == 204
    # 软删除：7 天宽限期内文件仍保留占用，定时清理后才归零
    assert client.get("/api/admin/settings", headers=headers).json()["storage_used_bytes"] == len(content)
    _force_purge(app, client, headers, [created.json()["id"]])
    assert client.get("/api/admin/settings", headers=headers).json()["storage_used_bytes"] == 0


# ----------------------------- 修改根目录：需迁移 → 复制校验 → 切换 -----------------------------


def test_changing_root_with_uploads_requires_migration_and_completes_atomically(app, client, settings, add_user):
    admin_id, headers = _admin(client, add_user)
    content_a = ysm_bytes(b"MODEL-ALPHA-" + bytes(range(256)) * 8)
    content_b = ysm_bytes(b"MODEL-BETA-" + bytes(range(200)) * 5)
    a = upload_model(client, headers["Authorization"].split(" ", 1)[1], "模型 A", content_a).json()
    b = upload_model(client, headers["Authorization"].split(" ", 1)[1], "模型 B · 改名", content_b).json()
    external = client.post(
        "/api/models",
        headers=headers,
        json={"name": "外链模型不迁移", "url": "https://cdn.example.com/external.ysm", "sha256_hash": "e" * 64, "file_size": 9999, "is_public": False},
    )
    assert external.status_code == 201
    external = external.json()
    old_root = _default_root(settings)
    target = (settings.storage_base_dir / "new-volume" / "yes-storage").resolve()
    with app.state.session_factory() as db:
        before_paths = {m.id: m.local_path for m in db.scalars(select(Model).where(Model.source_type == "upload"))}
        assert set(before_paths) == {a["id"], b["id"]}
        assert all(p.startswith("models/") and not Path(p).is_absolute() for p in before_paths.values())
    for model_id, rel in before_paths.items():
        assert (old_root / rel).is_file()

    # 1) 直接 PUT 新路径 → 409 提示迁移，配置不变、旧文件不动
    resp = client.put("/api/admin/settings", headers=headers, json={"storage_root": str(target)})
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "storage_migration_required"
    assert detail["current_root"] == str(old_root) and detail["target_root"] == str(target)
    assert detail["file_count"] == 2 and detail["total_bytes"] == len(content_a) + len(content_b)
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == "./storage"
        for m in db.scalars(select(Model)):
            if m.id in before_paths:
                assert m.local_path == before_paths[m.id]
    for rel in before_paths.values():
        assert (old_root / rel).is_file()
    # 只是探测校验创建了空目录，未复制任何模型
    assert not (target / "models" / Path(next(iter(before_paths.values()))).name).exists()

    # 用户取消迁移：不调用迁移接口，旧配置保持
    still_old = client.get("/api/admin/settings", headers=headers).json()
    assert still_old["storage_root_effective"] == str(old_root)

    # 2) 确认迁移
    migrated = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": detail["target_root"]})
    assert migrated.status_code == 200, migrated.text
    result = migrated.json()
    assert result["previous_root"] == str(old_root) and result["new_root"] == str(target)
    assert result["files_total"] == 2 and result["files_copied"] == 2 and result["files_reused"] == 0
    assert result["legacy_migrated"] == 0 and result["bytes_copied"] == len(content_a) + len(content_b)
    assert result["old_files_retained"] is True
    # 数据库：配置切换、local_path 仍为相对 storage_root 的 models/...、外链模型完全不变
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == str(target)
        for model_id, rel in before_paths.items():
            row = db.get(Model, model_id)
            assert row.local_path == rel and not Path(row.local_path).is_absolute()
            assert ".." not in Path(row.local_path).parts
        ext_row = db.get(Model, external["id"])
        assert ext_row.source_type == "url" and ext_row.local_path is None
        assert ext_row.download_url == "https://cdn.example.com/external.ysm" and ext_row.sha256_hash == "e" * 64 and ext_row.file_size == 9999
    # 文件：新目录内容一致；旧目录副本保留
    for model_id, rel in before_paths.items():
        assert (target / rel).read_bytes() == (old_root / rel).read_bytes()
        assert (old_root / rel).is_file()
    # 下载继续可用，并读取新目录内容
    for model_id, expected in ((a["id"], content_a), (b["id"], content_b)):
        dl = client.get(f"/api/models/{model_id}/download", headers=headers)
        assert dl.status_code == 200 and dl.content == expected
    ext_dl = client.get(f"/api/models/{external['id']}/download", headers=headers, follow_redirects=False)
    assert ext_dl.status_code == 307 and ext_dl.headers["location"] == "https://cdn.example.com/external.ysm"
    stats = client.get("/api/admin/settings", headers=headers).json()
    assert stats["storage_root"] == str(target) and stats["storage_root_effective"] == str(target)
    assert stats["storage_used_bytes"] == len(content_a) + len(content_b)
    assert stats["storage_legacy_file_count"] == 0 and isinstance(stats["storage_available_bytes"], int)

    # 3) 幂等重试：目标文件已存在且校验通过 → 全部复用、不重写
    again = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(target)})
    assert again.status_code == 200
    assert again.json()["files_copied"] == 0 and again.json()["files_reused"] == 2 and again.json()["bytes_copied"] == 0

    # 4) 后续新上传写入新根目录；删除只清理新目录文件
    new_content = ysm_bytes(b"AFTER-MIGRATION-UPLOAD")
    new_model = upload_model(client, headers["Authorization"].split(" ", 1)[1], "迁移后新上传", new_content)
    assert new_model.status_code == 201
    with app.state.session_factory() as db:
        new_rel = db.get(Model, new_model.json()["id"]).local_path
    assert new_rel.startswith("models/") and (target / new_rel).is_file() and not (old_root / new_rel).exists()
    assert client.request("DELETE", f"/api/models/{new_model.json()['id']}", headers=headers, json=confirmation(str(new_model.json()['id']))).status_code == 204
    assert (target / new_rel).is_file()  # 软删除宽限期内
    _force_purge(app, client, headers, [new_model.json()["id"]])
    assert not (target / new_rel).exists()


def test_migration_target_conflict_and_source_corruption_keep_old_config_then_retry_succeeds(app, client, settings, add_user, monkeypatch):
    _, headers = _admin(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    good_content = ysm_bytes(b"GOOD-MODEL-CONTENT")
    bad_content = ysm_bytes(b"BROKEN-MODEL-CONTENT")
    good = upload_model(client, token, "好文件", good_content).json()
    bad = upload_model(client, token, "待损坏文件", bad_content).json()
    old_root = _default_root(settings)
    with app.state.session_factory() as db:
        paths_before = {m.id: m.local_path for m in db.scalars(select(Model).where(Model.source_type == "upload"))}
        stored_before = {k: _setting(db, "storage_root") for k in ("storage_root",)}
    assert stored_before["storage_root"] == "./storage"

    # ---- 失败场景 1：目标位置已有同名但内容不同的文件 → 拒绝覆盖，旧配置/旧文件不变 ----
    conflict_target = (settings.storage_base_dir / "conflict-target").resolve()
    conflict_file = conflict_target / paths_before[good["id"]]
    conflict_file.parent.mkdir(parents=True, exist_ok=True)
    conflict_file.write_bytes(b"DIFFERENT-CONTENT-AT-TARGET")
    resp = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(conflict_target)})
    assert resp.status_code == 409 and "拒绝覆盖" in resp.json()["detail"]
    assert conflict_file.read_bytes() == b"DIFFERENT-CONTENT-AT-TARGET"
    assert not (conflict_target / paths_before[bad["id"]]).exists()
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == stored_before["storage_root"]
        for model_id, rel in paths_before.items():
            assert db.get(Model, model_id).local_path == rel
    assert (old_root / paths_before[good["id"]]).read_bytes() == good_content

    # ---- 失败场景 2：源文件内容被破坏（与数据库 SHA-256/大小不一致）→ 已复制的文件不回滚删除，但数据库与配置仍保持旧值 ----
    bad_source = old_root / paths_before[bad["id"]]
    bad_source.write_bytes(b"X" * len(bad_content))
    target = (settings.storage_base_dir / "retry-target").resolve()
    resp = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(target)})
    assert resp.status_code == 409 and "校验失败" in resp.json()["detail"]
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == stored_before["storage_root"]
        for model_id, rel in paths_before.items():
            assert db.get(Model, model_id).local_path == rel
    # 好文件可能已复制到目标（只复制不删除，不丢数据），但它尚未成为生效配置
    assert (old_root / paths_before[good["id"]]).read_bytes() == good_content
    assert bad_source.exists()
    assert client.get(f"/api/models/{good['id']}/download", headers=headers).content == good_content
    assert client.get("/api/admin/settings", headers=headers).json()["storage_root_effective"] == str(old_root)

    # ---- 恢复损坏的源文件后重试：已存在且校验通过的好文件复用，坏文件复制并校验，最终切换成功 ----
    bad_source.write_bytes(bad_content)
    retry = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(target)})
    assert retry.status_code == 200, retry.text
    body = retry.json()
    assert body["files_total"] == 2 and body["files_copied"] == 1 and body["files_reused"] == 1
    assert body["bytes_copied"] == len(bad_content)
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == str(target)
        assert db.get(Model, bad["id"]).local_path == paths_before[bad["id"]]
    assert (target / paths_before[bad["id"]]).read_bytes() == bad_content


def test_migration_database_failure_rolls_back_config_and_relative_paths(app, client, settings, add_user, monkeypatch):
    _, headers = _admin(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    content = ysm_bytes(b"DB-ROLLBACK-MODEL")
    created = upload_model(client, token, "回滚测试", content).json()
    old_root = _default_root(settings)
    with app.state.session_factory() as db:
        old_rel = db.get(Model, created["id"]).local_path
        assert _setting(db, "storage_root") == "./storage"
    target = (settings.storage_base_dir / "db-fail-target").resolve()

    real_set_text = migration_module.set_text_setting

    def boom(db, key, value):
        if key == "storage_root":
            raise RuntimeError("simulated database failure before commit")
        return real_set_text(db, key, value)

    monkeypatch.setattr(migration_module, "set_text_setting", boom)
    resp = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(target)})
    assert resp.status_code == 409 and "回滚" in resp.json()["detail"]
    # 复制出的目标文件保留，但数据库相对路径与 storage_root 均已回滚，旧配置继续生效
    assert (target / old_rel).read_bytes() == content
    assert (old_root / old_rel).read_bytes() == content
    with app.state.session_factory() as db:
        assert db.get(Model, created["id"]).local_path == old_rel
        assert _setting(db, "storage_root") == "./storage"
    stats = client.get("/api/admin/settings", headers=headers).json()
    assert stats["storage_root_effective"] == str(old_root)
    assert client.get(f"/api/models/{created['id']}/download", headers=headers).content == content
    # 模拟故障解除后重试成功（目标已存在且校验通过 → 复用）
    monkeypatch.setattr(migration_module, "set_text_setting", real_set_text)
    retry = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(target)})
    assert retry.status_code == 200 and retry.json()["files_reused"] == 1
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == str(target)


def test_migration_insufficient_space_fails_before_copying(app, client, settings, add_user, monkeypatch):
    _, headers = _admin(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    upload_model(client, token, "空间不足测试", b"X" * 4000)
    target = (settings.storage_base_dir / "tiny-disk").resolve()
    monkeypatch.setattr(migration_module.shutil, "disk_usage", lambda path: type("U", (), {"total": 10000, "used": 9900, "free": 100})())
    resp = client.post("/api/admin/storage/migrate", headers=headers, json={"storage_root": str(target)})
    assert resp.status_code == 409 and "可用空间不足" in resp.json()["detail"]
    assert not list((target / "models").glob("*"))
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == "./storage"


# ----------------------------- 旧版 UPLOAD_DIR 兼容迁移 -----------------------------


def test_legacy_upload_dir_records_remain_downloadable_then_migrate_to_relative_models_path(app, client, settings, add_user):
    admin_id, headers = _admin(client, add_user)
    content1 = b"LEGACY-MODEL-ONE" * 10
    content2 = b"LEGACY-MODEL-TWO" * 20
    id1 = _insert_legacy_upload(app, admin_id, "legacyone.ysm", content1, "旧版一号")
    id2 = _insert_legacy_upload(app, admin_id, "legacytwo.ysm", content2, "旧版二号")
    root = _default_root(settings)

    before = client.get("/api/admin/settings", headers=headers).json()
    assert before["storage_root"] == "./storage" and before["storage_root_effective"] == str(root)
    assert before["storage_legacy_file_count"] == 2 and before["storage_used_bytes"] == 0
    # 迁移前后兼容读取旧 UPLOAD_DIR 裸文件名
    assert client.get(f"/api/models/{id1}/download", headers=headers).content == content1
    assert client.get(f"/api/models/{id2}/download", headers=headers).content == content2

    # 不传目标：收养到当前生效根目录
    resp = client.post("/api/admin/storage/migrate", headers=headers, json={})
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["new_root"] == str(root) and result["legacy_migrated"] == 2
    assert result["files_total"] == 2 and result["files_copied"] == 2 and result["files_reused"] == 0
    assert result["old_files_retained"] is True
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == str(root)
        m1, m2 = db.get(Model, id1), db.get(Model, id2)
        assert m1.local_path == "models/legacyone.ysm" and m2.local_path == "models/legacytwo.ysm"
        assert not Path(m1.local_path).is_absolute() and not Path(m2.local_path).is_absolute()
    assert (root / "models" / "legacyone.ysm").read_bytes() == content1
    assert (root / "models" / "legacytwo.ysm").read_bytes() == content2
    # 旧目录副本仍保留
    assert (settings.upload_dir / "legacyone.ysm").read_bytes() == content1
    assert (settings.upload_dir / "legacytwo.ysm").read_bytes() == content2
    after = client.get("/api/admin/settings", headers=headers).json()
    assert after["storage_legacy_file_count"] == 0
    assert after["storage_used_bytes"] == len(content1) + len(content2)
    # 现在从新根目录读取；删除只删新目录文件，旧备份保留
    assert client.get(f"/api/models/{id1}/download", headers=headers).content == content1
    assert client.request("DELETE", f"/api/models/{id1}", headers=headers, json=confirmation(str(id1))).status_code == 204
    assert (root / "models" / "legacyone.ysm").exists()  # 软删除宽限期内
    assert (settings.upload_dir / "legacyone.ysm").exists()
    assert (root / "models" / "legacytwo.ysm").exists()
    _force_purge(app, client, headers, [id1])
    assert not (root / "models" / "legacyone.ysm").exists()
    assert (settings.upload_dir / "legacyone.ysm").exists()


def test_migrate_storage_script_subprocess_moves_legacy_files_to_explicit_target(app, client, settings, add_user, workdir):
    admin_id, headers = _admin(client, add_user)
    content = b"CLI-MIGRATION-LEGACY" * 7
    model_id = _insert_legacy_upload(app, admin_id, "cli_legacy.ysm", content, "CLI 迁移旧模型")
    target = (workdir / "cli-new-root").resolve()
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": settings.database_url,
            "STORAGE_BASE_DIR": str(settings.storage_base_dir),
            "UPLOAD_DIR": str(settings.upload_dir),
            "SECRET_KEY": settings.secret_key,
            "BCRYPT_ROUNDS": "4",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    script = BACKEND_DIR / "scripts" / "migrate_storage.py"
    completed = subprocess.run(
        [sys.executable, "-B", str(script), "--target", str(target)],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
    assert "存储迁移成功" in completed.stdout and "旧版 UPLOAD_DIR" in completed.stdout
    with app.state.session_factory() as db:
        assert _setting(db, "storage_root") == str(target)
        assert db.get(Model, model_id).local_path == "models/cli_legacy.ysm"
    assert (target / "models" / "cli_legacy.ysm").read_bytes() == content
    assert (settings.upload_dir / "cli_legacy.ysm").read_bytes() == content
    assert (target / "models").is_dir() and (target / "covers").is_dir() and (target / "tmp").is_dir()
