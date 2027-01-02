"""账号管理「我的授权」自服务查询 / 取消 + 公开市场默认每页 16 增量测试。"""

from __future__ import annotations

from sqlalchemy import select

from app.models import Authorization
from support import (
    GHOST_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
)


def test_my_authorizations_lists_only_own_active_sources_and_cancel_releases_slot(
    app, client, add_user
):
    add_user("myauth_author", role="author")
    add_user("myauth_admin", role="admin")
    add_user("myauth_player", role="player", minecraft_uuid=PLAYER1_UUID)
    add_user("myauth_other", role="player", minecraft_uuid=PLAYER2_UUID)
    author_token = login_token(client, "myauth_author")
    admin_token = login_token(client, "myauth_admin")
    player_token = login_token(client, "myauth_player")
    other_token = login_token(client, "myauth_other")
    author_headers = bearer(author_token)
    admin_headers = bearer(admin_token)
    player_headers = bearer(player_token)
    other_headers = bearer(other_token)

    # 公开市场 / 分享链接需要基础配置；分享链接用 PUBLIC_BASE_URL
    saved = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"public_base_url": "https://myauth.example.test"},
    )
    assert saved.status_code == 200, saved.text

    manual_model = upload_model(
        client, author_token, "手动授权模型", b"myauth-manual", is_public=True
    ).json()
    self_model = upload_model(
        client, author_token, "自助领取模型", b"myauth-self", is_public=True
    ).json()
    share_model = upload_model(
        client, author_token, "分享领取模型", b"myauth-share", is_public=False
    ).json()

    manual_grant = client.post(
        f"/api/models/{manual_model['id']}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    assert manual_grant.status_code == 201, manual_grant.text
    self_claim = client.post(
        f"/api/market/models/{self_model['id']}/claim", headers=player_headers
    )
    assert self_claim.status_code == 200, self_claim.text
    share_link = client.post(
        f"/api/models/{share_model['id']}/share-link", headers=author_headers
    )
    assert share_link.status_code == 201, share_link.text
    share_token = share_link.json()["share_url"].rsplit("/claim/", 1)[1]
    share_claim = client.post(f"/api/claim/{share_token}", headers=player_headers)
    assert share_claim.status_code == 200, share_claim.text

    listing = client.get("/api/auth/my-authorizations", headers=player_headers)
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["verified"] is True and body["active_count"] == 3 and body["limit"] == 10
    assert body["message"] is None
    items = {item["model_id"]: item for item in body["items"]}
    assert set(items) == {manual_model["id"], self_model["id"], share_model["id"]}
    assert items[manual_model["id"]]["source"] == "manual_uuid"
    assert items[self_model["id"]]["source"] == "self_claim"
    assert items[share_model["id"]]["source"] == "share_link"
    assert items[manual_model["id"]]["model_name"] == "手动授权模型"
    assert items[manual_model["id"]]["author_display_name"] == "myauth_author"
    assert items[manual_model["id"]]["is_public"] is True
    assert items[share_model["id"]]["is_public"] is False
    # 只返回脱敏字段：不含下载地址 / 路径 / SHA / 文件大小 / 其他用户 UUID
    expected_keys = {
        "model_id",
        "model_name",
        "author_display_name",
        "source",
        "created_at",
        "is_public",
        "model_status",
    }
    for item in body["items"]:
        assert set(item.keys()) == expected_keys
    assert "download_url" not in listing.text and "sha256" not in listing.text.lower()
    assert "local_path" not in listing.text and PLAYER2_UUID not in listing.text

    # 其他玩家不能查看 / 取消当前玩家的授权
    other_list = client.get("/api/auth/my-authorizations", headers=other_headers)
    assert other_list.status_code == 200 and other_list.json()["items"] == []
    assert other_list.json()["active_count"] == 0
    forbidden_cancel = client.delete(
        f"/api/auth/my-authorizations/{self_model['id']}", headers=other_headers
    )
    assert forbidden_cancel.status_code == 404
    assert forbidden_cancel.json()["detail"]["code"] == "my_authorization_not_found"

    # 取消自己的有效授权：立即 revoked、名额释放、列表移除
    cancelled = client.delete(
        f"/api/auth/my-authorizations/{manual_model['id']}", headers=player_headers
    )
    assert cancelled.status_code == 200, cancelled.text
    cancelled_body = cancelled.json()
    assert cancelled_body["cancelled"] is True and cancelled_body["already_cancelled"] is False
    assert cancelled_body["active_count"] == 2 and cancelled_body["limit"] == 10
    with app.state.session_factory() as db:
        row = db.scalar(
            select(Authorization).where(
                Authorization.model_id == manual_model["id"],
                Authorization.player_uuid == PLAYER1_UUID,
            )
        )
        assert row is not None and row.status == "revoked"
    after = client.get("/api/auth/my-authorizations", headers=player_headers).json()
    assert after["active_count"] == 2
    assert manual_model["id"] not in {item["model_id"] for item in after["items"]}

    # 重复取消同一模型：幂等返回，不报 500，不改变计数
    repeated = client.delete(
        f"/api/auth/my-authorizations/{manual_model['id']}", headers=player_headers
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["cancelled"] is False and repeated.json()["already_cancelled"] is True
    assert repeated.json()["active_count"] == 2

    # 取消后（名额未满）可重新领取公开模型
    reclaim = client.post(
        f"/api/market/models/{manual_model['id']}/claim", headers=player_headers
    )
    assert reclaim.status_code == 200, reclaim.text
    assert reclaim.json()["already_authorized"] is False
    relisted = client.get("/api/auth/my-authorizations", headers=player_headers).json()
    assert relisted["active_count"] == 3
    manual_after_reclaim = next(
        item for item in relisted["items"] if item["model_id"] == manual_model["id"]
    )
    assert manual_after_reclaim["source"] == "self_claim"

    # 管理员后台取消授权逻辑保持可用：管理员撤销分享授权后，玩家列表移除
    with app.state.session_factory() as db:
        share_auth = db.scalar(
            select(Authorization).where(
                Authorization.model_id == share_model["id"],
                Authorization.player_uuid == PLAYER1_UUID,
            )
        )
        assert share_auth is not None
        share_auth_id = share_auth.id
    admin_revoke = client.request(
        "DELETE",
        f"/api/admin/authorizations/{share_auth_id}?mode=immediate",
        headers=admin_headers,
        json=confirmation(),
    )
    assert admin_revoke.status_code == 204, admin_revoke.text
    final = client.get("/api/auth/my-authorizations", headers=player_headers).json()
    assert final["active_count"] == 2
    assert share_model["id"] not in {item["model_id"] for item in final["items"]}


def test_my_authorizations_unverified_and_limit_zero_display(client, add_user):
    add_user("myauth_unverified", role="player")
    add_user("myauth_limited_player", role="player", minecraft_uuid=GHOST_UUID)
    add_user("myauth_limit_admin", role="admin")
    unverified_token = login_token(client, "myauth_unverified")
    limited_token = login_token(client, "myauth_limited_player")
    admin_token = login_token(client, "myauth_limit_admin")

    unverified = client.get("/api/auth/my-authorizations", headers=bearer(unverified_token))
    assert unverified.status_code == 200, unverified.text
    body = unverified.json()
    assert body["verified"] is False and body["items"] == [] and body["active_count"] == 0
    assert "验证" in body["message"]
    assert client.delete(
        "/api/auth/my-authorizations/1", headers=bearer(unverified_token)
    ).status_code == 403
    assert client.get("/api/auth/my-authorizations").status_code == 401

    saved = client.put(
        "/api/admin/settings",
        headers=bearer(admin_token),
        json={"max_authorizations_per_player": 0},
    )
    assert saved.status_code == 200, saved.text
    unlimited = client.get("/api/auth/my-authorizations", headers=bearer(limited_token))
    assert unlimited.status_code == 200
    assert unlimited.json()["limit"] == 0 and unlimited.json()["items"] == []


def test_market_default_page_size_is_16_with_override_and_filters(client, add_user):
    add_user("page16_author", role="author")
    token = login_token(client, "page16_author")
    headers = bearer(token)
    for index in range(17):
        response = upload_model(
            client,
            token,
            f"page16-model-{index:02d}",
            f"page16-content-{index}".encode(),
            is_public=True,
        )
        assert response.status_code == 201, response.text

    default_page = client.get("/api/market/models")
    assert default_page.status_code == 200, default_page.text
    first = default_page.json()
    assert first["page_size"] == 16
    assert len(first["items"]) == 16
    assert first["total"] == 17 and first["pages"] == 2 and first["page"] == 1
    second = client.get("/api/market/models?page=2").json()
    assert len(second["items"]) == 1 and second["page_size"] == 16 and second["pages"] == 2
    assert {item["id"] for item in first["items"]} & {item["id"] for item in second["items"]} == set()

    override = client.get("/api/market/models?page_size=5")
    assert override.status_code == 200
    override_body = override.json()
    assert override_body["page_size"] == 5 and len(override_body["items"]) == 5
    assert override_body["total"] == 17 and override_body["pages"] == 4
    assert client.get("/api/market/models?page_size=51").status_code == 422

    filtered = client.get("/api/market/models", params={"q": "page16-model-1"})
    assert filtered.status_code == 200
    filtered_body = filtered.json()
    # 匹配 page16-model-10..16 共 7 个，仍在默认 page_size=16 内
    assert filtered_body["page_size"] == 16
    assert filtered_body["total"] == 7 and len(filtered_body["items"]) == 7 and filtered_body["pages"] == 1


def test_my_authorizations_and_page_size_frontend_contract(client):
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text
    for marker in (
        "my-authorizations-section",
        "myAuthorizationsSectionHtml",
        "myAuthorizationRowHtml",
        "cancel-my-authorization",
        "handleCancelMyAuthorization",
        '"/api/auth/my-authorizations"',
        "authorizationSourceLabel",
        "自助领取",
        "分享链接领取",
        "作者授权",
        "暂无有效授权",
        "已授权 ${count} / 不限制",
        "已授权 ${count} / 上限 ${limit}",
        "客户端下次同步会清理平台管理目录",
        "不会删除玩家自己放置的模型文件",
        'page_size: "16"',
    ):
        assert marker in js, marker
    assert ".my-authorizations-panel" in css and ".my-authorization-row" in css
    # 两处（账号管理 / 玩家中心我的授权）都提供取消按钮并共用同一 handler / DELETE 接口
    assert js.count('data-action="cancel-my-authorization"') >= 2
    assert "await api(`/api/auth/my-authorizations/${modelId}`, { method: \"DELETE\" })" in js
    # 强二次确认：统一 confirmDestructive，取消（!result）直接 return 不发请求
    start = js.index("async function handleCancelMyAuthorization(")
    end = js.index("\n  }\n", start)
    block = js[start:end]
    assert "await confirmDestructive({" in block
    assert "if (!result) return;" in block
    assert "释放一个名额" in block
    assert "不会删除玩家自己放置的模型文件" in block
