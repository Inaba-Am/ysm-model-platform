"""阶段一增量：.ysm 上传限制、文件头校验、封面、模型字段与版本保留。"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

from sqlalchemy import select

from app.models import Model, ModelVersion, SystemSetting
from support import (
    AUTHOR_UUID,
    bearer,
    confirmation,
    login_token,
    make_png,
    make_ysm,
    make_ysm_v3,
    upload_model,
)


def _admin(client, add_user):
    add_user("rootadmin")
    return bearer(login_token(client, "rootadmin"))


def _author(client, add_user, username="author_one"):
    add_user(username, role="author", minecraft_uuid=AUTHOR_UUID)
    return bearer(login_token(client, username))


def test_model_upload_only_accepts_ysm_with_valid_ysgp_header(app, client, settings, add_user):
    headers = _author(client, add_user)
    # 错误扩展名
    bad_ext = upload_model(client, headers["Authorization"].split(" ", 1)[1], "坏扩展名", b"PK\x03\x04zip", filename="model.zip", wrap=False)
    assert bad_ext.status_code == 422 and ".ysm" in bad_ext.json()["detail"]
    # 改成 .ysm 但内容只是 zip / 文本，不是 YSGP 结构
    for fake in (b"PK\x03\x04" + b"not-a-real-model" * 8, b"just plain text" * 8, b"YSGP" + b"\x00\x00\x00\x03" + b"\x00" * 100):
        resp = upload_model(client, headers["Authorization"].split(" ", 1)[1], "伪装模型", fake, filename="fake.ysm", wrap=False)
        assert resp.status_code == 422, fake[:20]
        assert "YSM" in resp.json()["detail"] or "YSGP" in resp.json()["detail"]

    # 合法 YSGP v1 / v2 / v3 被接受
    imported = []
    for content in (make_ysm(b"v1-payload", version=1), make_ysm(b"v2-payload", version=2), make_ysm_v3(b"v3-payload")):
        ok = upload_model(client, headers["Authorization"].split(" ", 1)[1], "合法模型", content, filename="model.ysm", wrap=False)
        assert ok.status_code == 201, ok.text
        imported.append(ok.json())
    assert len(imported) == 3
    storage_root = settings.storage_base_dir / "storage"
    files = sorted((storage_root / "models").iterdir())
    assert len(files) == 3 and all(p.suffix == ".ysm" and len(p.stem) == 32 for p in files)

    # 后台可配置上传上限：超过 413，调大后成功
    too_big_bytes = make_ysm(b"Z" * 400)
    admin_headers = _admin(client, add_user)
    saved = client.put("/api/admin/settings", headers=admin_headers, json={"max_model_upload_bytes": 200})
    assert saved.status_code == 200 and saved.json()["max_model_upload_bytes"] == 200
    too_big = upload_model(client, headers["Authorization"].split(" ", 1)[1], "超过限制", too_big_bytes, wrap=False)
    assert too_big.status_code == 413 and "上限" in too_big.json()["detail"]
    saved = client.put("/api/admin/settings", headers=admin_headers, json={"max_model_upload_bytes": 100000})
    assert saved.status_code == 200
    fine = upload_model(client, headers["Authorization"].split(" ", 1)[1], "调高后成功", too_big_bytes, wrap=False)
    assert fine.status_code == 201, fine.text

    # 被拒绝的上传不留下 .part 或数据库记录
    assert not list((storage_root / "models").glob("*.part"))


def test_model_fields_default_version_and_required_is_public(client, add_user):
    headers = _author(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    missing_public = client.post(
        "/api/models",
        headers=headers,
        json={"name": "缺公开状态", "url": "https://cdn.example.com/a.ysm", "sha256_hash": "a" * 64, "file_size": 1},
    )
    assert missing_public.status_code == 422
    created = client.post(
        "/api/models",
        headers=headers,
        json={
            "name": "字段扩展",
            "url": "https://cdn.example.com/a.ysm",
            "sha256_hash": "a" * 64,
            "file_size": 1,
            "is_public": True,
            "description": "  一份详细的模型简介\n第二行  ",
            "version": "   ",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["description"] == "一份详细的模型简介\n第二行"
    assert body["version"] == "未标注"
    assert body["is_public"] is True
    assert body["updated_at"] == body["created_at"]
    assert body["cover_image_url"].endswith("/admin/cover-placeholder.svg")
    assert body["author_name"] == "author_one"
    # 上传缺 is_public 也是 422
    missing_form = client.post(
        "/api/models/upload",
        headers=headers,
        data={"name": "缺少公开状态"},
        files={"file": ("a.ysm", make_ysm(b"data"), "application/octet-stream")},
    )
    assert missing_form.status_code == 422


def test_cover_upload_validation_limit_and_private_access(app, client, settings, add_user):
    headers = _author(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    public = upload_model(client, token, "公开封面模型", b"public-cover", is_public=True).json()
    private = upload_model(client, token, "私有封面模型", b"private-cover", is_public=False).json()
    png = make_png()

    uploaded = client.post(
        f"/api/models/{public['id']}/cover",
        headers=headers,
        files={"file": ("cover.png", png, "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["cover_image_url"].endswith(f"/api/models/{public['id']}/cover")
    assert body["cover_image_path"].startswith("covers/")
    with app.state.session_factory() as db:
        old_cover = db.get(Model, public["id"]).cover_image_path
    # 公开模型匿名可读封面，私有模型匿名 404、作者可读
    anon = client.get(f"/api/models/{public['id']}/cover")
    assert anon.status_code == 200 and anon.content == png and anon.headers["content-type"].startswith("image/png")
    assert client.get(f"/api/models/{private['id']}/cover").status_code == 404
    private_up = client.post(
        f"/api/models/{private['id']}/cover",
        headers=headers,
        files={"file": ("cover.png", png, "image/png")},
    )
    assert private_up.status_code == 200
    assert client.get(f"/api/models/{private['id']}/cover").status_code == 404
    assert client.get(f"/api/models/{private['id']}/cover", headers=headers).status_code == 200

    # 文件头 / 扩展名校验
    fake = client.post(
        f"/api/models/{public['id']}/cover",
        headers=headers,
        files={"file": ("evil.png", b"not an image" * 10, "image/png")},
    )
    assert fake.status_code == 422
    wrong_ext = client.post(
        f"/api/models/{public['id']}/cover",
        headers=headers,
        files={"file": ("cover.gif", png, "image/gif")},
    )
    assert wrong_ext.status_code == 422

    # 配置封面大小上限，超限 413
    admin_headers = _admin(client, add_user)
    assert client.put("/api/admin/settings", headers=admin_headers, json={"max_cover_upload_bytes": 10}).status_code == 200
    too_big = client.post(
        f"/api/models/{public['id']}/cover",
        headers=headers,
        files={"file": ("cover.png", png, "image/png")},
    )
    assert too_big.status_code == 413
    assert client.put("/api/admin/settings", headers=admin_headers, json={"max_cover_upload_bytes": 5 * 1024 * 1024}).status_code == 200

    # 替换封面会删除旧文件
    replaced = client.post(
        f"/api/models/{public['id']}/cover",
        headers=headers,
        files={"file": ("cover.png", png + b"new", "image/png")},
    )
    assert replaced.status_code == 200
    with app.state.session_factory() as db:
        new_cover = db.get(Model, public["id"]).cover_image_path
    assert new_cover != old_cover
    root = settings.storage_base_dir / "storage"
    assert not (root / old_cover).exists() and (root / new_cover).exists()

    # 删除封面恢复占位图
    deleted = client.request("DELETE", f"/api/models/{public['id']}/cover", headers=headers, json=confirmation())
    assert deleted.status_code == 204
    after = client.get(f"/api/models/{public['id']}", headers=headers).json()
    assert after["cover_image_path"] is None
    assert after["cover_image_url"].endswith("/admin/cover-placeholder.svg")
    assert not (root / new_cover).exists()
    placeholder = client.get(f"/api/models/{public['id']}/cover")
    assert placeholder.status_code == 200 and placeholder.headers["content-type"].startswith("image/svg+xml")


def test_model_update_versions_retention_and_source_switch(app, client, settings, add_user):
    headers = _author(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    admin_headers = _admin(client, add_user)
    c1 = make_ysm(b"content-one")
    c2 = make_ysm(b"content-two")
    c3 = make_ysm(b"content-three")
    c4 = make_ysm(b"content-four")
    created = upload_model(
        client,
        token,
        "版本模型",
        c1,
        is_public=False,
        version="v1",
        description="第一版",
        wrap=False,
    )
    assert created.status_code == 201, created.text
    model = created.json()
    model_id = model["id"]
    first_updated = model["updated_at"]
    assert model["version"] == "v1" and model["sha256_hash"] == hashlib.sha256(c1).hexdigest()

    time.sleep(0.01)
    # 仅元数据变化：不产生新版本
    meta = client.patch(
        f"/api/models/{model_id}",
        headers=headers,
        json={"description": "第二版简介", "version": "v2"},
    )
    assert meta.status_code == 200, meta.text
    assert meta.json()["description"] == "第二版简介" and meta.json()["version"] == "v2"
    assert meta.json()["updated_at"] != first_updated
    versions = client.get(f"/api/models/{model_id}/versions", headers=headers).json()
    assert len(versions) == 1 and versions[0]["is_current"] is True
    assert versions[0]["version"] == "v2" and versions[0]["description"] == "第二版简介"

    # 重新上传文件：自动重算 sha256/file_size，新增版本，旧版本可下载
    updated = client.post(
        f"/api/models/{model_id}/file",
        headers=headers,
        data={"version": "v3", "description": "上传新文件", "is_public": "true"},
        files={"file": ("model.ysm", c2, "application/octet-stream")},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["version"] == "v3" and body["is_public"] is True
    assert body["sha256_hash"] == hashlib.sha256(c2).hexdigest() and body["file_size"] == len(c2)
    versions = client.get(f"/api/models/{model_id}/versions", headers=headers).json()
    assert len(versions) == 2
    current, old = versions[0], versions[1]
    assert current["is_current"] and current["sha256_hash"] == hashlib.sha256(c2).hexdigest()
    assert old["is_current"] is False and old["file_available"] is True
    old_dl = client.get(f"/api/models/{model_id}/versions/{old['id']}/download", headers=headers)
    assert old_dl.status_code == 200 and old_dl.content == c1
    current_dl = client.get(f"/api/models/{model_id}/download", headers=headers)
    assert current_dl.status_code == 200 and current_dl.content == c2

    # 更新为外链（手动哈希/大小跳过抓取）
    url = "https://cdn.example.com/updated/model.ysm"
    patched = client.patch(
        f"/api/models/{model_id}",
        headers=headers,
        json={"url": url, "sha256_hash": "d" * 64, "file_size": 4321, "version": "v4"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["source_type"] == "url"
    assert patched.json()["download_url"] == url
    assert patched.json()["sha256_hash"] == "d" * 64 and patched.json()["file_size"] == 4321
    versions = client.get(f"/api/models/{model_id}/versions", headers=headers).json()
    assert len(versions) == 3 and versions[0]["source_type"] == "url"
    old_url_dl = client.get(f"/api/models/{model_id}/download", headers=headers, follow_redirects=False)
    assert old_url_dl.status_code == 307 and old_url_dl.headers["location"] == url

    # 保留策略：只保留最近 1 个旧版本文件；版本记录永久保留
    saved = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"model_version_retention_mode": "count", "model_version_retention_count": 1},
    )
    assert saved.status_code == 200 and saved.json()["model_version_retention_count"] == 1
    back_to_upload = client.post(
        f"/api/models/{model_id}/file",
        headers=headers,
        data={"version": "v5"},
        files={"file": ("model.ysm", c3, "application/octet-stream")},
    )
    assert back_to_upload.status_code == 200, back_to_upload.text
    assert back_to_upload.json()["source_type"] == "upload"
    versions = client.get(f"/api/models/{model_id}/versions", headers=headers).json()
    assert len(versions) == 4  # 旧记录永久保留
    with app.state.session_factory() as db:
        rows = list(db.scalars(select(ModelVersion).where(ModelVersion.model_id == model_id).order_by(ModelVersion.id)).all())
        assert len(rows) == 4
        assert rows[0].local_path and rows[0].file_deleted_at is not None
        assert rows[1].local_path and rows[1].file_deleted_at is None
        # v4 外链版本无文件
        assert rows[2].source_type == "url" and rows[2].local_path is None
    root = settings.storage_base_dir / "storage"
    assert not (root / rows[0].local_path).exists()
    assert (root / rows[1].local_path).exists()
    expired = client.get(f"/api/models/{model_id}/versions/{versions[3]['id']}/download", headers=headers)
    assert expired.status_code == 404
    retained = client.get(f"/api/models/{model_id}/versions/{versions[2]['id']}/download", headers=headers)
    assert retained.status_code == 200 and retained.content == c2

    # 30 天模式：把保留天数设为 0 并更新，所有旧版本文件都按策略清理
    saved = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"model_version_retention_mode": "days", "model_version_retention_days": 0},
    )
    assert saved.status_code == 200 and saved.json()["model_version_retention_mode"] == "days"
    final = client.post(
        f"/api/models/{model_id}/file",
        headers=headers,
        data={"version": "v6"},
        files={"file": ("model.ysm", c4, "application/octet-stream")},
    )
    assert final.status_code == 200, final.text
    versions = client.get(f"/api/models/{model_id}/versions", headers=headers).json()
    assert len(versions) == 5
    with app.state.session_factory() as db:
        rows = list(db.scalars(select(ModelVersion).where(ModelVersion.model_id == model_id).order_by(ModelVersion.id)).all())
        assert rows[1].file_deleted_at is not None  # v3 旧文件也按 0 天策略清理
        assert rows[4].is_current and rows[4].file_deleted_at is None
    # 当前版本仍可下载
    assert client.get(f"/api/models/{model_id}/download", headers=headers).content == c4
