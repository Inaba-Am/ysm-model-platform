"""阶段一增量：公开市场列表/详情/搜索分页、自助领取、取消公开选择。"""

from __future__ import annotations

from sqlalchemy import func, select

from app.models import Authorization, Notification
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login_token,
    make_png,
    upload_model,
)


def _author(client, add_user):
    add_user(
        "author_star",
        role="author",
        minecraft_uuid=AUTHOR_UUID,
        minecraft_name="StarAuthor",
    )
    return bearer(login_token(client, "author_star"))


def test_public_market_list_detail_search_pagination_and_privacy(client, add_user):
    headers = _author(client, add_user)
    token = headers["Authorization"].split(" ", 1)[1]
    alpha = upload_model(
        client, token, "阿尔法 星穹", b"alpha", is_public=True, version="1.2.0", description="宇宙列车模型"
    ).json()
    beta = upload_model(client, token, "Beta 列车", b"beta", is_public=True, version="2.0", description="beta description").json()
    gamma = upload_model(client, token, "Gamma", b"gamma", is_public=True, version="未标注", description="").json()
    private = upload_model(client, token, "隐藏模型", b"secret", is_public=False, description="不公开").json()

    page1 = client.get("/api/market/models?page_size=2&page=1&sort=newest")
    assert page1.status_code == 200, page1.text
    data = page1.json()
    assert data["total"] == 3 and data["pages"] == 2 and data["page"] == 1 and data["page_size"] == 2
    assert len(data["items"]) == 2
    assert {item["id"] for item in data["items"]} <= {alpha["id"], beta["id"], gamma["id"]}
    assert private["id"] not in {item["id"] for item in data["items"]}
    first = data["items"][0]
    assert {
        "id",
        "name",
        "description",
        "version",
        "author_name",
        "cover_url",
        "file_size",
        "source_type",
        "is_public",
        "created_at",
        "updated_at",
    } <= set(first.keys())
    # 公开市场列表 / 详情不暴露下载地址、本地存储路径、SHA-256、授权用户等敏感字段；
    # 外链 URL 与校验信息只在领取 / 有效授权后的 /api/models/mine 等授权接口中返回。
    sensitive = {"download_url", "local_path", "sha256_hash", "authorizations", "authorized_users", "user_id"}
    assert not (sensitive & set(first.keys()))
    assert first["author_name"] == "StarAuthor"
    assert first["cover_url"].endswith("/admin/cover-placeholder.svg")
    page2 = client.get("/api/market/models?page_size=2&page=2&sort=newest").json()
    assert len(page2["items"]) == 1
    all_ids = [i["id"] for i in data["items"]] + [i["id"] for i in page2["items"]]
    assert len(set(all_ids)) == 3

    # 搜索：名称 / 简介 / 版本 / 作者，大小写不敏感
    by_name = client.get("/api/market/models", params={"q": "星穹"}).json()
    assert by_name["total"] == 1 and by_name["items"][0]["id"] == alpha["id"]
    by_desc = client.get("/api/market/models", params={"q": "宇宙列车"}).json()
    assert by_desc["total"] == 1 and by_desc["items"][0]["id"] == alpha["id"]
    by_version = client.get("/api/market/models", params={"q": "1.2.0"}).json()
    assert by_version["total"] == 1 and by_version["items"][0]["id"] == alpha["id"]
    by_author = client.get("/api/market/models", params={"q": "starauthor"}).json()
    assert by_author["total"] == 3
    by_upper = client.get("/api/market/models", params={"q": "BETA"}).json()
    assert by_upper["total"] == 1 and by_upper["items"][0]["id"] == beta["id"]
    none = client.get("/api/market/models", params={"q": "不存在的关键词"}).json()
    assert none["total"] == 0 and none["items"] == [] and none["pages"] == 0
    # 搜索不泄露私有模型
    assert client.get("/api/market/models", params={"q": "隐藏"}).json()["total"] == 0

    detail = client.get(f"/api/market/models/{alpha['id']}")
    assert detail.status_code == 200 and detail.json()["description"] == "宇宙列车模型"
    assert detail.json()["version"] == "1.2.0" and detail.json()["author_name"] == "StarAuthor"
    assert client.get(f"/api/market/models/{private['id']}").status_code == 404
    assert client.get("/api/market/models/99999").status_code == 404


def test_public_claim_requires_verified_uuid_and_is_idempotent(app, client, add_user):
    author_headers = _author(client, add_user)
    public = upload_model(
        client, author_headers["Authorization"].split(" ", 1)[1], "公开可领", b"public-claim", is_public=True
    ).json()
    private = upload_model(
        client, author_headers["Authorization"].split(" ", 1)[1], "私有不可领", b"private-claim", is_public=False
    ).json()

    # 未通过 Microsoft 验证的历史 UUID 账号不能领取
    add_user("legacy_player", role="player", minecraft_uuid=PLAYER1_UUID, verified=False)
    legacy_token = login_token(client, "legacy_player")
    denied = client.post(f"/api/market/models/{public['id']}/claim", headers=bearer(legacy_token))
    assert denied.status_code == 403 and "验证" in denied.json()["detail"]

    # 未登录 401
    assert client.post(f"/api/market/models/{public['id']}/claim").status_code == 401

    add_user("verified_one", role="player", minecraft_uuid=PLAYER2_UUID)
    token = login_token(client, "verified_one")
    claimed = client.post(f"/api/market/models/{public['id']}/claim", headers=bearer(token))
    assert claimed.status_code == 200, claimed.text
    body = claimed.json()
    assert body["already_authorized"] is False
    auth = body["authorization"]
    assert auth["status"] == "active" and auth["player_uuid"] == PLAYER2_UUID and auth["user_id"] is not None
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(token)).json()] == [public["id"]]
    download = client.get(f"/api/models/{public['id']}/download", headers=bearer(token))
    assert download.status_code == 200

    again = client.post(f"/api/market/models/{public['id']}/claim", headers=bearer(token))
    assert again.status_code == 200 and again.json()["already_authorized"] is True
    assert again.json()["authorization"]["id"] == auth["id"]
    with app.state.session_factory() as db:
        count = db.scalar(
            select(func.count())
            .select_from(Authorization)
            .where(
                Authorization.model_id == public["id"],
                Authorization.player_uuid == PLAYER2_UUID,
            )
        )
        assert count == 1
        # 领取通知写入了站内通知
        notifications = db.scalars(select(Notification).where(Notification.type == "authorization_granted")).all()
        assert notifications and any(n.player_uuid == PLAYER2_UUID for n in notifications)
    # 私有模型不可通过市场领取，即使已知 id
    assert client.post(f"/api/market/models/{private['id']}/claim", headers=bearer(token)).status_code == 404
    assert client.post("/api/market/models/99999/claim", headers=bearer(token)).status_code == 404


def test_public_market_cover_urls_are_relative_and_public_cover_is_anonymous(client, add_user):
    headers = _author(client, add_user)
    author_jwt = headers["Authorization"].split(" ", 1)[1]
    public = upload_model(
        client, author_jwt, "公开封面测试", b"public-cover-market", is_public=True
    ).json()
    private = upload_model(
        client, author_jwt, "私有封面测试", b"private-cover-market", is_public=False
    ).json()
    png = make_png()

    # 无封面：列表与详情均返回同源相对占位图地址，匿名可访问占位 SVG
    listing = client.get("/api/market/models").json()
    card = next(item for item in listing["items"] if item["id"] == public["id"])
    detail = client.get(f"/api/market/models/{public['id']}").json()
    assert card["cover_url"] == "/admin/cover-placeholder.svg"
    assert detail["cover_url"] == "/admin/cover-placeholder.svg"
    placeholder = client.get(card["cover_url"])
    assert placeholder.status_code == 200 and placeholder.headers["content-type"].startswith("image/svg+xml")

    uploaded = client.post(
        f"/api/models/{public['id']}/cover",
        headers=bearer(author_jwt),
        files={"file": ("cover.png", png, "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    uploaded_body = uploaded.json()
    assert uploaded_body["cover_image_url"] == f"/api/models/{public['id']}/cover"
    assert "cover_image_url" in uploaded_body

    # 公开市场列表 / 详情封面字段与前端使用的 cover_url 一致，且为同源相对路径（不依赖 request.base_url 主机）
    listing = client.get("/api/market/models").json()
    card = next(item for item in listing["items"] if item["id"] == public["id"])
    detail = client.get(f"/api/market/models/{public['id']}").json()
    assert card["cover_url"] == f"/api/models/{public['id']}/cover"
    assert detail["cover_url"] == f"/api/models/{public['id']}/cover"
    assert card["cover_url"].startswith("/") and "://" not in card["cover_url"]
    assert "cover_image_path" not in card and "cover_image_path" not in detail

    # 未登录访客 / 普通玩家均可读取公开模型封面，不要求作者权限或登录 Bearer
    anon = client.get(card["cover_url"])
    assert anon.status_code == 200 and anon.content == png
    assert anon.headers["content-type"].startswith("image/png")
    fake_headers = {"Authorization": "Bearer not-a-valid-token"}
    assert client.get(card["cover_url"], headers=fake_headers).status_code == 200

    # 私有模型封面匿名不可读，也不出现在公开市场
    private_upload = client.post(
        f"/api/models/{private['id']}/cover",
        headers=bearer(author_jwt),
        files={"file": ("private.png", png, "image/png")},
    )
    assert private_upload.status_code == 200
    assert client.get(f"/api/models/{private['id']}/cover").status_code == 404
    assert all(item["id"] != private["id"] for item in client.get("/api/market/models").json()["items"])
    assert client.get(f"/api/market/models/{private['id']}").status_code == 404


def test_frontend_market_covers_use_shared_placeholder_fallback(client):
    js = client.get("/admin/app.js").text
    assert 'const COVER_PLACEHOLDER = "/admin/cover-placeholder.svg"' in js
    assert "function coverImageHtml(model, cls = \"cover-thumb\", options = {})" in js
    assert "function coverUrlFor(model)" in js
    assert 'data-cover-img' in js and "data-cover-fallback" in js
    assert 'matches("img[data-cover-img]")' in js
    assert 'target.src = fallback;' in js
    # 公开市场列表卡片 / 详情 / 公开作者资料页模型卡片 / 公开模型详情统一走共享 helper
    assert '${coverImageHtml(item, "market-cover")}' in js
    assert '${coverImageHtml(item, "market-detail-img")}' in js
    assert 'src="${esc(item.cover_url)}"' not in js
    # 后台模型管理卡片保留带 Bearer 的私有封面加载，同时使用同一占位/失败回退
    assert 'coverImageHtml(model, "model-cover", { auth: true })' in js
    assert 'img.src = COVER_PLACEHOLDER' in js


def test_unpublish_requires_keep_or_revoke_choice(app, client, add_user):
    author_headers = _author(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    add_user("player_one", role="player", minecraft_uuid=PLAYER1_UUID)
    player_token = login_token(client, "player_one")
    model = upload_model(client, author_token, "可下架模型", b"unpublish", is_public=True).json()
    claim = client.post(f"/api/market/models/{model['id']}/claim", headers=bearer(player_token))
    assert claim.status_code == 200

    # 不选择策略：422
    bad = client.patch(f"/api/models/{model['id']}", headers=author_headers, json={"is_public": False})
    assert bad.status_code == 422 and "保留" in bad.json()["detail"] and "撤销" in bad.json()["detail"]

    # 保留已有授权：市场隐藏，但已授权玩家仍可在 /mine 看到并下载
    keep = client.patch(
        f"/api/models/{model['id']}",
        headers=author_headers,
        json={"is_public": False, "unpublish_authorization_action": "keep"},
    )
    assert keep.status_code == 200 and keep.json()["is_public"] is False
    assert client.get(f"/api/market/models/{model['id']}").status_code == 404
    assert client.get("/api/market/models").json()["total"] == 0
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model["id"]]

    # 再次公开后取消公开并选择撤销已有授权（立即）
    assert client.patch(f"/api/models/{model['id']}", headers=author_headers, json={"is_public": True}).status_code == 200
    revoke = client.patch(
        f"/api/models/{model['id']}",
        headers=author_headers,
        json={
            "is_public": False,
            "unpublish_authorization_action": "revoke",
            "confirmation": confirmation(str(model["id"])),
        },
    )
    assert revoke.status_code == 200 and revoke.json()["is_public"] is False
    assert client.get("/api/models/mine", headers=bearer(player_token)).json() == []
    notifications = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "authorization_revoked" for n in notifications["items"])

    # 缓冲式撤销：已有授权在缓冲期内仍有效，模型立即从市场下架
    assert client.patch(f"/api/models/{model['id']}", headers=author_headers, json={"is_public": True}).status_code == 200
    reclaim = client.post(f"/api/market/models/{model['id']}/claim", headers=bearer(player_token))
    assert reclaim.status_code == 200  # 旧 revoked 行被复用
    buffered = client.patch(
        f"/api/models/{model['id']}",
        headers=author_headers,
        json={
            "is_public": False,
            "unpublish_authorization_action": "revoke",
            "unpublish_revoke_mode": "buffer",
            "confirmation": confirmation(str(model["id"])),
        },
    )
    assert buffered.status_code == 200
    assert client.get("/api/market/models").json()["total"] == 0
    assert [m["id"] for m in client.get("/api/models/mine", headers=bearer(player_token)).json()] == [model["id"]]
    notifications = client.get("/api/notifications", headers=bearer(player_token)).json()
    assert any(n["type"] == "authorization_revoke_scheduled" for n in notifications["items"])
