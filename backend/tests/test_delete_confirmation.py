"""删除类操作后端二次确认：缺确认 422、取消式载荷不执行、确认后才删除、权限与最后管理员保护。"""

from __future__ import annotations

from sqlalchemy import select

from app.models import Model, User, utcnow
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login,
    login_token,
    make_png,
    make_ysm,
    upload_model,
)


def _author(client, add_user, username="confirm_author"):
    add_user(username, role="author", minecraft_uuid=AUTHOR_UUID)
    return bearer(login_token(client, username))


def _admin(client, add_user, username="confirm_admin"):
    add_user(username)
    return bearer(login_token(client, username))


def _code(response):
    detail = response.json().get("detail")
    return detail.get("code") if isinstance(detail, dict) else None


def test_missing_or_cancelled_confirmation_never_deletes(app, client, add_user):
    author_headers = _author(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    add_user("confirm_player", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "confirm_player")
    model = upload_model(client, author_token, "确认保护模型", b"confirm-protect", is_public=False).json()
    model_id = model["id"]
    granted = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    ).json()
    with app.state.session_factory() as db:
        file_path = app.state.settings.storage_base_dir / "storage" / db.get(Model, model_id).local_path
    assert file_path.is_file()

    # 授权撤销：无 body / 未勾选 / 立即操作未确认立即 -> 422，授权仍有效
    auth_url = f"/api/models/{model_id}/authorizations/{granted['id']}?mode=immediate"
    missing = client.request("DELETE", auth_url, headers=author_headers)
    assert missing.status_code == 422 and _code(missing) == "confirmation_required"
    not_checked = client.request("DELETE", auth_url, headers=author_headers, json={"confirm": False, "confirm_text": ""})
    assert not_checked.status_code == 422 and _code(not_checked) == "confirmation_required"
    no_immediate = client.request(
        "DELETE",
        auth_url,
        headers=author_headers,
        json=confirmation("", immediate=False),
    )
    assert no_immediate.status_code == 422 and _code(no_immediate) == "confirmation_immediate_required"
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model_id]

    # 模型删除：无确认 / 名称不匹配 / 立即删除未勾选 -> 422，模型与文件都还在
    delete_url = f"/api/models/{model_id}?mode=immediate"
    assert client.request("DELETE", delete_url, headers=author_headers).status_code == 422
    wrong_name = client.request(
        "DELETE", delete_url, headers=author_headers, json=confirmation("错误名称")
    )
    assert wrong_name.status_code == 422 and _code(wrong_name) == "confirmation_text_mismatch"
    no_immediate_ack = client.request(
        "DELETE",
        delete_url,
        headers=author_headers,
        json={"confirm": True, "confirm_text": model["name"], "acknowledge_immediate": False},
    )
    assert no_immediate_ack.status_code == 422 and _code(no_immediate_ack) == "confirmation_immediate_required"
    with app.state.session_factory() as db:
        assert db.get(Model, model_id).status == "active"
    assert file_path.is_file()

    # 7 天缓冲同样需要二次确认；确认后只是进入 pending_delete，文件不立即物理删除
    buffered = client.request(
        "DELETE",
        f"/api/models/{model_id}?mode=buffer",
        headers=author_headers,
        json=confirmation(model["name"], immediate=False),
    )
    assert buffered.status_code == 204
    with app.state.session_factory() as db:
        row = db.get(Model, model_id)
        assert row.status == "pending_delete" and row.delete_after is not None and row.purged_at is None
    assert file_path.is_file()
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model_id]
    # 取消缓冲（安全恢复操作，无需删除确认）
    assert client.post(f"/api/models/{model_id}/cancel-delete", headers=author_headers).status_code == 200


def test_confirmed_physical_cover_cleanup_and_takedown_operations(app, client, add_user):
    author_headers = _author(client, add_user, "confirm_author2")
    admin_headers = _admin(client, add_user, "confirm_admin2")
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    add_user("confirm_player2", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "confirm_player2")
    model = upload_model(client, author_token, "确认执行模型", b"confirm-exec", is_public=True).json()
    model_id = model["id"]
    assert client.post(f"/api/market/models/{model_id}/claim", headers=bearer(player_token)).status_code == 200
    with app.state.session_factory() as db:
        row = db.get(Model, model_id)
        stored_path = row.local_path
    root = app.state.settings.storage_base_dir / "storage"
    assert (root / stored_path).is_file()

    # 封面物理删除：必须勾选立即确认
    png = make_png()
    assert client.post(
        f"/api/models/{model_id}/cover", headers=author_headers, files={"file": ("cover.png", png, "image/png")}
    ).status_code == 200
    with app.state.session_factory() as db:
        cover = db.get(Model, model_id).cover_image_path
    assert (root / cover).is_file()
    assert client.request("DELETE", f"/api/models/{model_id}/cover", headers=author_headers).status_code == 422
    not_immediate = client.request(
        "DELETE",
        f"/api/models/{model_id}/cover",
        headers=author_headers,
        json={"confirm": True, "acknowledge_immediate": False},
    )
    assert not_immediate.status_code == 422 and _code(not_immediate) == "confirmation_immediate_required"
    assert (root / cover).is_file()
    assert client.request(
        "DELETE",
        f"/api/models/{model_id}/cover",
        headers=author_headers,
        json=confirmation(),
    ).status_code == 204
    assert not (root / cover).exists()

    # 管理员下架：无确认 / 名称不匹配 -> 422；确认后才下架并可按模式撤销授权
    takedown_url = f"/api/admin/models/{model_id}/takedown"
    assert client.post(takedown_url, headers=admin_headers, json={"revoke_authorizations": True}).status_code == 422
    wrong = client.post(
        takedown_url,
        headers=admin_headers,
        json={"revoke_authorizations": True, "confirmation": confirmation("wrong-name")},
    )
    assert wrong.status_code == 422 and _code(wrong) == "confirmation_text_mismatch"
    assert client.get(f"/api/admin/models/{model_id}", headers=admin_headers).json()["status"] == "active"
    takedown = client.post(
        takedown_url,
        headers=admin_headers,
        json={
            "revoke_authorizations": True,
            "revoke_mode": "immediate",
            "confirmation": confirmation(model["name"]),
        },
    )
    assert takedown.status_code == 200 and takedown.json()["status"] == "taken_down"
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []

    # 恢复并重新授权 → 删除模型 → 清理任务必须带确认口令，确认后才物理清理
    assert client.post(f"/api/admin/models/{model_id}/restore-takedown", headers=admin_headers).status_code == 200
    assert client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    ).status_code == 201
    assert client.request(
        "DELETE",
        f"/api/models/{model_id}?mode=immediate",
        headers=author_headers,
        json=confirmation(str(model_id)),
    ).status_code == 204
    with app.state.session_factory() as db:
        row = db.get(Model, model_id)
        assert row.status == "deleted" and row.purged_at is None
        row.purge_after = utcnow().replace(tzinfo=None)
        db.commit()
    assert (root / stored_path).is_file()

    assert client.post("/api/admin/cleanup/run", headers=admin_headers).status_code == 422
    wrong_phrase = client.post(
        "/api/admin/cleanup/run",
        headers=admin_headers,
        json={"confirm": True, "confirm_text": "清理", "acknowledge_immediate": False},
    )
    assert wrong_phrase.status_code == 422 and _code(wrong_phrase) == "confirmation_immediate_required"
    bad_phrase = client.post(
        "/api/admin/cleanup/run",
        headers=admin_headers,
        json={"confirm": True, "confirm_text": "wrong", "acknowledge_immediate": True},
    )
    assert bad_phrase.status_code == 422 and _code(bad_phrase) == "confirmation_text_mismatch"
    assert (root / stored_path).is_file()
    cleaned = client.post("/api/admin/cleanup/run", headers=admin_headers, json=confirmation("清理"))
    assert cleaned.status_code == 200 and cleaned.json()["models_purged"] >= 1
    assert not (root / stored_path).exists()
    with app.state.session_factory() as db:
        assert db.get(Model, model_id).status == "purged"
        assert db.get(Model, model_id) is not None  # 版本与审计墓碑保留


def test_delete_permissions_last_admin_and_author_model_guards_still_enforced(app, client, add_user):
    admin_headers = _admin(client, add_user, "confirm_admin3")
    author_headers = _author(client, add_user, "confirm_author3")
    add_user("confirm_author_other", role="author", minecraft_uuid=None)
    other_author_headers = bearer(login_token(client, "confirm_author_other"))
    model = upload_model(
        client,
        author_headers["Authorization"].split(" ", 1)[1],
        "权限保护模型",
        b"permission-guard",
        is_public=True,
    ).json()
    model_id = model["id"]
    # 非所有者作者 / 非管理员即使带了合法确认也不能删除
    forbidden = client.request(
        "DELETE",
        f"/api/models/{model_id}?mode=immediate",
        headers=other_author_headers,
        json=confirmation(str(model_id)),
    )
    assert forbidden.status_code == 403
    player_id = add_user("confirm_player3", role="player", minecraft_uuid=PLAYER1_UUID)
    player_headers = bearer(login_token(client, "confirm_player3"))
    assert login_token(client, "confirm_player3")
    assert client.request(
        "DELETE",
        f"/api/admin/users/{player_id}",
        headers=player_headers,
        json=confirmation("confirm_player3"),
    ).status_code == 403
    assert client.get(f"/api/models/{model_id}", headers=author_headers).json()["name"] == "权限保护模型"

    # 最后一个管理员：带完整确认仍然 409，账号保持 active
    with app.state.session_factory() as db:
        admin = db.scalar(select(User).where(User.username == "confirm_admin3"))
        admin_id = admin.id
    last = client.request(
        "DELETE",
        f"/api/admin/users/{admin_id}",
        headers=admin_headers,
        json=confirmation("confirm_admin3"),
    )
    assert last.status_code == 409 and last.json()["detail"]["code"] == "last_admin"
    assert login(client, "confirm_admin3").status_code == 200
    assert client.get("/api/auth/me", headers=admin_headers).status_code == 200

    # 作者仍有未处理模型：带完整确认仍然 409，需先转移或下架
    with app.state.session_factory() as db:
        author = db.scalar(select(User).where(User.username == "confirm_author3"))
        author_id = author.id
    blocked = client.request(
        "DELETE",
        f"/api/admin/users/{author_id}",
        headers=admin_headers,
        json=confirmation("confirm_author3"),
    )
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "author_has_models"
    assert login(client, "confirm_author3").status_code == 200

    # 拒绝待审批作者（物理删除 pending 行）同样必须确认
    pending_id = add_user("confirm_pending", role="author", status="pending")
    reject_url = f"/api/admin/users/{pending_id}/reject"
    assert client.post(reject_url, headers=admin_headers).status_code == 422
    assert client.post(reject_url, headers=admin_headers, json=confirmation("wrong")).status_code == 422
    assert client.post(reject_url, headers=admin_headers, json=confirmation("confirm_pending")).status_code == 204
    with app.state.session_factory() as db:
        assert db.get(User, pending_id) is None

    # 软删除普通用户：必须确认名称与立即勾选；确认后账号被软删除（行保留）
    user_delete = f"/api/admin/users/{player_id}"
    assert client.request("DELETE", user_delete, headers=admin_headers).status_code == 422
    assert client.request(
        "DELETE", user_delete, headers=admin_headers, json={"confirm": True, "confirm_text": "confirm_player3", "acknowledge_immediate": False}
    ).status_code == 422
    assert client.request(
        "DELETE", user_delete, headers=admin_headers, json=confirmation("confirm_player3")
    ).status_code == 204
    assert login(client, "confirm_player3").status_code == 403
    with app.state.session_factory() as db:
        row = db.get(User, player_id)
        assert row is not None and row.status == "deleted" and row.deleted_at is not None


def test_unpublish_revoke_requires_confirmation_for_patch_and_file_upload(client, add_user):
    author_headers = _author(client, add_user, "confirm_author4")
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    add_user("confirm_player4", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "confirm_player4")
    model = upload_model(client, author_token, "取消公开确认模型", b"unpublish-confirm", is_public=True).json()
    model_id = model["id"]
    assert client.post(f"/api/market/models/{model_id}/claim", headers=bearer(player_token)).status_code == 200

    no_confirm = client.patch(
        f"/api/models/{model_id}",
        headers=author_headers,
        json={"is_public": False, "unpublish_authorization_action": "revoke"},
    )
    assert no_confirm.status_code == 422 and _code(no_confirm) == "confirmation_required"
    assert client.get(f"/api/models/{model_id}", headers=author_headers).json()["is_public"] is True
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model_id]

    wrong_name = client.patch(
        f"/api/models/{model_id}",
        headers=author_headers,
        json={
            "is_public": False,
            "unpublish_authorization_action": "revoke",
            "confirmation": confirmation("wrong-name"),
        },
    )
    assert wrong_name.status_code == 422 and _code(wrong_name) == "confirmation_text_mismatch"
    ok = client.patch(
        f"/api/models/{model_id}",
        headers=author_headers,
        json={
            "is_public": False,
            "unpublish_authorization_action": "revoke",
            "confirmation": confirmation(str(model_id)),
        },
    )
    assert ok.status_code == 200 and ok.json()["is_public"] is False
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    assert any(
        n["type"] == "authorization_revoked"
        for n in client.get("/api/notifications", headers=bearer(player_token)).json()["items"]
    )

    # 重新公开并按 UUID 授权 → 通过重新上传文件取消公开并撤销授权：Form 版确认字段同样校验
    assert client.patch(f"/api/models/{model_id}", headers=author_headers, json={"is_public": True}).status_code == 200
    assert client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    ).status_code == 201
    new_bytes = make_ysm(b"unpublish-file-confirm")
    missing_form_confirm = client.post(
        f"/api/models/{model_id}/file",
        headers=author_headers,
        data={"is_public": "false", "unpublish_authorization_action": "revoke", "unpublish_revoke_mode": "immediate"},
        files={"file": ("model.ysm", new_bytes, "application/octet-stream")},
    )
    assert missing_form_confirm.status_code == 422 and _code(missing_form_confirm) == "confirmation_required"
    assert client.get(f"/api/models/{model_id}", headers=author_headers).json()["is_public"] is True
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model_id]
    confirmed = client.post(
        f"/api/models/{model_id}/file",
        headers=author_headers,
        data={
            "is_public": "false",
            "unpublish_authorization_action": "revoke",
            "unpublish_revoke_mode": "immediate",
            "confirm": "true",
            "confirm_text": str(model_id),
            "acknowledge_immediate": "true",
        },
        files={"file": ("model.ysm", new_bytes, "application/octet-stream")},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["is_public"] is False
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
