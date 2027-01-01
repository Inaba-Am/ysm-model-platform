"""同 SHA-256 模型重复上传提示、确认流程、管理员疑似重复标记与普通索引回归。"""

from __future__ import annotations

import hashlib

from sqlalchemy import inspect, select

from app.database import init_database
from app.models import Authorization, Model, ModelVersion
from app.services.duplicates import DUPLICATE_WARNING_TEXT
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login_token,
    make_ysm,
)

AUTHOR2_UUID = "723e4567-e89b-12d3-a456-426614174006"


def _author(client, add_user, username: str, uuid: str, name: str) -> str:
    add_user(username, role="author", minecraft_uuid=uuid, minecraft_name=name)
    return login_token(client, username)


def _upload(client, jwt: str, name: str, body: bytes, *, is_public: bool = False, confirm: bool = False, filename: str = "dup.ysm"):
    data = {"name": name, "is_public": "true" if is_public else "false"}
    if confirm:
        data["confirm_duplicate"] = "true"
    return client.post(
        "/api/models/upload",
        headers=bearer(jwt),
        data=data,
        files={"file": (filename, body, "application/octet-stream")},
    )


def _model_dir(settings):
    return settings.storage_base_dir / "storage" / "models"


def test_duplicate_sha256_two_authors_confirm_independent_objects_and_admin_flags(app, client, settings, add_user):
    jwt1 = _author(client, add_user, "dup_author_one", AUTHOR_UUID, "AuthorOne")
    jwt2 = _author(client, add_user, "dup_author_two", AUTHOR2_UUID, "AuthorTwo")
    add_user("rootdup", role="admin")
    admin_jwt = login_token(client, "rootdup")
    add_user("dup_player", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="DupPlayer")
    player_jwt = login_token(client, "dup_player")

    content = make_ysm(b"duplicate-sha-unique-content-001")
    digest = hashlib.sha256(content).hexdigest()

    first = _upload(client, jwt1, "原始公开模型", content, is_public=True)
    assert first.status_code == 201, first.text
    a = first.json()
    assert a["duplicate_sha256"] is False and a["duplicate_warning"] is None
    assert a["duplicate_count"] == 0 and a["duplicate_models"] == []
    assert len(list(_model_dir(settings).glob("*.ysm"))) == 1

    # 第二作者未确认：返回重复提示，不创建记录，也不保留被拒上传的新对象
    warned = _upload(client, jwt2, "重复登记模型", content)
    assert warned.status_code == 409, warned.text
    detail = warned.json()["detail"]
    assert detail["code"] == "duplicate_sha256_confirmation_required"
    assert detail["duplicate_sha256"] is True
    assert detail["message"] == DUPLICATE_WARNING_TEXT
    assert detail["duplicate_warning"] == "平台已存在内容完全相同的模型，请确认是否为本人作品或有权重复登记。"
    assert detail["blocked"] is False and detail["confirm_required"] is True
    assert detail["duplicate_count"] == 1
    summary = detail["duplicate_models"][0]
    assert summary["id"] == a["id"]
    assert summary["name"] == "原始公开模型"
    assert summary["author_display_name"] == "AuthorOne"
    assert summary["author_verified_badge"]
    assert summary["is_public"] is True and summary["created_at"]
    for sensitive in ("download_url", "local_path", "sha256_hash", "cover_image_path", "author_username"):
        assert sensitive not in summary
    assert client.get("/api/models", headers=bearer(jwt2)).json() == []
    assert len(list(_model_dir(settings).glob("*.ysm"))) == 1

    # 带 confirm_duplicate=true 重新提交：允许继续，仍生成独立模型记录 / 独立对象文件
    confirmed = _upload(client, jwt2, "重复登记模型", content, confirm=True)
    assert confirmed.status_code == 201, confirmed.text
    b = confirmed.json()
    assert b["id"] != a["id"]
    assert b["sha256_hash"] == digest == a["sha256_hash"]
    assert b["duplicate_sha256"] is True and b["duplicate_warning"] == DUPLICATE_WARNING_TEXT
    assert b["duplicate_count"] == 1 and b["duplicate_models"][0]["id"] == a["id"]
    with app.state.session_factory() as db:
        db_a = db.get(Model, a["id"])
        db_b = db.get(Model, b["id"])
        assert db_a is not None and db_b is not None
        path_a, path_b = db_a.local_path, db_b.local_path
        assert path_a and path_b and path_a != path_b
    files = sorted(p.name for p in _model_dir(settings).glob("*.ysm"))
    assert len(files) == 2 and files == sorted([path_a.split("/")[-1], path_b.split("/")[-1]])

    with app.state.session_factory() as db:
        db_a = db.get(Model, a["id"])
        db_b = db.get(Model, b["id"])
        assert db_a is not None and db_b is not None
        assert db_a.local_path != db_b.local_path
        versions = db.scalars(select(ModelVersion).where(ModelVersion.model_id.in_([a["id"], b["id"]]))).all()
        assert {v.model_id for v in versions} == {a["id"], b["id"]}

    # 非管理员列表不填充他人的重复摘要（不泄露他人模型详情）
    own_b = next(item for item in client.get("/api/models", headers=bearer(jwt2)).json() if item["id"] == b["id"])
    assert own_b["duplicate_count"] == 0 and own_b["duplicate_models"] == []

    # 管理员列表 / 详情显示同 SHA 其他模型数量与可展开摘要（含非公开模型也可见，但不含下载地址/路径）
    admin_list = client.get("/api/admin/models?page_size=100", headers=bearer(admin_jwt))
    assert admin_list.status_code == 200, admin_list.text
    admin_items = {item["id"]: item for item in admin_list.json()["items"]}
    for model_id, other_id, other_name, other_public, other_author in (
        (a["id"], b["id"], "重复登记模型", False, "AuthorTwo"),
        (b["id"], a["id"], "原始公开模型", True, "AuthorOne"),
    ):
        item = admin_items[model_id]
        assert item["duplicate_sha256"] is True
        assert item["duplicate_count"] == 1
        assert item["duplicate_models"][0]["id"] == other_id
        assert item["duplicate_models"][0]["name"] == other_name
        assert item["duplicate_models"][0]["author_display_name"] == other_author
        assert item["duplicate_models"][0]["is_public"] is other_public
        assert item["duplicate_models"][0]["created_at"]
        for sensitive in ("download_url", "local_path", "sha256_hash", "cover_image_path"):
            assert sensitive not in item["duplicate_models"][0]
    admin_detail = client.get(f"/api/admin/models/{a['id']}", headers=bearer(admin_jwt))
    assert admin_detail.status_code == 200
    assert admin_detail.json()["duplicate_count"] == 1
    assert admin_detail.json()["duplicate_models"][0]["id"] == b["id"]
    # 管理后台模型管理视图使用 GET /api/models：管理员也应拿到疑似重复标记
    admin_view = {item["id"]: item for item in client.get("/api/models", headers=bearer(admin_jwt)).json()}
    assert admin_view[a["id"]]["duplicate_count"] == 1
    assert admin_view[b["id"]]["duplicate_models"][0]["id"] == a["id"]
    # 管理员详情 / 普通作者自己的详情：普通作者仍不暴露重复摘要
    author_detail = client.get(f"/api/models/{b['id']}", headers=bearer(jwt2)).json()
    assert author_detail["duplicate_count"] == 0 and author_detail["duplicate_models"] == []

    # 两个独立授权；删除 B 不影响 A 及其授权下载
    grant_a = client.post(
        f"/api/models/{a['id']}/authorizations", headers=bearer(jwt1), json={"minecraft_uuid": PLAYER1_UUID}
    )
    grant_b = client.post(
        f"/api/models/{b['id']}/authorizations", headers=bearer(jwt2), json={"minecraft_uuid": PLAYER1_UUID}
    )
    assert grant_a.status_code == 201 and grant_b.status_code == 201
    assert client.get(f"/api/models/{a['id']}/download", headers=bearer(player_jwt)).status_code == 200
    assert client.get(f"/api/models/{b['id']}/download", headers=bearer(player_jwt)).status_code == 200
    deleted_b = client.request(
        "DELETE",
        f"/api/models/{b['id']}?mode=immediate",
        headers=bearer(jwt2),
        json=confirmation("重复登记模型"),
    )
    assert deleted_b.status_code == 204, deleted_b.text
    assert client.get(f"/api/models/{b['id']}/download", headers=bearer(player_jwt)).status_code in (403, 404)
    with app.state.session_factory() as db:
        still_a = db.get(Model, a["id"])
        assert still_a is not None and still_a.status == "active"
        auth_a = db.scalar(
            select(Authorization).where(
                Authorization.model_id == a["id"], Authorization.player_uuid == PLAYER1_UUID
            )
        )
        assert auth_a is not None and auth_a.status == "active"
    assert (_model_dir(settings) / path_a.split("/")[-1]).is_file()
    download_a = client.get(f"/api/models/{a['id']}/download", headers=bearer(player_jwt))
    assert download_a.status_code == 200 and download_a.content == content


def test_duplicate_warning_hides_private_existing_model_details(client, add_user):
    jwt1 = _author(client, add_user, "private_owner", AUTHOR_UUID, "PrivateOwner")
    jwt2 = _author(client, add_user, "other_author", AUTHOR2_UUID, "OtherAuthor")
    content = make_ysm(b"duplicate-private-secret-model-content")
    private = _upload(client, jwt1, "秘密私有模型", content, is_public=False)
    assert private.status_code == 201
    private_id = private.json()["id"]

    warned = _upload(client, jwt2, "其他作者尝试", content)
    assert warned.status_code == 409
    detail = warned.json()["detail"]
    assert detail["duplicate_sha256"] is True
    assert detail["duplicate_count"] == 1
    summary = detail["duplicate_models"][0]
    assert summary["id"] == private_id
    assert summary["name"] is None
    assert summary["author_display_name"] is None
    assert summary["author_verified_badge"] is None
    assert summary["is_public"] is False
    # 不泄露非公开模型的名称、作者、路径、下载地址、哈希
    assert "秘密私有模型" not in warned.text
    assert "PrivateOwner" not in warned.text
    assert "private_owner" not in warned.text
    assert "download_url" not in warned.text and "local_path" not in warned.text
    assert "sha256_hash" not in warned.text

    allowed = _upload(client, jwt2, "确认后的独立模型", content, confirm=True)
    assert allowed.status_code == 201, allowed.text
    body = allowed.json()
    assert body["duplicate_sha256"] is True
    assert body["duplicate_count"] == 1
    assert body["duplicate_models"][0]["name"] is None
    assert "秘密私有模型" not in allowed.text
    assert "PrivateOwner" not in allowed.text


def test_different_sha_not_warned_and_duplicate_block_setting(client, add_user):
    jwt1 = _author(client, add_user, "diff_one", AUTHOR_UUID, "DiffOne")
    jwt2 = _author(client, add_user, "diff_two", AUTHOR2_UUID, "DiffTwo")
    add_user("diffadmin", role="admin")
    admin_jwt = login_token(client, "diffadmin")
    first_bytes = make_ysm(b"different-sha-first")
    second_bytes = make_ysm(b"different-sha-second")

    first = _upload(client, jwt1, "不同内容一", first_bytes, is_public=True)
    second = _upload(client, jwt2, "不同内容二", second_bytes, is_public=True)
    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["duplicate_sha256"] is False and second.json()["duplicate_sha256"] is False
    assert second.json()["duplicate_count"] == 0 and second.json()["duplicate_models"] == []

    settings_before = client.get("/api/admin/settings", headers=bearer(admin_jwt))
    assert settings_before.status_code == 200
    assert settings_before.json()["duplicate_sha256_block_upload"] is False
    enabled = client.put(
        "/api/admin/settings",
        headers=bearer(admin_jwt),
        json={"duplicate_sha256_block_upload": True},
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["duplicate_sha256_block_upload"] is True

    blocked = _upload(client, jwt2, "被阻止的重复上传", first_bytes)
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert detail["code"] == "duplicate_sha256_blocked"
    assert detail["duplicate_sha256"] is True and detail["blocked"] is True and detail["confirm_required"] is False
    assert detail["duplicate_models"][0]["id"] == first.json()["id"]
    still_blocked = _upload(client, jwt2, "确认后仍被阻止", first_bytes, confirm=True)
    assert still_blocked.status_code == 409
    assert still_blocked.json()["detail"]["code"] == "duplicate_sha256_blocked"
    assert client.get("/api/models", headers=bearer(jwt2)).json()[0]["id"] == second.json()["id"]
    assert len(client.get("/api/models", headers=bearer(jwt2)).json()) == 1

    # 关闭阻止后，带确认可继续创建独立记录
    disabled = client.put(
        "/api/admin/settings",
        headers=bearer(admin_jwt),
        json={"duplicate_sha256_block_upload": False},
    )
    assert disabled.status_code == 200 and disabled.json()["duplicate_sha256_block_upload"] is False
    allowed = _upload(client, jwt2, "关闭后可确认", first_bytes, confirm=True)
    assert allowed.status_code == 201, allowed.text
    assert allowed.json()["duplicate_sha256"] is True and allowed.json()["duplicate_models"][0]["id"] == first.json()["id"]


def test_update_file_and_url_duplicate_prompt_keep_old_state_and_add_versions(app, client, settings, add_user):
    jwt1 = _author(client, add_user, "update_one", AUTHOR_UUID, "UpdateOne")
    jwt2 = _author(client, add_user, "update_two", AUTHOR2_UUID, "UpdateTwo")
    content_x = make_ysm(b"duplicate-update-content-X")
    content_y = make_ysm(b"duplicate-update-content-Y")
    sha_x = hashlib.sha256(content_x).hexdigest()
    size_x = len(content_x)

    a = _upload(client, jwt1, "已有 X 模型", content_x).json()
    b = _upload(client, jwt2, "待更新 B 模型", content_y).json()
    assert a["sha256_hash"] != b["sha256_hash"]
    with app.state.session_factory() as db:
        db_a = db.get(Model, a["id"])
        db_b = db.get(Model, b["id"])
        assert db_a is not None and db_b is not None
        path_a = db_a.local_path
        original_b_path = db_b.local_path
        assert path_a and original_b_path and path_a != original_b_path

    # 重新上传文件导致 SHA 与 A 相同：未确认不更新、不新增版本、不新增对象；确认后新增版本且对象独立
    rejected = client.post(
        f"/api/models/{b['id']}/file",
        headers=bearer(jwt2),
        data={"name": "待更新 B 模型"},
        files={"file": ("dup-x.ysm", content_x, "application/octet-stream")},
    )
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["detail"]["duplicate_sha256"] is True
    assert rejected.json()["detail"]["duplicate_models"][0]["id"] == a["id"]
    with app.state.session_factory() as db:
        row_b = db.get(Model, b["id"])
        assert row_b.sha256_hash == b["sha256_hash"]
        assert row_b.local_path == original_b_path
        assert row_b.status == "active"
        assert len(db.scalars(select(ModelVersion).where(ModelVersion.model_id == b["id"])).all()) == 1
    assert len(list(_model_dir(settings).glob("*.ysm"))) == 2

    confirmed = client.post(
        f"/api/models/{b['id']}/file",
        headers=bearer(jwt2),
        data={"name": "待更新 B 模型", "confirm_duplicate": "true"},
        files={"file": ("dup-x.ysm", content_x, "application/octet-stream")},
    )
    assert confirmed.status_code == 200, confirmed.text
    updated_b = confirmed.json()
    assert updated_b["sha256_hash"] == sha_x
    assert updated_b["duplicate_sha256"] is True
    assert updated_b["duplicate_count"] == 1 and updated_b["duplicate_models"][0]["id"] == a["id"]
    with app.state.session_factory() as db:
        db_b_after = db.get(Model, b["id"])
        assert db_b_after.local_path != path_a and db_b_after.local_path != original_b_path
        versions = db.scalars(
            select(ModelVersion).where(ModelVersion.model_id == b["id"]).order_by(ModelVersion.id)
        ).all()
        assert len(versions) == 2
        assert versions[-1].sha256_hash == sha_x and versions[-1].is_current is True
    assert len(list(_model_dir(settings).glob("*.ysm"))) == 3

    # 外链更新（PATCH url + sha/size）导致 SHA 与已有模型重复：未确认拒绝，确认后继续并新增版本
    url_model = client.post(
        "/api/models",
        headers=bearer(jwt2),
        json={
            "name": "外链待更新 C",
            "url": "https://example.test/c-original.ysm",
            "is_public": False,
            "sha256_hash": hashlib.sha256(content_y).hexdigest(),
            "file_size": len(content_y),
        },
    )
    assert url_model.status_code == 201, url_model.text
    c = url_model.json()
    assert c["duplicate_sha256"] is False
    patch_payload = {
        "url": "https://example.test/c-duplicate.ysm",
        "sha256_hash": sha_x,
        "file_size": size_x,
    }
    url_rejected = client.patch(f"/api/models/{c['id']}", headers=bearer(jwt2), json=patch_payload)
    assert url_rejected.status_code == 409, url_rejected.text
    assert url_rejected.json()["detail"]["duplicate_sha256"] is True
    assert url_rejected.json()["detail"]["duplicate_count"] >= 1
    with app.state.session_factory() as db:
        row_c = db.get(Model, c["id"])
        assert row_c.download_url == "https://example.test/c-original.ysm"
        assert row_c.sha256_hash == hashlib.sha256(content_y).hexdigest()
        assert len(db.scalars(select(ModelVersion).where(ModelVersion.model_id == c["id"])).all()) == 1

    url_confirmed = client.patch(
        f"/api/models/{c['id']}",
        headers=bearer(jwt2),
        json={**patch_payload, "confirm_duplicate": True},
    )
    assert url_confirmed.status_code == 200, url_confirmed.text
    updated_c = url_confirmed.json()
    assert updated_c["download_url"] == "https://example.test/c-duplicate.ysm"
    assert updated_c["sha256_hash"] == sha_x
    assert updated_c["duplicate_sha256"] is True and updated_c["duplicate_count"] == 2
    assert {m["id"] for m in updated_c["duplicate_models"]} == {a["id"], b["id"]}
    with app.state.session_factory() as db:
        versions = db.scalars(
            select(ModelVersion).where(ModelVersion.model_id == c["id"]).order_by(ModelVersion.id)
        ).all()
        assert len(versions) == 2 and versions[-1].sha256_hash == sha_x and versions[-1].is_current is True


def test_duplicate_sha256_index_is_ordinary_not_unique_and_migration_idempotent(app):
    engine = app.state.engine
    init_database(engine)  # 重复执行旧库就地迁移应幂等
    inspector = inspect(engine)
    model_indexes = inspector.get_indexes("models")
    sha_indexes = [idx for idx in model_indexes if list(idx.get("column_names") or []) == ["sha256_hash"]]
    assert sha_indexes, "models.sha256_hash 应有普通索引用于查重"
    assert all(not idx.get("unique") for idx in sha_indexes), "models.sha256_hash 不能有全局唯一索引"
    assert any(idx.get("name") == "ix_models_sha256_hash" for idx in sha_indexes)
    model_uniques = inspector.get_unique_constraints("models")
    assert all(set(u.get("column_names") or []) != {"sha256_hash"} for u in model_uniques)
    version_indexes = inspector.get_indexes("model_versions")
    assert all(
        not (idx.get("unique") and list(idx.get("column_names") or []) == ["sha256_hash"])
        for idx in version_indexes
    )
    version_uniques = inspector.get_unique_constraints("model_versions")
    assert all(set(u.get("column_names") or []) != {"sha256_hash"} for u in version_uniques)


def test_duplicate_sha256_frontend_contract(client):
    html = client.get("/admin/").text
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text
    assert 'id="model-duplicate-warning"' in html
    assert 'id="edit-model-duplicate-warning"' in html
    assert 'id="edit-model-duplicate-info"' in html
    assert 'id="setting-duplicate-block"' in js
    for marker in (
        "function askDuplicateConfirm",
        "async function submitWithDuplicateConfirm",
        "confirm_duplicate",
        "duplicate_sha256",
        "我确认有权",
        "平台已存在内容完全相同的模型，请确认是否为本人作品或有权重复登记。",
        "if (!confirmed) return null;",
        "adminDuplicateDetailsHtml",
        "疑似重复",
        "duplicate_count",
        "duplicate_models",
        "duplicate_sha256_block_upload",
    ):
        assert marker in js, marker
    assert ".duplicate-warning" in css and ".duplicate-badge" in css and ".duplicate-details" in css
    # 注册 / 更新 API 请求均走 submitWithDuplicateConfirm，取消不提交第二次请求
    assert 'warningId: "model-duplicate-warning"' in js
    assert 'warningId: "edit-model-duplicate-warning"' in js
