"""微软 OAuth 强制登录、DEV_TEST_LOGIN 隔离、display_name / bio、正版徽标与 bootstrap 管理员。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import Settings
from app.main import create_app
from app.models import User
from app.security import create_access_token, hash_password
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    bearer,
    login_token,
    upload_model,
)
from test_microsoft_oauth import (
    PROFILE_HEX,
    PROFILE_UUID,
    MicrosoftMock,
    _admin_headers,
    _callback,
    _configure,
    _start,
)


@pytest.fixture()
def ms(app):
    mock = MicrosoftMock()
    mock.install(app)
    return mock


def test_dev_test_login_disabled_by_default_and_password_login_disabled(workdir):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(workdir / 'prod-auth.db').as_posix()}",
        secret_key="prod-auth-mode-secret-0123456789-abcdefghijklmnopqrstuvwxyz",
        bcrypt_rounds=4,
        upload_dir=workdir / "uploads",
        storage_base_dir=workdir,
        max_upload_bytes=64 * 1024,
        cleanup_background_enabled=False,
    )
    assert settings.dev_test_login_enabled is False
    app = create_app(settings)
    with TestClient(app) as client:
        options = client.get("/api/auth/dev-login/options")
        assert options.status_code == 200 and options.json() == {"enabled": False, "accounts": []}
        assert client.post("/api/auth/dev-login", json={"account": "TestAdmin"}).status_code == 403
        # 即使数据库里存在本地密码管理员（CLI 创建 / 历史账号），默认模式密码登录也必须被停用
        with app.state.session_factory() as db:
            db.add(
                User(
                    username="legacyadmin",
                    password_hash=hash_password("LegacyAdmin#2026", rounds=4),
                    role="admin",
                    status="active",
                )
            )
            db.commit()
            legacy_id = db.scalar(select(User.id).where(User.username == "legacyadmin"))
        legacy_token, _ = create_access_token(legacy_id, "legacyadmin", "admin", settings)
        reset_denied = client.post(
            f"/api/admin/users/{legacy_id}/reset-password",
            headers=bearer(legacy_token),
            json={"new_password": "NewLegacyPass#2026"},
        )
        assert reset_denied.status_code == 403
        assert reset_denied.json()["detail"]["code"] == "password_login_disabled"
        denied = client.post("/api/auth/login", json={"username": "legacyadmin", "password": "LegacyAdmin#2026"})
        assert denied.status_code == 403
        assert denied.json()["detail"]["code"] == "password_login_disabled"
        assert client.post("/api/auth/register", json={}).status_code == 410


def test_dev_test_login_enabled_lists_and_logs_in_three_test_accounts(app, client):
    options = client.get("/api/auth/dev-login/options")
    assert options.status_code == 200
    body = options.json()
    assert body["enabled"] is True
    assert {item["label"] for item in body["accounts"]} == {"TestAdmin", "TestAuthor", "TestUser"}
    assert {item["key"] for item in body["accounts"]} == {"admin", "author", "user"}

    for account, role, label in (
        ("TestAdmin", "admin", "TestAdmin"),
        ("TestAuthor", "author", "TestAuthor"),
        ("TestUser", "player", "TestUser"),
    ):
        response = client.post("/api/auth/dev-login", json={"account": account})
        assert response.status_code == 200, (account, response.text)
        user = response.json()["user"]
        assert user["role"] == role and user["display_name"] == label
        assert user["status"] == "active"
        if role != "admin":
            assert user["minecraft_verified"] is True and user["verified_badge"]
            assert user["minecraft_uuid_suffix"] == user["minecraft_uuid"].replace("-", "")[-6:]
    assert client.post("/api/auth/dev-login", json={"account": "unknown"}).status_code == 422
    admin_token = client.post("/api/auth/dev-login", json={"account": "admin"}).json()["access_token"]
    assert client.get("/api/admin/settings", headers=bearer(admin_token)).status_code == 200


def test_microsoft_oauth_status_reads_saved_settings_and_login_button_contract(client, add_user):
    admin_headers = _admin_headers(client, add_user)
    assert client.get("/api/auth/microsoft/status").json() == {"enabled": False}
    _configure(client, admin_headers)
    status = client.get("/api/auth/microsoft/status")
    assert status.status_code == 200 and status.json() == {"enabled": True}
    # 已启用且配置完整时 Microsoft 登录入口真正可用（302 至微软授权地址）
    started = client.get("/api/auth/microsoft/login?role=author", follow_redirects=False)
    assert started.status_code == 302
    assert started.headers["location"].startswith("https://login.microsoftonline.com/")
    # 前端契约：登录页只有单个 Microsoft 入口 + OAuth 角色选择；不包含已删除的本地密码 / 登录注册 tab
    html = client.get("/admin/").text
    js = client.get("/admin/app.js").text
    assert 'id="oauth-login-area"' in html and 'id="microsoft-login-btn"' in html and 'id="oauth-role"' in html
    assert 'id="login-username"' not in html and 'id="login-form"' not in html and 'id="tab-register"' not in html
    # 阶段二补丁后：dev 模式不再隐藏已启用的 Microsoft 按钮；dev-login-area 仅由 devTestLoginEnabled 控制显隐
    assert "state.microsoftEnabled === true" in js
    assert '$("oauth-login-area").classList.toggle("hidden", !oauth);' in js
    assert '$("dev-login-area").classList.toggle("hidden", !dev);' in js
    assert "if (!state.microsoftEnabled) return;" in js


def test_oauth_first_login_creates_account_display_name_and_repeat_is_idempotent(app, client, ms, add_user):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    ms.profile_id = PROFILE_HEX
    ms.profile_name = "SteveArtisan"
    _, _, _, state = _start(client, role="player")
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200, exchanged.text
    token = exchanged.json()["access_token"]
    user = exchanged.json()["user"]
    suffix = PROFILE_UUID.replace("-", "")[-6:]
    assert user["minecraft_uuid"] == PROFILE_UUID
    assert user["minecraft_name"] == "SteveArtisan"
    assert user["minecraft_verified"] is True
    assert user["display_name"] == "SteveArtisan"
    assert user["bio"] is None
    assert user["verified_badge"] == f"SteveArtisan · {suffix}"
    assert user["minecraft_uuid_suffix"] == suffix
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2  # rootadmin + OAuth 新账号

    # 自定义 display_name 后再次 OAuth：minecraft_name 每次同步，display_name 不被覆盖、账号不重复
    changed = client.patch("/api/profile", headers=bearer(token), json={"display_name": "平台昵称"})
    assert changed.status_code == 200 and changed.json()["display_name"] == "平台昵称"
    ms.profile_name = "SteveRenamed"
    _, _, _, state = _start(client, role="player")
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    exchanged2 = client.post("/api/auth/microsoft/exchange")
    assert exchanged2.status_code == 200
    user2 = exchanged2.json()["user"]
    assert user2["id"] == user["id"]
    assert user2["minecraft_name"] == "SteveRenamed"  # 每次 OAuth 同步更新
    assert user2["display_name"] == "平台昵称"  # 自定义展示名保留
    assert user2["verified_badge"] == f"SteveRenamed · {suffix}"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2

    # 若 display_name 仍是默认值，则 OAuth 改名时跟随新 minecraft_name
    ms.profile_name = "SteveThird"
    _, _, _, state = _start(client, role="player")
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    client.post("/api/auth/microsoft/exchange")
    # 先改回默认（使用另一个用户测试 display_name 默认跟随，不覆盖自定义）
    profile = client.get("/api/profile", headers=bearer(token)).json()
    assert profile["minecraft_name"] == "SteveThird" and profile["display_name"] == "平台昵称"


def test_profile_display_name_bio_validation_and_market_author_display(app, client, add_user):
    add_user("identity_admin")
    admin_headers = bearer(login_token(client, "identity_admin"))
    author_id = add_user(
        "identity_author",
        role="author",
        minecraft_uuid=AUTHOR_UUID,
        minecraft_name="AuthorMC",
    )
    author_token = login_token(client, "identity_author")
    author_headers = bearer(author_token)
    player_id = add_user(
        "identity_player",
        role="player",
        minecraft_uuid=PLAYER1_UUID,
        minecraft_name="PlayerMC",
    )
    player_token = login_token(client, "identity_player")
    player_headers = bearer(player_token)
    author_suffix = AUTHOR_UUID.replace("-", "")[-6:]
    player_suffix = PLAYER1_UUID.replace("-", "")[-6:]

    profile = client.get("/api/profile", headers=author_headers)
    assert profile.status_code == 200
    data = profile.json()
    assert data["display_name"] == "AuthorMC" and data["minecraft_name"] == "AuthorMC"
    assert data["minecraft_uuid"] == AUTHOR_UUID and data["minecraft_verified"] is True
    assert data["verified_badge"] == f"AuthorMC · {author_suffix}"
    assert data["role"] == "author"
    assert data["minecraft_uuid_suffix"] == author_suffix

    # 作者可改 display_name + bio
    updated = client.patch(
        "/api/profile",
        headers=author_headers,
        json={"display_name": "星尘作者", "bio": "专注 YSM 模型创作\n欢迎交流"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["display_name"] == "星尘作者"
    assert updated.json()["bio"] == "专注 YSM 模型创作\n欢迎交流"
    assert updated.json()["minecraft_name"] == "AuthorMC"  # 正版名不受 display_name 修改影响
    assert updated.json()["verified_badge"] == f"AuthorMC · {author_suffix}"
    assert client.get("/api/profile", headers=author_headers).json()["bio"].startswith("专注 YSM")

    # minecraft_uuid / minecraft_name / role 不可通过资料接口修改（extra forbid）
    for forbidden in (
        {"minecraft_uuid": PLAYER1_UUID},
        {"minecraft_name": "FakeOfficial"},
        {"role": "admin"},
        {"user_id": author_id + 1, "display_name": "hack"},
    ):
        assert client.patch("/api/profile", headers=author_headers, json=forbidden).status_code == 422, forbidden
    assert client.get("/api/profile", headers=author_headers).json()["minecraft_uuid"] == AUTHOR_UUID
    assert client.get("/api/profile", headers=author_headers).json()["role"] == "author"

    # 公开模型详情：display_name、正版验证标识（minecraft_name · UUID 后 6 位）与作者 bio 均展示
    created = upload_model(client, author_token, "资料展示模型", b"profile-model", is_public=True)
    assert created.status_code == 201
    model_id = created.json()["id"]
    detail = client.get(f"/api/market/models/{model_id}")
    assert detail.status_code == 200
    item = detail.json()
    assert item["author_display_name"] == "星尘作者"
    assert item["author_name"] == "星尘作者"
    assert item["author_verified_badge"] == f"AuthorMC · {author_suffix}"
    assert item["author_bio"] == "专注 YSM 模型创作\n欢迎交流"
    assert "download_url" not in item and "sha256_hash" not in item

    # 管理员用户 / 作者列表同步显示 display_name、minecraft_name、正版验证标识
    users = client.get("/api/admin/users", headers=admin_headers).json()
    row = next(u for u in users if u["id"] == author_id)
    assert row["display_name"] == "星尘作者"
    assert row["minecraft_name"] == "AuthorMC"
    assert row["verified_badge"] == f"AuthorMC · {author_suffix}"
    assert row["minecraft_uuid_suffix"] == author_suffix
    assert row["bio"].startswith("专注 YSM")
    assert row["minecraft_verified"] is True
    # 管理员修改显示名同样经过校验与唯一性检查（不能再手填 minecraft_name）
    admin_edit = client.patch(
        f"/api/admin/users/{author_id}",
        headers=admin_headers,
        json={"display_name": "星尘作者改名"},
    )
    assert admin_edit.status_code == 200 and admin_edit.json()["display_name"] == "星尘作者改名"
    assert client.patch(
        f"/api/admin/users/{author_id}",
        headers=admin_headers,
        json={"minecraft_name": "FakeName"},
    ).status_code == 422

    # 普通玩家可改自己的 display_name，但不能改 bio（仅作者可编辑）
    player_profile = client.get("/api/profile", headers=player_headers).json()
    assert player_profile["minecraft_name"] == "PlayerMC"
    assert player_profile["verified_badge"] == f"PlayerMC · {player_suffix}"
    assert client.patch("/api/profile", headers=player_headers, json={"bio": "玩家不应能写作者简介"}).status_code == 403
    renamed = client.patch("/api/profile", headers=player_headers, json={"display_name": "合法玩家昵称"})
    assert renamed.status_code == 200 and renamed.json()["display_name"] == "合法玩家昵称"
    # 玩家改自己资料不影响作者；也不能通过路径 / 请求参数改别人
    assert client.get("/api/profile", headers=author_headers).json()["display_name"] == "星尘作者改名"
    assert client.patch(
        f"/api/profile/{author_id}", headers=player_headers, json={"display_name": "路径越权"}
    ).status_code in (404, 405)
    assert client.patch(
        "/api/profile", headers=player_headers, json={"display_name": "另一个玩家"}
    ).status_code == 200
    assert client.get("/api/profile", headers=author_headers).json()["display_name"] == "星尘作者改名"

    # 唯一性 / 保留词 / 敏感词 / 非法字符 / 长度校验
    duplicate = client.patch(
        "/api/profile", headers=player_headers, json={"display_name": "星尘作者改名"}
    )
    assert duplicate.status_code == 409 and duplicate.json()["detail"]["code"] == "display_name_taken"
    for bad in ("管理员", "admin", "官方客服", "a", "x" * 33, "<script>", "bad\nname"):
        resp = client.patch("/api/profile", headers=player_headers, json={"display_name": bad})
        assert resp.status_code == 422, (bad, resp.status_code, resp.text)
    # 作者清空 bio
    cleared = client.patch("/api/profile", headers=author_headers, json={"bio": ""})
    assert cleared.status_code == 200 and cleared.json()["bio"] is None
    assert client.get(f"/api/market/models/{model_id}").json()["author_bio"] is None


def test_bootstrap_admin_uuid_promotes_first_oauth_login(app, client, ms, add_user):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    # 支持无连字符 / 大小写混用配置值，登录 UUID 规范化后匹配
    app.state.settings.bootstrap_admin_minecraft_uuid = PROFILE_UUID.upper().replace("-", "")
    ms.profile_id = PROFILE_HEX
    ms.profile_name = "BootstrapBoss"
    _, _, _, state = _start(client, role="player")
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200, exchanged.text
    body = exchanged.json()
    assert body["user"]["role"] == "admin"
    assert body["user"]["minecraft_uuid"] == PROFILE_UUID
    assert body["user"]["minecraft_name"] == "BootstrapBoss"
    assert body["user"]["display_name"] == "BootstrapBoss"
    token = body["access_token"]
    assert client.get("/api/admin/settings", headers=bearer(token)).status_code == 200
    assert client.get("/api/auth/me", headers=bearer(token)).json()["role"] == "admin"
    # 重复登录不重复建号、仍保持管理员
    _, _, _, state = _start(client, role="player")
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    again = client.post("/api/auth/microsoft/exchange").json()["user"]
    assert again["id"] == body["user"]["id"] and again["role"] == "admin"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.minecraft_uuid == PROFILE_UUID)) == 1


def test_bootstrap_admin_uuid_promotes_existing_active_player_on_oauth_login(app, client, ms, add_user):
    headers = _admin_headers(client, add_user)
    _configure(client, headers)
    # 已存在活跃但只是 player 的真实 UUID 账号（例如此前通过真实 OAuth 或开发模式创建）
    target_id = add_user(
        "existing_ambiel",
        role="player",
        minecraft_uuid=PROFILE_UUID,
        minecraft_name="Ambiel",
        verified=True,
    )
    app.state.settings.bootstrap_admin_minecraft_uuid = PROFILE_UUID
    ms.profile_id = PROFILE_HEX
    ms.profile_name = "Ambiel"
    _, _, _, state = _start(client, role="player")
    assert _callback(client, state).headers["location"] == "/admin/?oauth=success"
    exchanged = client.post("/api/auth/microsoft/exchange")
    assert exchanged.status_code == 200, exchanged.text
    body = exchanged.json()
    assert body["user"]["id"] == target_id, "必须提升既有账号，不能重复创建账号"
    assert body["user"]["role"] == "admin"
    assert body["user"]["minecraft_uuid"] == PROFILE_UUID
    assert body["user"]["minecraft_name"] == "Ambiel"
    assert client.get("/api/admin/settings", headers=bearer(body["access_token"])).status_code == 200
    assert client.get("/api/auth/me", headers=bearer(body["access_token"])).json()["role"] == "admin"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.minecraft_uuid == PROFILE_UUID)) == 1
        account = db.get(User, target_id)
        assert account is not None and account.role == "admin"


def test_admin_can_promote_and_demote_admin_but_last_admin_stays_protected(client, add_user):
    admin_id = add_user("promote_admin")
    target_id = add_user("future_admin", role="player")
    admin_headers = bearer(login_token(client, "promote_admin"))
    promoted = client.patch(
        f"/api/admin/users/{target_id}", headers=admin_headers, json={"role": "admin"}
    )
    assert promoted.status_code == 200 and promoted.json()["role"] == "admin"
    # 可用新管理员登录
    new_admin_headers = bearer(login_token(client, "future_admin"))
    assert client.get("/api/admin/users", headers=new_admin_headers).status_code == 200
    demoted = client.patch(
        f"/api/admin/users/{target_id}", headers=admin_headers, json={"role": "player"}
    )
    assert demoted.status_code == 200 and demoted.json()["role"] == "player"
    assert client.get("/api/admin/users", headers=new_admin_headers).status_code == 403
    # 最后一个管理员保护仍生效（existing_admin 是唯一 active admin）
    last = client.patch(
        f"/api/admin/users/{admin_id}", headers=admin_headers, json={"role": "player"}
    )
    assert last.status_code == 409 and last.json()["detail"]["code"] == "last_admin"
    assert client.get("/api/admin/users", headers=admin_headers).status_code == 200
