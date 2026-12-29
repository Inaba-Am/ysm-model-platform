"""阶段一增量：7 天缓冲/立即执行、取消、到期清理、站内通知、管理员用户/作者/模型管理。"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.models import Authorization, Model, ModelVersion, Notification, User, utcnow
from support import (
    AUTHOR_UUID,
    GHOST_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login,
    login_token,
    upload_model,
)


def _admin(client, add_user, username="rootadmin"):
    add_user(username)
    return bearer(login_token(client, username))


def _author(client, add_user, username="author_one", uuid=AUTHOR_UUID):
    add_user(username, role="author", minecraft_uuid=uuid, minecraft_name=username.title())
    return bearer(login_token(client, username))


def _user_id(app, username: str) -> int:
    with app.state.session_factory() as db:
        return db.scalar(select(User.id).where(User.username == username))


def _cleanup(client, admin_headers):
    response = client.post("/api/admin/cleanup/run", headers=admin_headers, json=confirmation("清理"))
    assert response.status_code == 200, response.text
    return response.json()


def _make_due(app, model_cls, row_id: int, field: str, *, past_days: int = 1) -> None:
    with app.state.session_factory() as db:
        row = db.get(model_cls, row_id)
        setattr(row, field, utcnow() - timedelta(days=past_days))
        db.commit()


def test_authorization_revoke_buffer_cancel_cleanup_and_notifications(app, client, add_user):
    author_headers = _author(client, add_user)
    admin_headers = _admin(client, add_user)
    add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "player_one")
    model = upload_model(client, author_headers["Authorization"].split(" ", 1)[1], "授权生命周期", b"lifecycle", is_public=False).json()
    granted = client.post(
        f"/api/models/{model['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    assert granted.status_code == 201
    auth_id = granted.json()["id"]
    assert client.get("/api/models/mine", headers=bearer(player_token)).json()[0]["id"] == model["id"]

    # 7 天缓冲撤销：仍可访问 + 收到开始通知
    buffered = client.request("DELETE",
        f"/api/models/{model['id']}/authorizations/{auth_id}?mode=buffer",
        headers=author_headers,
        json=confirmation(),
    )
    assert buffered.status_code == 204
    auths = client.get(f"/api/models/{model['id']}/authorizations", headers=author_headers).json()
    assert auths[0]["status"] == "pending_revoke" and auths[0]["revoke_after"]
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model["id"]]
    unread = client.get("/api/notifications/unread-count", headers=bearer(player_token)).json()
    assert unread["unread_count"] >= 1
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "authorization_revoke_scheduled" for n in listed["items"])

    # 缓冲期间可以取消
    cancelled = client.post(
        f"/api/models/{model['id']}/authorizations/{auth_id}/cancel-revoke", headers=author_headers
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "active"
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model["id"]]
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "authorization_revoke_cancelled" for n in listed["items"])

    # 再次进入缓冲并到期执行；授权行保留为 revoked 墓碑
    assert client.request("DELETE",
        f"/api/models/{model['id']}/authorizations/{auth_id}?mode=buffer",
        headers=author_headers,
        json=confirmation(),
    ).status_code == 204
    _make_due(app, Authorization, auth_id, "revoke_after")
    result = _cleanup(client, admin_headers)
    assert result["authorizations_revoked"] >= 1
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    with app.state.session_factory() as db:
        row = db.get(Authorization, auth_id)
        assert row.status == "revoked" and row.revoked_at is not None and row.purged_at is None
        assert row.purge_after is not None
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "authorization_revoked" for n in listed["items"])

    # 7 天后清理只标记 purged_at，保留审计行；再授权恢复为 active
    _make_due(app, Authorization, auth_id, "purge_after")
    result = _cleanup(client, admin_headers)
    assert result["authorizations_purged"] >= 1
    with app.state.session_factory() as db:
        row = db.get(Authorization, auth_id)
        assert row is not None and row.status == "revoked" and row.purged_at is not None
    regranted = client.post(
        f"/api/models/{model['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    assert regranted.status_code == 201 and regranted.json()["id"] == auth_id
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert listed["total"] >= 4

    # 立即撤销：立即失效并通知
    immediate = client.request("DELETE",
        f"/api/models/{model['id']}/authorizations/{auth_id}?mode=immediate",
        headers=author_headers,
        json=confirmation(),
    )
    assert immediate.status_code == 204
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    with app.state.session_factory() as db:
        row = db.get(Authorization, auth_id)
        assert row.status == "revoked" and row.revoked_at is not None
        assert row.purge_after > utcnow().replace(tzinfo=None)
    # 下载立即被拒绝
    assert client.get(f"/api/models/{model['id']}/download", headers=bearer(player_token)).status_code == 403
    # 已读接口
    items = client.get("/api/notifications", headers=bearer(player_token)).json()["items"]
    target = next(n for n in items if not n["is_read"])
    marked = client.post(f"/api/notifications/{target['id']}/read", headers=bearer(player_token))
    assert marked.status_code == 200 and marked.json()["is_read"] is True
    read_all = client.post("/api/notifications/read-all", headers=bearer(player_token))
    assert read_all.status_code == 200
    assert client.get("/api/notifications/unread-count", headers=bearer(player_token)).json()["unread_count"] == 0


def test_unlinked_uuid_notifications_visible_after_account_is_verified(app, client, add_user):
    author_headers = _author(client, add_user, "author_notify")
    model = upload_model(client, author_headers["Authorization"].split(" ", 1)[1], "预授权通知", b"ghost-notify", is_public=False).json()
    granted = client.post(
        f"/api/models/{model['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    ).json()
    assert granted["user_id"] is None
    assert client.request("DELETE",
        f"/api/models/{model['id']}/authorizations/{granted['id']}?mode=immediate",
        headers=author_headers,
        json=confirmation(),
    ).status_code == 204
    with app.state.session_factory() as db:
        row = db.scalar(select(Notification).where(Notification.player_uuid == GHOST_UUID))
        assert row is not None and row.user_id is None
    add_user("ghost_player", role="player", minecraft_uuid=GHOST_UUID, minecraft_name="GhostPlayer")
    token = login_token(client, "ghost_player")
    listed = client.get("/api/notifications", headers=bearer(token)).json()
    assert listed["total"] >= 1
    assert any(n["type"] == "authorization_revoked" for n in listed["items"])


def test_model_delete_buffer_cancel_immediate_and_cleanup(app, client, add_user):
    author_headers = _author(client, add_user)
    admin_headers = _admin(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "player_one")
    model = upload_model(client, author_token, "会删除的模型", b"delete-me", is_public=True).json()
    assert client.post(f"/api/market/models/{model['id']}/claim", headers=bearer(player_token)).status_code == 200
    with app.state.session_factory() as db:
        row = db.get(Model, model["id"])
        stored_path = row.local_path
        version_ids = [v.id for v in db.scalars(select(ModelVersion).where(ModelVersion.model_id == model["id"])).all()]
    root = app.state.settings.storage_base_dir / "storage"
    assert (root / stored_path).is_file()
    assert client.get(f"/api/market/models/{model['id']}").status_code == 200

    # 7 天缓冲删除：模型可见但市场隐藏，已授权者仍可使用；取消后恢复
    assert client.request("DELETE", f"/api/models/{model['id']}?mode=buffer", headers=author_headers, json=confirmation(str(model['id']))).status_code == 204
    pending = client.get(f"/api/models/{model['id']}", headers=author_headers).json()
    assert pending["status"] == "pending_delete" and pending["delete_after"]
    assert client.get(f"/api/market/models/{model['id']}").status_code == 404
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model["id"]]
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "model_delete_scheduled" for n in listed["items"])
    # 缓冲期内再次删除 409
    assert client.request("DELETE", f"/api/models/{model['id']}?mode=buffer", headers=author_headers, json=confirmation(str(model['id']))).status_code == 409
    cancelled = client.post(f"/api/models/{model['id']}/cancel-delete", headers=author_headers)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "active"
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "model_delete_cancelled" for n in listed["items"])

    # 缓冲到期：清理任务执行删除与清理（保留版本记录）
    assert client.request("DELETE", f"/api/models/{model['id']}?mode=buffer", headers=author_headers, json=confirmation(str(model['id']))).status_code == 204
    _make_due(app, Model, model["id"], "delete_after")
    result = _cleanup(client, admin_headers)
    assert result["models_deleted"] >= 1 and result["models_purged"] >= 1
    with app.state.session_factory() as db:
        row = db.get(Model, model["id"])
        assert row.status == "purged" and row.purged_at is not None
        versions = db.scalars(select(ModelVersion).where(ModelVersion.model_id == model["id"])).all()
        assert len(versions) == len(version_ids) and all(v.file_deleted_at is not None for v in versions)
        auth = db.scalar(select(Authorization).where(Authorization.model_id == model["id"]))
        assert auth.status == "revoked"
    assert not (root / stored_path).exists()
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    listed = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "model_deleted" for n in listed["items"])

    # 立即删除：立即撤权与隐藏，但宽限期内不物理移除
    model2 = upload_model(client, author_token, "立即删除", b"delete-now", is_public=True).json()
    assert client.post(f"/api/market/models/{model2['id']}/claim", headers=bearer(player_token)).status_code == 200
    with app.state.session_factory() as db:
        stored2 = db.get(Model, model2["id"]).local_path
    assert client.request("DELETE", f"/api/models/{model2['id']}?mode=immediate", headers=author_headers, json=confirmation(str(model2['id']))).status_code == 204
    with app.state.session_factory() as db:
        row = db.get(Model, model2["id"])
        assert row.status == "deleted" and row.deleted_at is not None and row.purge_after > utcnow().replace(tzinfo=None)
    assert (root / stored2).is_file()
    assert client.get(f"/api/models/{model2['id']}", headers=author_headers).status_code == 404
    assert client.get(f"/api/models/{model2['id']}/download", headers=bearer(player_token)).status_code == 404
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    assert _cleanup(client, admin_headers)["models_purged"] == 0
    _make_due(app, Model, model2["id"], "purge_after")
    assert _cleanup(client, admin_headers)["models_purged"] >= 1
    assert not (root / stored2).exists()
    with app.state.session_factory() as db:
        assert db.get(Model, model2["id"]).status == "purged"
        assert db.get(Model, model2["id"]) is not None


def test_admin_user_author_model_management_queues_and_guards(app, client, add_user):
    admin1_headers = _admin(client, add_user, "rootadmin")
    add_user("rootadmin2")
    admin2_token = login_token(client, "rootadmin2")
    admin2_headers = bearer(admin2_token)
    author1_headers = _author(client, add_user, "author_one", AUTHOR_UUID)
    add_user("author_two", role="author", minecraft_uuid=None)
    author2_headers = bearer(login_token(client, "author_two"))
    add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="PlayerOne")
    player_token = login_token(client, "player_one")
    player_id = _user_id(app, "player_one")
    author1_id = _user_id(app, "author_one")
    author2_id = _user_id(app, "author_two")
    admin1_id = _user_id(app, "rootadmin")
    admin2_id = _user_id(app, "rootadmin2")

    model = upload_model(client, author1_headers["Authorization"].split(" ", 1)[1], "管理测试模型", b"admin-manage", is_public=True, version="1.0").json()
    assert client.post(f"/api/market/models/{model['id']}/claim", headers=bearer(player_token)).status_code == 200

    # 用户列表包含验证状态、已授权模型
    users = client.get("/api/admin/users?role=player", headers=admin1_headers)
    assert users.status_code == 200
    player_row = next(u for u in users.json() if u["id"] == player_id)
    assert player_row["minecraft_verified"] is True and player_row["minecraft_uuid"] == PLAYER1_UUID
    assert player_row["authorized_models"] and player_row["authorized_models"][0]["model_id"] == model["id"]
    auth_id = player_row["authorized_models"][0]["id"]

    # 作者列表包含模型数量与状态
    authors = client.get("/api/admin/users?role=author", headers=admin1_headers).json()
    author_row = next(a for a in authors if a["id"] == author1_id)
    assert author_row["model_count"] == 1 and author_row["status"] == "active"
    assert client.get("/api/admin/users?role=author&status=pending", headers=admin1_headers).status_code == 200

    # 管理员取消授权（缓冲）→ 出现在队列 → 取消缓冲
    assert client.request("DELETE", f"/api/admin/authorizations/{auth_id}?mode=buffer", headers=admin1_headers, json=confirmation()).status_code == 204
    queues = client.get("/api/admin/queues", headers=admin1_headers).json()
    assert any(item["id"] == auth_id for item in queues["pending_authorization_revocations"])
    assert client.post(f"/api/admin/authorizations/{auth_id}/cancel-revoke", headers=admin1_headers).json()["status"] == "active"
    assert client.request("DELETE", f"/api/admin/authorizations/{auth_id}?mode=immediate", headers=admin1_headers, json=confirmation()).status_code == 204
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    # 管理员可直接查看用户授权历史
    history = client.get(f"/api/admin/users/{player_id}/authorizations", headers=admin1_headers).json()
    assert history and history[0]["status"] == "revoked"

    # 禁用账号：登录与已有令牌立即失败；重新启用恢复
    disabled = client.patch(f"/api/admin/users/{player_id}", headers=admin1_headers, json={"status": "disabled"})
    assert disabled.status_code == 200 and disabled.json()["status"] == "disabled"
    assert client.get("/api/auth/me", headers=bearer(player_token)).status_code == 403
    assert login(client, "player_one").status_code == 403
    assert client.patch(f"/api/admin/users/{player_id}", headers=admin1_headers, json={"status": "active"}).status_code == 200
    assert login(client, "player_one").status_code == 200

    # 重置密码：返回一次性临时密码，旧密码失效，新密码可登录
    reset = client.post(f"/api/admin/users/{player_id}/reset-password", headers=admin1_headers, json={})
    assert reset.status_code == 200
    temp_password = reset.json()["temporary_password"]
    assert len(temp_password) >= 8
    assert reset.headers.get("cache-control") == "no-store"
    assert login(client, "player_one").status_code == 401
    assert login(client, "player_one", temp_password).status_code == 200
    assert client.post(
        f"/api/admin/users/{player_id}/reset-password",
        headers=admin1_headers,
        json={"new_password": "short"},
    ).status_code == 422
    assert client.post(
        f"/api/admin/users/{player_id}/reset-password",
        headers=admin1_headers,
        json={"new_password": "BrandNewPass#2026"},
    ).status_code == 200
    assert login(client, "player_one", "BrandNewPass#2026").status_code == 200
    player_token = login_token(client, "player_one", "BrandNewPass#2026")

    # 作者有未处理模型时不能删除；转移模型后可以删除作者
    blocked = client.request("DELETE", f"/api/admin/users/{author1_id}", headers=admin1_headers, json=confirmation("author_one"))
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "author_has_models"
    transferred = client.post(
        f"/api/admin/models/{model['id']}/transfer",
        headers=admin1_headers,
        json={"author_id": author2_id},
    )
    assert transferred.status_code == 200 and transferred.json()["author_id"] == author2_id
    assert client.get("/api/models", headers=author1_headers).json() == []
    assert [m["id"] for m in client.get("/api/models", headers=author2_headers).json()] == [model["id"]]
    assert client.request("DELETE", f"/api/admin/users/{author1_id}", headers=admin1_headers, json=confirmation("author_one")).status_code == 204
    assert client.get("/api/auth/me", headers=author1_headers).status_code == 401
    assert login(client, "author_one").status_code == 403
    # 软删除：默认列表排除，status=deleted / include_deleted 可查
    assert all(u["id"] != author1_id for u in client.get("/api/admin/users", headers=admin1_headers).json())
    deleted_list = client.get("/api/admin/users?status=deleted", headers=admin1_headers).json()
    assert [u["id"] for u in deleted_list] == [author1_id]
    assert deleted_list[0]["deleted_at"] is not None

    # 管理员模型列表 / 详情 / 下架 / 恢复
    admin_models = client.get("/api/admin/models?q=管理测试", headers=admin1_headers)
    assert admin_models.status_code == 200
    page = admin_models.json()
    assert page["total"] == 1
    admin_model = page["items"][0]
    assert admin_model["author_name"] and admin_model["author_username"] == "author_two"
    assert admin_model["total_authorization_count"] == 1 and admin_model["is_public"] is True
    assert client.get(f"/api/admin/models/{model['id']}", headers=admin1_headers).json()["id"] == model["id"]
    assert client.get("/api/admin/models?is_public=true", headers=admin1_headers).json()["total"] == 1
    takedown = client.post(
        f"/api/admin/models/{model['id']}/takedown",
        headers=admin1_headers,
        json={"revoke_authorizations": False, "confirmation": confirmation(str(model["id"]))},
    )
    assert takedown.status_code == 200 and takedown.json()["status"] == "taken_down"
    assert takedown.json()["is_public"] is False
    assert client.get(f"/api/market/models/{model['id']}").status_code == 404
    # 被管理员下架的模型作者不能自行重新公开
    republish = client.patch(f"/api/models/{model['id']}", headers=author2_headers, json={"is_public": True})
    assert republish.status_code == 409 and republish.json()["detail"]["code"] == "model_taken_down"
    restored = client.post(f"/api/admin/models/{model['id']}/restore-takedown", headers=admin1_headers)
    assert restored.status_code == 200 and restored.json()["status"] == "active"
    # 恢复授权给玩家，随后删除模型会产生给该玩家的通知
    regrant = client.post(
        f"/api/models/{model['id']}/authorizations",
        headers=author2_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    assert regrant.status_code == 201

    # 队列包含 awaiting_purge 与通知记录
    assert client.request("DELETE", f"/api/admin/models/{model['id']}?mode=immediate", headers=admin1_headers, json=confirmation(str(model['id']))).status_code == 204
    queues = client.get("/api/admin/queues", headers=admin1_headers).json()
    assert any(item["id"] == model["id"] for item in queues["awaiting_purge_models"])
    notes = client.get("/api/admin/notifications?type=model_deleted", headers=admin1_headers)
    assert notes.status_code == 200 and notes.json()["total"] >= 1
    assert any(item["username"] == "player_one" for item in notes.json()["items"])

    # 最后一个管理员保护：两个管理员时可以删一个；只剩一个时不能删/禁用/降级
    assert client.request("DELETE", f"/api/admin/users/{admin1_id}", headers=admin2_headers, json=confirmation("rootadmin")).status_code == 204
    last = client.request("DELETE", f"/api/admin/users/{admin2_id}", headers=admin2_headers, json=confirmation("rootadmin2"))
    assert last.status_code == 409 and last.json()["detail"]["code"] == "last_admin"
    assert client.patch(f"/api/admin/users/{admin2_id}", headers=admin2_headers, json={"status": "disabled"}).status_code == 409
    assert client.patch(f"/api/admin/users/{admin2_id}", headers=admin2_headers, json={"role": "player"}).status_code == 409
    assert client.get("/api/auth/me", headers=admin2_headers).status_code == 200
