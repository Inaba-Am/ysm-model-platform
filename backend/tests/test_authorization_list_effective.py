"""模型授权管理弹窗列表：只返回当前有效授权，已撤销历史不进入弹窗但审计保留。"""

from __future__ import annotations

from sqlalchemy import select

from app.models import Authorization
from support import (
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
)


def test_model_authorization_list_hides_revoked_and_keeps_active_history_and_audit(
    app, client, add_user
):
    add_user("authlist_author", role="author")
    add_user("authlist_admin", role="admin")
    player1_id = add_user("authlist_player1", role="player", minecraft_uuid=PLAYER1_UUID)
    add_user("authlist_player2", role="player", minecraft_uuid=PLAYER2_UUID)
    author_token = login_token(client, "authlist_author")
    admin_token = login_token(client, "authlist_admin")
    player1_token = login_token(client, "authlist_player1")
    author_headers = bearer(author_token)
    admin_headers = bearer(admin_token)

    model = upload_model(client, author_token, "授权列表过滤模型", b"auth-list-filter").json()
    model_id = model["id"]
    grant1 = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    grant2 = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER2_UUID},
    )
    assert grant1.status_code == 201 and grant2.status_code == 201
    auth1 = grant1.json()
    auth2 = grant2.json()

    listed = client.get(f"/api/models/{model_id}/authorizations", headers=author_headers)
    assert listed.status_code == 200
    assert {row["player_uuid"] for row in listed.json()} == {PLAYER1_UUID, PLAYER2_UUID}
    assert all(row["status"] == "active" for row in listed.json())

    # 立即撤销 player1：弹窗接口不再返回该记录，但数据库历史、管理员用户历史、队列与通知保留
    revoked = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth1['id']}?mode=immediate",
        headers=author_headers,
        json=confirmation(),
    )
    assert revoked.status_code == 204, revoked.text
    listed_after = client.get(f"/api/models/{model_id}/authorizations", headers=author_headers)
    assert listed_after.status_code == 200
    rows = listed_after.json()
    assert {row["player_uuid"] for row in rows} == {PLAYER2_UUID}
    assert auth1["id"] not in {row["id"] for row in rows}
    assert all(row["status"] == "active" for row in rows)

    with app.state.session_factory() as db:
        revoked_row = db.scalar(select(Authorization).where(Authorization.id == auth1["id"]))
        assert revoked_row is not None and revoked_row.status == "revoked"

    admin_user_history = client.get(
        f"/api/admin/users/{player1_id}/authorizations", headers=admin_headers
    )
    assert admin_user_history.status_code == 200
    assert auth1["id"] in {row["id"] for row in admin_user_history.json()}
    assert next(row for row in admin_user_history.json() if row["id"] == auth1["id"])["status"] == "revoked"

    queues = client.get("/api/admin/queues", headers=admin_headers)
    assert queues.status_code == 200
    assert auth1["id"] in {
        item["id"]
        for item in queues.json()["awaiting_purge_authorizations"]
    }

    notifications = client.get("/api/notifications", headers=bearer(player1_token))
    assert notifications.status_code == 200
    assert any(item["type"] == "authorization_revoked" for item in notifications.json()["items"])

    # 7 天缓冲撤销仍按既有语义显示为当前有效授权，并可取消撤销恢复 active
    buffered = client.request(
        "DELETE",
        f"/api/models/{model_id}/authorizations/{auth2['id']}?mode=buffer",
        headers=author_headers,
        json=confirmation(),
    )
    assert buffered.status_code == 204, buffered.text
    pending_rows = client.get(
        f"/api/models/{model_id}/authorizations", headers=author_headers
    ).json()
    pending = {row["id"]: row for row in pending_rows}
    assert pending[auth2["id"]]["status"] == "pending_revoke"
    assert pending[auth2["id"]]["revoke_after"]
    assert auth1["id"] not in pending
    cancelled = client.post(
        f"/api/models/{model_id}/authorizations/{auth2['id']}/cancel-revoke",
        headers=author_headers,
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "active"
    active_rows = client.get(
        f"/api/models/{model_id}/authorizations", headers=author_headers
    ).json()
    assert [row["id"] for row in active_rows] == [auth2["id"]]


def test_authorization_modal_frontend_renders_only_effective_rows(client):
    js = client.get("/admin/app.js").text
    assert 'const auths = await api(`/api/models/${modelId}/authorizations`);' in js
    assert 'a.status === "active"' in js
    assert 'a.status === "pending_revoke" && a.revoke_after && new Date(a.revoke_after).getTime() > Date.now()' in js
    assert '$("authz-count").textContent = String(auths.filter((a) => a.status === "active").length);' in js
    # 授权管理弹窗的撤销 / 取消撤销按钮仍保留
    assert 'data-revoke="${esc(a.id)}"' in js
    assert 'data-cancel-revoke="${esc(a.id)}"' in js
