"""每玩家有效授权上限（默认 10，可配置）与手动 UUID 授权满载提示增量测试。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Authorization, utcnow
from support import (
    GHOST_UUID,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
)

LIMIT_MESSAGE = "每个玩家最多拥有 {limit} 个有效授权，请先取消部分模型授权后再领取"
MANUAL_LIMIT_MESSAGE = "该 UUID 已达到最大有效授权数（{limit}），无法继续分配"


def _add_models(client, token: str, count: int, *, prefix: str, public: bool = False) -> list[dict]:
    models = []
    for index in range(count):
        response = upload_model(
            client,
            token,
            f"{prefix}-{index}",
            f"{prefix}-content-{index}".encode(),
            is_public=public,
        )
        assert response.status_code == 201, response.text
        models.append(response.json())
    return models


def _active_count(app, player_uuid: str) -> int:
    with app.state.session_factory() as db:
        return int(
            db.scalar(
                select(func.count())
                .select_from(Authorization)
                .where(Authorization.player_uuid == player_uuid, Authorization.status == "active")
            )
            or 0
        )


def test_default_limit_manual_grant_idempotent_revoke_and_admin_manual(app, client, add_user):
    add_user("limit_author", role="author")
    add_user("limit_admin", role="admin")
    author_token = login_token(client, "limit_author")
    admin_token = login_token(client, "limit_admin")
    author_headers = bearer(author_token)
    admin_headers = bearer(admin_token)

    settings = client.get("/api/admin/settings", headers=admin_headers)
    assert settings.status_code == 200
    assert settings.json()["max_authorizations_per_player"] == 10

    models = _add_models(client, author_token, 11, prefix="manual-limit")
    granted = []
    for index in range(10):
        response = client.post(
            f"/api/models/{models[index]['id']}/authorizations",
            headers=author_headers,
            json={"minecraft_uuid": GHOST_UUID},
        )
        assert response.status_code == 201, (index, response.text)
        granted.append(response.json())
    assert _active_count(app, GHOST_UUID) == 10

    # 第 11 个不同模型：作者手动授权被拒绝，提示明确是目标 UUID 满载
    rejected = client.post(
        f"/api/models/{models[10]['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert rejected.status_code == 409, rejected.text
    detail = rejected.json()["detail"]
    assert detail["code"] == "authorization_limit_reached"
    assert detail["message"] == MANUAL_LIMIT_MESSAGE.format(limit=10)
    assert _active_count(app, GHOST_UUID) == 10
    with app.state.session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(Authorization)
            .where(Authorization.model_id == models[10]["id"], Authorization.player_uuid == GHOST_UUID)
        ) == 0

    # 同一 UUID 已拥有当前模型授权：幂等成功，不新增、不占名额、不触发上限
    duplicate = client.post(
        f"/api/models/{models[0]['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == granted[0]["id"]
    assert _active_count(app, GHOST_UUID) == 10

    # 管理员手动授权同样受上限约束，并返回同样的明确提示
    admin_rejected = client.post(
        f"/api/models/{models[10]['id']}/authorizations",
        headers=admin_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert admin_rejected.status_code == 409, admin_rejected.text
    assert admin_rejected.json()["detail"] == {
        "code": "authorization_limit_reached",
        "message": MANUAL_LIMIT_MESSAGE.format(limit=10),
    }
    assert _active_count(app, GHOST_UUID) == 10

    # 立即撤销其中一个授权后名额释放，可再次授权第 11 个模型
    revoked = client.request(
        "DELETE",
        f"/api/models/{models[0]['id']}/authorizations/{granted[0]['id']}?mode=immediate",
        headers=author_headers,
        json=confirmation(),
    )
    assert revoked.status_code == 204, revoked.text
    assert _active_count(app, GHOST_UUID) == 9
    regranted = client.post(
        f"/api/models/{models[10]['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert regranted.status_code == 201, regranted.text
    assert _active_count(app, GHOST_UUID) == 10


def test_public_claim_share_claim_limit_and_admin_setting_changes(app, client, add_user):
    add_user("claim_limit_author", role="author")
    add_user("claim_limit_admin", role="admin")
    add_user("claim_limit_player", role="player", minecraft_uuid=PLAYER1_UUID)
    author_token = login_token(client, "claim_limit_author")
    admin_token = login_token(client, "claim_limit_admin")
    player_token = login_token(client, "claim_limit_player")
    author_headers = bearer(author_token)
    admin_headers = bearer(admin_token)
    player_headers = bearer(player_token)

    base_saved = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"public_base_url": "https://limit.example.test"},
    )
    assert base_saved.status_code == 200, base_saved.text

    models = _add_models(client, author_token, 12, prefix="public-limit", public=True)
    # 给第 11 个模型生成分享链接（公开模型也可凭链接领取）
    link_response = client.post(
        f"/api/models/{models[10]['id']}/share-link", headers=author_headers
    )
    assert link_response.status_code == 201, link_response.text
    share_token = link_response.json()["share_url"].rsplit("/claim/", 1)[1]

    # 公开市场自助领取：前 10 个成功，第 11 个被上限拒绝
    for index in range(10):
        claimed = client.post(
            f"/api/market/models/{models[index]['id']}/claim", headers=player_headers
        )
        assert claimed.status_code == 200, (index, claimed.text)
        assert claimed.json()["already_authorized"] is False
    assert _active_count(app, PLAYER1_UUID) == 10

    market_rejected = client.post(
        f"/api/market/models/{models[10]['id']}/claim", headers=player_headers
    )
    assert market_rejected.status_code == 409, market_rejected.text
    assert market_rejected.json()["detail"] == {
        "code": "authorization_limit_reached",
        "message": LIMIT_MESSAGE.format(limit=10),
    }
    assert _active_count(app, PLAYER1_UUID) == 10

    # 分享链接领取同样计入并按 UUID 上限拒绝；失败时不增加 claim_count、不发送成功通知
    share_rejected = client.post(f"/api/claim/{share_token}", headers=player_headers)
    assert share_rejected.status_code == 409, share_rejected.text
    assert share_rejected.json()["detail"] == {
        "code": "authorization_limit_reached",
        "message": LIMIT_MESSAGE.format(limit=10),
    }
    link_after_reject = client.get(
        f"/api/models/{models[10]['id']}/share-link", headers=author_headers
    )
    assert link_after_reject.json()["claim_count"] == 0
    with app.state.session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(Authorization)
            .where(Authorization.model_id == models[10]["id"], Authorization.player_uuid == PLAYER1_UUID)
        ) == 0

    # 同一模型重复领取（已有效授权）在满额时仍幂等成功，不增加计数
    repeat = client.post(
        f"/api/market/models/{models[0]['id']}/claim", headers=player_headers
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["already_authorized"] is True
    assert _active_count(app, PLAYER1_UUID) == 10

    # 管理员修改上限立即生效：0 = 不限制，当前第 11 个模型可以领取
    unlimited = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"max_authorizations_per_player": 0},
    )
    assert unlimited.status_code == 200, unlimited.text
    assert unlimited.json()["max_authorizations_per_player"] == 0
    assert client.get("/api/admin/settings", headers=admin_headers).json()[
        "max_authorizations_per_player"
    ] == 0
    now_claimed = client.post(
        f"/api/market/models/{models[10]['id']}/claim", headers=player_headers
    )
    assert now_claimed.status_code == 200, now_claimed.text
    assert _active_count(app, PLAYER1_UUID) == 11

    # 调低上限到 5：已有 11 个超限历史授权不被自动删除，新增仍被拒绝
    lowered = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"max_authorizations_per_player": 5},
    )
    assert lowered.status_code == 200, lowered.text
    assert lowered.json()["max_authorizations_per_player"] == 5
    assert _active_count(app, PLAYER1_UUID) == 11
    over_limit = client.post(
        f"/api/market/models/{models[11]['id']}/claim", headers=player_headers
    )
    assert over_limit.status_code == 409, over_limit.text
    assert over_limit.json()["detail"]["code"] == "authorization_limit_reached"
    assert over_limit.json()["detail"]["message"] == LIMIT_MESSAGE.format(limit=5)
    assert _active_count(app, PLAYER1_UUID) == 11

    # 调高上限后即可继续新增
    raised = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"max_authorizations_per_player": 12},
    )
    assert raised.status_code == 200
    allowed_again = client.post(
        f"/api/market/models/{models[11]['id']}/claim", headers=player_headers
    )
    assert allowed_again.status_code == 200, allowed_again.text
    assert _active_count(app, PLAYER1_UUID) == 12

    # 负数被拒绝（422），原设置保持不变
    negative = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"max_authorizations_per_player": -1},
    )
    assert negative.status_code == 422
    assert client.get("/api/admin/settings", headers=admin_headers).json()[
        "max_authorizations_per_player"
    ] == 12


def test_historical_over_limit_authorizations_are_not_auto_revoked(app, client, add_user):
    add_user("history_limit_author", role="author")
    add_user("history_limit_admin", role="admin")
    author_token = login_token(client, "history_limit_author")
    admin_token = login_token(client, "history_limit_admin")
    author_headers = bearer(author_token)
    admin_headers = bearer(admin_token)

    models = _add_models(client, author_token, 13, prefix="history-limit")
    # 绕过 API 直接构造历史超限数据：12 条 active 授权（默认上限 10）
    with app.state.session_factory() as db:
        now = utcnow()
        for index in range(12):
            db.add(
                Authorization(
                    model_id=models[index]["id"],
                    player_uuid=GHOST_UUID,
                    source="manual_uuid",
                    status="active",
                    created_at=now,
                )
            )
        db.commit()
    assert _active_count(app, GHOST_UUID) == 12

    rejected = client.post(
        f"/api/models/{models[12]['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["detail"] == {
        "code": "authorization_limit_reached",
        "message": MANUAL_LIMIT_MESSAGE.format(limit=10),
    }
    # 历史超限授权保持 active，不被自动撤销 / 删除
    assert _active_count(app, GHOST_UUID) == 12
    with app.state.session_factory() as db:
        rows = db.scalars(select(Authorization).where(Authorization.player_uuid == GHOST_UUID)).all()
        assert len(rows) == 12 and all(row.status == "active" for row in rows)

    # 管理员调高上限后可以新增；管理员取消授权不受上限限制
    raised = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"max_authorizations_per_player": 20},
    )
    assert raised.status_code == 200
    allowed = client.post(
        f"/api/models/{models[12]['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": GHOST_UUID},
    )
    assert allowed.status_code == 201, allowed.text
    assert _active_count(app, GHOST_UUID) == 13
    admin_revoke = client.request(
        "DELETE",
        f"/api/admin/authorizations/{allowed.json()['id']}?mode=immediate",
        headers=admin_headers,
        json=confirmation(),
    )
    assert admin_revoke.status_code == 204, admin_revoke.text
    assert _active_count(app, GHOST_UUID) == 12


def test_concurrent_manual_grants_do_not_exceed_limit(app, client, add_user):
    add_user("concurrent_limit_author", role="author")
    add_user("concurrent_limit_admin", role="admin")
    author_token = login_token(client, "concurrent_limit_author")
    admin_token = login_token(client, "concurrent_limit_admin")
    author_headers = bearer(author_token)
    admin_headers = bearer(admin_token)
    models = _add_models(client, author_token, 2, prefix="concurrent-limit")
    saved = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"max_authorizations_per_player": 1},
    )
    assert saved.status_code == 200, saved.text

    def grant(model_id: int) -> int:
        with TestClient(app) as worker:
            response = worker.post(
                f"/api/models/{model_id}/authorizations",
                headers=author_headers,
                json={"minecraft_uuid": GHOST_UUID},
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(grant, [models[0]["id"], models[1]["id"]]))
    assert statuses == [201, 409], statuses
    assert _active_count(app, GHOST_UUID) == 1


def test_authorization_limit_frontend_contract(client):
    js = client.get("/admin/app.js").text
    assert "max_authorizations_per_player" in js
    assert "setting-max-authorizations" in js
    assert "每玩家最大有效授权数" in js and "0 表示不限制" in js
    # 手动授权 / 公开领取 / 分享领取均显式识别上限错误并展示后端明确文案
    assert js.count('detail.code === "authorization_limit_reached"') >= 3
    assert 'showFormError($("grant-error"), detail && detail.code === "authorization_limit_reached"' in js
    assert 'renderClaimError(\n          detail.message || "已达到最大有效授权数，请先取消部分模型授权后再领取"' in js
    assert "请先取消部分模型授权后再领取；已拥有的授权不受影响。" in js
