"""分享链接有效期与领取人数上限增量测试。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, inspect, select, text

from app.models import Authorization
from app.database import init_database
from support import (
    PLAYER1_UUID,
    PLAYER2_UUID,
    PLAYER3_UUID,
    bearer,
    login_token,
    upload_model,
)


def _setup(client, add_user):
    add_user("share_limit_author", role="author")
    add_user("share_limit_admin", role="admin")
    add_user("share_limit_player1", role="player", minecraft_uuid=PLAYER1_UUID)
    add_user("share_limit_player2", role="player", minecraft_uuid=PLAYER2_UUID)
    add_user("share_limit_player3", role="player", minecraft_uuid=PLAYER3_UUID)
    author = login_token(client, "share_limit_author")
    admin = login_token(client, "share_limit_admin")
    p1 = login_token(client, "share_limit_player1")
    p2 = login_token(client, "share_limit_player2")
    p3 = login_token(client, "share_limit_player3")
    saved = client.put(
        "/api/admin/settings",
        headers=bearer(admin),
        json={"public_base_url": "https://share-limit.example.test"},
    )
    assert saved.status_code == 200, saved.text
    model = upload_model(
        client, author, "分享限制模型", b"share-limit-content", is_public=False
    ).json()
    return author, admin, p1, p2, p3, model


def _create_link(client, author_token: str, model_id: int, payload=None):
    response = client.post(
        f"/api/models/{model_id}/share-link",
        headers=bearer(author_token),
        json=payload,
    )
    assert response.status_code == 201, response.text
    data = response.json()
    token = data["share_url"].rsplit("/claim/", 1)[1]
    return data, token


def test_share_link_default_permanent_unlimited_and_claim_count_idempotent(client, add_user):
    author, _admin, p1, _p2, _p3, model = _setup(client, add_user)
    link, token = _create_link(client, author, model["id"])
    assert link["expires_at"] is None
    assert link["max_claims"] is None
    assert link["remaining_claims"] is None
    assert link["expired"] is False
    assert link["claim_count"] == 0

    claimed = client.post(f"/api/claim/{token}", headers=bearer(p1))
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["already_authorized"] is False
    again = client.post(f"/api/claim/{token}", headers=bearer(p1))
    assert again.status_code == 200 and again.json()["already_authorized"] is True
    current = client.get(f"/api/models/{model['id']}/share-link", headers=bearer(author)).json()
    assert current["claim_count"] == 1
    assert current["max_claims"] is None and current["remaining_claims"] is None


def test_share_link_max_claims_blocks_new_claims_but_allows_idempotent_repeat(app, client, add_user):
    author, _admin, p1, p2, p3, model = _setup(client, add_user)
    link, token = _create_link(client, author, model["id"], {"max_claims": 2})
    assert link["max_claims"] == 2 and link["remaining_claims"] == 2
    assert link["expires_at"] is None

    first = client.post(f"/api/claim/{token}", headers=bearer(p1))
    second = client.post(f"/api/claim/{token}", headers=bearer(p2))
    assert first.status_code == 200 and second.status_code == 200, (first.text, second.text)
    current = client.get(f"/api/models/{model['id']}/share-link", headers=bearer(author)).json()
    assert current["claim_count"] == 2 and current["remaining_claims"] == 0

    rejected = client.post(f"/api/claim/{token}", headers=bearer(p3))
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["detail"] == {
        "code": "share_link_claim_limit_reached",
        "message": "领取人数已达上限",
    }
    current = client.get(f"/api/models/{model['id']}/share-link", headers=bearer(author)).json()
    assert current["claim_count"] == 2
    # 失败时不创建第三人的授权
    with app.state.session_factory() as db:
        assert db.scalar(
            select(Authorization).where(
                Authorization.model_id == model["id"], Authorization.player_uuid == PLAYER3_UUID
            )
        ) is None

    # 已拥有有效授权的玩家在满员时重复打开仍幂等成功，不增加 claim_count
    repeat = client.post(f"/api/claim/{token}", headers=bearer(p1))
    assert repeat.status_code == 200 and repeat.json()["already_authorized"] is True
    current = client.get(f"/api/models/{model['id']}/share-link", headers=bearer(author)).json()
    assert current["claim_count"] == 2

    # 调高上限立即生效：第三人可以领取
    raised = client.patch(
        f"/api/models/{model['id']}/share-link",
        headers=bearer(author),
        json={"max_claims": 3},
    )
    assert raised.status_code == 200, raised.text
    assert raised.json()["max_claims"] == 3 and raised.json()["remaining_claims"] == 1
    third = client.post(f"/api/claim/{token}", headers=bearer(p3))
    assert third.status_code == 200, third.text
    current = client.get(f"/api/models/{model['id']}/share-link", headers=bearer(author)).json()
    assert current["claim_count"] == 3 and current["remaining_claims"] == 0


def test_share_link_expiry_preview_claim_and_patch_settings(app, client, add_user):
    author, _admin, p1, p2, _p3, model = _setup(client, add_user)
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    link, token = _create_link(
        client,
        author,
        model["id"],
        {"expires_at": past, "max_claims": 1},
    )
    assert link["expired"] is True
    assert link["expires_at"] is not None and link["max_claims"] == 1

    preview = client.get(f"/api/share/{token}")
    assert preview.status_code == 409, preview.text
    assert preview.json()["detail"] == {"code": "share_link_expired", "message": "链接已过期"}
    expired_claim = client.post(f"/api/claim/{token}", headers=bearer(p1))
    assert expired_claim.status_code == 409, expired_claim.text
    assert expired_claim.json()["detail"]["code"] == "share_link_expired"
    current = client.get(f"/api/models/{model['id']}/share-link", headers=bearer(author)).json()
    assert current["claim_count"] == 0
    with app.state.session_factory() as db:
        assert db.scalar(select(Authorization).where(Authorization.model_id == model["id"])) is None

    # 修改为 7 天有效、2 人上限：立即生效
    patched = client.patch(
        f"/api/models/{model['id']}/share-link",
        headers=bearer(author),
        json={"expires_in_days": 7, "max_claims": 2},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["expired"] is False and body["max_claims"] == 2 and body["remaining_claims"] == 2
    assert body["expires_at"] is not None
    assert client.get(f"/api/share/{token}").status_code == 200
    claimed = client.post(f"/api/claim/{token}", headers=bearer(p1))
    assert claimed.status_code == 200, claimed.text

    # 修改为永久有效、不限制人数（max_claims=0 也视为不限制）
    patched2 = client.patch(
        f"/api/models/{model['id']}/share-link",
        headers=bearer(author),
        json={"expires_at": None, "max_claims": 0},
    )
    assert patched2.status_code == 200, patched2.text
    body2 = patched2.json()
    assert body2["expires_at"] is None and body2["expired"] is False
    assert body2["max_claims"] == 0 and body2["remaining_claims"] is None
    second = client.post(f"/api/claim/{token}", headers=bearer(p2))
    assert second.status_code == 200, second.text

    # 两个有效期参数互斥；负数 / 0 天 / 非法上限被拒绝
    both = client.patch(
        f"/api/models/{model['id']}/share-link",
        headers=bearer(author),
        json={"expires_in_days": 1, "expires_at": past},
    )
    assert both.status_code == 422
    assert client.patch(
        f"/api/models/{model['id']}/share-link",
        headers=bearer(author),
        json={"max_claims": -1},
    ).status_code == 422
    assert client.patch(
        f"/api/models/{model['id']}/share-link",
        headers=bearer(author),
        json={"expires_in_days": 0},
    ).status_code == 422


def test_share_link_expiry_limits_frontend_contract(client):
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text
    for marker in (
        "share-link-settings",
        "share-expiry-mode",
        "share-expires-days",
        "share-expires-at",
        "share-max-claims-mode",
        "share-max-claims",
        "readShareLinkSettings",
        "handleSaveShareLinkSettings",
        "save-settings",
        "expires_in_days",
        "max_claims",
        "expires_at",
        "永久有效",
        "指定天数",
        "指定到期时间",
        "领取人数上限",
        "已过期",
        "已满员",
        "剩余",
        "share_link_expired",
        "share_link_claim_limit_reached",
        "链接已过期",
        "领取人数已达上限",
    ):
        assert marker in js, marker
    assert ".share-link-settings" in css


def test_legacy_share_links_table_gets_nullable_expiry_and_max_claims_columns(workdir):
    db_path = workdir / "legacy_share_links.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE model_share_links ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, model_id INTEGER NOT NULL, "
                    "token_hash VARCHAR(64) NOT NULL, token_cipher TEXT NOT NULL, "
                    "token_prefix VARCHAR(16) NOT NULL, enabled BOOLEAN NOT NULL, "
                    "claim_count INTEGER NOT NULL, created_at DATETIME NOT NULL, revoked_at DATETIME)"
                )
            )
        init_database(engine)
        columns = {col["name"] for col in inspect(engine).get_columns("model_share_links")}
        assert {"expires_at", "max_claims"} <= columns
        # 幂等：重复执行不报错
        init_database(engine)
    finally:
        engine.dispose()
