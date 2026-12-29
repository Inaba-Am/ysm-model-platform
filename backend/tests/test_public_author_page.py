"""公开作者资料页 / 作者名链接数据契约：只暴露公开模型与正版标识，不泄露敏感字段。"""

from __future__ import annotations

from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    PLAYER3_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
)


def _author(client, add_user, username: str, mc_uuid: str | None, **kwargs):
    add_user(username, role="author", minecraft_uuid=mc_uuid, **kwargs)
    return bearer(login_token(client, username))


def test_public_author_profile_only_returns_public_models_and_safe_identity(client, add_user):
    author_id = add_user(
        "public_profile_author",
        role="author",
        minecraft_uuid=AUTHOR_UUID,
        minecraft_name="PublicAuthorMC",
    )
    author_headers = bearer(login_token(client, "public_profile_author"))
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    other_headers = _author(
        client, add_user, "public_profile_other", "33333333-3333-4333-8333-333333333333"
    )
    other_token = other_headers["Authorization"].split(" ", 1)[1]

    public1 = upload_model(client, author_token, "作者公开模型一", b"public-one", is_public=True).json()
    public2 = upload_model(client, author_token, "作者公开模型二", b"public-two", is_public=True).json()
    private = upload_model(client, author_token, "作者私有模型不可见", b"private-secret", is_public=False).json()
    other_public = upload_model(client, other_token, "其他作者公开模型", b"other-public", is_public=True).json()

    changed = client.patch(
        "/api/profile",
        headers=author_headers,
        json={"display_name": "公开作者昵称", "bio": "这是公开作者简介\n第二行"},
    )
    assert changed.status_code == 200
    response = client.get(f"/api/authors/{author_id}")
    assert response.status_code == 200, response.text
    data = response.json()
    suffix = AUTHOR_UUID.replace("-", "")[-6:]
    assert data["id"] == author_id
    assert data["display_name"] == "公开作者昵称"
    assert data["minecraft_name"] == "PublicAuthorMC"
    assert data["verified_badge"] == f"PublicAuthorMC · {suffix}"
    assert data["minecraft_verified"] is True
    assert data["bio"] == "这是公开作者简介\n第二行"
    assert {m["id"] for m in data["models"]} == {public1["id"], public2["id"]}
    assert private["id"] not in {m["id"] for m in data["models"]}
    assert other_public["id"] not in {m["id"] for m in data["models"]}
    assert all(m["is_public"] is True for m in data["models"])
    assert all(m["author_id"] == author_id for m in data["models"])
    # 公开响应不包含完整 UUID、登录名、密码 / 哈希、下载地址、私有模型信息
    text = response.text
    for sensitive in (
        AUTHOR_UUID,
        "minecraft_uuid",
        "username",
        "password",
        "email",
        "download_url",
        "local_path",
        "authorizations",
        "user_id",
        "作者私有模型不可见",
        "其他作者公开模型",
        "public_profile_author",
    ):
        assert sensitive not in text, sensitive
    assert "sha256_hash" not in text

    # 作者修改 display_name / bio 后，作者资料页与公开市场 / 模型作者信息同步
    changed2 = client.patch(
        "/api/profile",
        headers=author_headers,
        json={"display_name": "公开作者新昵称", "bio": ""},
    )
    assert changed2.status_code == 200 and changed2.json()["bio"] is None
    fresh = client.get(f"/api/authors/{author_id}").json()
    assert fresh["display_name"] == "公开作者新昵称" and fresh["bio"] is None
    detail = client.get(f"/api/market/models/{public1['id']}").json()
    assert detail["author_id"] == author_id
    assert detail["author_display_name"] == "公开作者新昵称"
    assert detail["author_verified_badge"] == f"PublicAuthorMC · {suffix}"
    assert detail["author_bio"] is None
    market = client.get("/api/market/models", params={"q": "公开作者新昵称"}).json()
    assert any(item["id"] == public1["id"] for item in market["items"])
    mine_models = client.get("/api/models", headers=author_headers).json()
    managed = next(m for m in mine_models if m["id"] == public1["id"])
    assert managed["author_id"] == author_id and managed["author_name"] == "公开作者新昵称"
    assert managed["author_verified_badge"] == f"PublicAuthorMC · {suffix}"

    # 作者页静态 SPA 路由可用，且未知作者 404
    page = client.get(f"/authors/{author_id}")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert 'id="public-screen"' in page.text and 'id="public-view-root"' in page.text
    assert client.get("/api/authors/999999").status_code == 404


def test_public_author_profile_empty_state_disabled_deleted_and_non_author_handling(client, add_user):
    # 活跃作者但没有公开模型：200 + 空列表
    author_id = add_user(
        "public_empty_author", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="EmptyAuthorMC"
    )
    token = login_token(client, "public_empty_author")
    upload_model(client, token, "只有私有模型", b"only-private", is_public=False)
    empty = client.get(f"/api/authors/{author_id}")
    assert empty.status_code == 200 and empty.json()["models"] == []

    disabled_id = add_user(
        "public_disabled_author",
        role="author",
        status="disabled",
        minecraft_uuid="55555555-5555-4555-8555-555555555555",
        minecraft_name="DisabledAuthor",
    )
    pending_id = add_user("public_pending_author", role="author", status="pending")
    player_id = add_user("public_plain_player", role="player", minecraft_uuid=PLAYER1_UUID)
    for blocked_id in (disabled_id, pending_id, player_id):
        response = client.get(f"/api/authors/{blocked_id}")
        assert response.status_code == 404
        assert "DisabledAuthor" not in response.text and "public_pending_author" not in response.text

    # 软删除作者：先删除（无模型，满足 author_has_models 守卫），公开接口不再展示
    deleted_id = add_user(
        "public_deleted_author", role="author", minecraft_uuid=None, minecraft_name="DeletedAuthor"
    )
    add_user("public_author_admin")
    admin_headers = bearer(login_token(client, "public_author_admin"))
    deleted = client.request(
        "DELETE",
        f"/api/admin/users/{deleted_id}",
        headers=admin_headers,
        json=confirmation("public_deleted_author"),
    )
    assert deleted.status_code == 204
    gone = client.get(f"/api/authors/{deleted_id}")
    assert gone.status_code == 404 and "DeletedAuthor" not in gone.text


def test_mine_cards_has_author_link_fields_while_legacy_mine_contract_is_unchanged(client, add_user):
    author_id = add_user(
        "mine_card_author",
        role="author",
        minecraft_uuid=AUTHOR_UUID,
        minecraft_name="MineCardAuthorMC",
    )
    author_headers = bearer(login_token(client, "mine_card_author"))
    token = author_headers["Authorization"].split(" ", 1)[1]
    client.patch("/api/profile", headers=author_headers, json={"display_name": "授权卡片作者"})
    public = upload_model(client, token, "我的授权卡片模型", b"mine-card", is_public=True).json()
    add_user("mine_card_player", role="player", minecraft_uuid=PLAYER2_UUID)
    player_headers = bearer(login_token(client, "mine_card_player"))
    claimed = client.post(f"/api/market/models/{public['id']}/claim", headers=player_headers)
    assert claimed.status_code == 200

    old = client.get("/api/models/mine", headers=player_headers)
    assert old.status_code == 200
    expected_old = {"id", "name", "source_type", "download_url", "sha256_hash", "file_size"}
    assert set(old.json()[0].keys()) == expected_old
    cards = client.get("/api/models/mine/cards", headers=player_headers)
    assert cards.status_code == 200
    card = cards.json()[0]
    assert set(card.keys()) == expected_old | {"author_id", "author_display_name", "author_verified_badge"}
    assert card["author_id"] == author_id and card["author_display_name"] == "授权卡片作者"
    assert card["author_verified_badge"] == f"MineCardAuthorMC · {AUTHOR_UUID.replace('-', '')[-6:]}"
    assert client.get("/api/models/mine/cards").status_code == 401

    # 未授权玩家不返回该作者模型
    add_user("mine_card_unverified", role="player", minecraft_uuid=PLAYER3_UUID, verified=False)
    assert client.get("/api/models/mine/cards", headers=bearer(login_token(client, "mine_card_unverified"))).status_code == 403
