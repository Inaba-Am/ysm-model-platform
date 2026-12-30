"""收尾修改回归：账号硬删除、API Key 永久删除、管理员提升与关闭测试登录后的生产登录页。"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.cli import main as cli_main
from app.config import Settings
from app.database import build_engine, build_session_factory, init_database
from app.main import create_app
from app.models import (
    Authorization,
    ClientToken,
    Model,
    Notification,
    OAuthLoginCode,
    User,
    utcnow,
)
from app.security import create_access_token
from support import (
    AUTHOR_UUID,
    PASSWORD,
    PLAYER1_UUID,
    bearer,
    confirmation,
    login_token,
    upload_model,
)
from test_microsoft_oauth import _configure

TARGET_UUID = "eeeeeeee-1111-4111-8111-111111111111"


def _admin_headers(client, add_user, name: str = "hard_root") -> tuple[int, dict[str, str]]:
    admin_id = add_user(name, role="admin")
    return admin_id, bearer(login_token(client, name))


def _sim(client, uuid_value: str, name: str) -> dict:
    response = client.post(
        "/api/auth/dev-login/simulate-microsoft",
        json={"minecraft_uuid": uuid_value, "minecraft_name": name},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _seed_personal_data(app, target_id: int, target_uuid: str, keep_user_id: int) -> None:
    now = int(time.time())
    with app.state.session_factory() as db:
        target = db.get(User, target_id)
        assert target is not None
        db.add(
            Notification(
                user_id=target.id,
                player_uuid=target_uuid,
                type="hard_delete_test",
                title="账号个人通知",
                message="应随账号硬删除清理",
            )
        )
        db.add(
            Notification(
                user_id=None,
                player_uuid=target_uuid,
                type="hard_delete_uuid_notice",
                title="按 UUID 投递通知",
                message="同一 UUID 的相关通知也应清理",
            )
        )
        db.add(
            Notification(
                user_id=keep_user_id,
                player_uuid=None,
                type="keep_other_notice",
                title="其他账号通知",
                message="不应被硬删除影响",
            )
        )
        db.add(
            OAuthLoginCode(
                code_hash=f"hard-delete-code-{target_id}",
                user_id=target.id,
                expires_at=now + 300,
            )
        )
        db.commit()


def test_hard_delete_active_user_requires_admin_and_strong_confirmation_and_cleans_relations(
    app, client, add_user
):
    _admin_id, admin_headers = _admin_headers(client, add_user)
    other_id = add_user("other_player", role="player", minecraft_uuid=PLAYER1_UUID, minecraft_name="OtherPlayer")
    target_login = _sim(client, TARGET_UUID, "HardTarget")
    target_id = target_login["user"]["id"]
    target_username = target_login["user"]["username"]
    target_jwt = target_login["access_token"]
    assert target_username == "hardtarget"
    client_token_resp = client.post(
        "/api/auth/client-tokens", headers=bearer(target_jwt), json={"label": "hard-delete-token"}
    )
    assert client_token_resp.status_code == 201, client_token_resp.text
    client_token = client_token_resp.json()["token"]
    client_headers = {"Authorization": f"Bearer {client_token}", "X-Minecraft-UUID": TARGET_UUID}
    assert client.get("/api/auth/me", headers=bearer(target_jwt)).status_code == 200
    assert client.get("/api/client/me", headers=client_headers).status_code == 200

    model = upload_model(client, admin_headers["Authorization"].split(" ", 1)[1], "硬删除测试模型", b"hard-delete-model")
    assert model.status_code == 201, model.text
    model_id = model.json()["id"]
    grant = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=admin_headers,
        json={"minecraft_uuid": TARGET_UUID},
    )
    assert grant.status_code == 201, grant.text
    auth_id = grant.json()["id"]
    with app.state.session_factory() as db:
        auth = db.get(Authorization, auth_id)
        assert auth is not None
        auth.user_id = target_id  # 确保覆盖“已绑定账号的授权 user_id 置空”路径
        db.commit()
    _seed_personal_data(app, target_id, TARGET_UUID, other_id)

    permanent_url = f"/api/admin/users/{target_id}/permanent"
    # 非管理员即使带完整确认也拒绝
    denied = client.request(
        "DELETE",
        permanent_url,
        headers=bearer(target_jwt),
        json=confirmation(target_username),
    )
    assert denied.status_code == 403
    assert client.get("/api/auth/me", headers=bearer(target_jwt)).status_code == 200
    # 缺少确认 / 缺勾选 / 名称不匹配都拒绝
    missing = client.request("DELETE", permanent_url, headers=admin_headers)
    assert missing.status_code == 422 and missing.json()["detail"]["code"] == "confirmation_required"
    no_immediate = client.request(
        "DELETE",
        permanent_url,
        headers=admin_headers,
        json={"confirm": True, "confirm_text": target_username, "acknowledge_immediate": False},
    )
    assert no_immediate.status_code == 422 and no_immediate.json()["detail"]["code"] == "confirmation_immediate_required"
    wrong_name = client.request(
        "DELETE",
        permanent_url,
        headers=admin_headers,
        json={"confirm": True, "confirm_text": "wrong-name", "acknowledge_immediate": True},
    )
    assert wrong_name.status_code == 422 and wrong_name.json()["detail"]["code"] == "confirmation_text_mismatch"
    # 软删除仍可正常使用且不物理删除
    assert client.request(
        "DELETE", f"/api/admin/users/{target_id}", headers=admin_headers, json=confirmation(target_username)
    ).status_code == 204
    with app.state.session_factory() as db:
        assert db.get(User, target_id) is not None
    assert client.post(f"/api/admin/users/{target_id}/restore", headers=admin_headers).status_code == 200

    deleted = client.request(
        "DELETE", permanent_url, headers=admin_headers, json=confirmation(target_username)
    )
    assert deleted.status_code == 204, deleted.text
    with app.state.session_factory() as db:
        assert db.get(User, target_id) is None
        assert db.scalar(select(func.count()).select_from(ClientToken).where(ClientToken.user_id == target_id)) == 0
        assert db.scalar(select(func.count()).select_from(OAuthLoginCode).where(OAuthLoginCode.user_id == target_id)) == 0
        assert (
            db.scalar(
                select(func.count())
                .select_from(Notification)
                .where((Notification.user_id == target_id) | (Notification.player_uuid == TARGET_UUID))
            )
            == 0
        )
        assert db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == other_id)) == 1
        auth = db.get(Authorization, auth_id)
        assert auth is not None and auth.user_id is None and auth.player_uuid == TARGET_UUID
        assert db.get(Model, model_id) is not None
    # 旧 JWT / 旧客户端令牌立即失效；列表不再包含该账号
    assert client.get("/api/auth/me", headers=bearer(target_jwt)).status_code == 401
    assert client.get("/api/client/me", headers=client_headers).status_code == 401
    rows = client.get("/api/admin/users?include_deleted=true", headers=admin_headers).json()
    assert target_id not in {row["id"] for row in rows}
    assert client.request(
        "DELETE", f"/api/admin/users/{target_id}/permanent", headers=admin_headers, json=confirmation(target_username)
    ).status_code == 404

    # 同一 Minecraft UUID / 用户名可重新注册；残留授权按 player_uuid 保留，新账号可正常访问不报错
    re_registered = _sim(client, TARGET_UUID, "HardTarget")
    new_id = re_registered["user"]["id"]
    new_jwt = re_registered["access_token"]
    assert new_id != target_id
    assert re_registered["user"]["minecraft_uuid"] == TARGET_UUID
    assert re_registered["user"]["username"] == target_username
    assert re_registered["user"]["status"] == "active"
    assert client.get("/api/auth/me", headers=bearer(new_jwt)).status_code == 200
    assert client.get("/api/auth/me", headers=bearer(target_jwt)).status_code == 401
    assert client.get("/api/client/me", headers=client_headers).status_code == 401
    mine = client.get("/api/models/mine", headers=bearer(new_jwt))
    assert mine.status_code == 200, mine.text
    assert model_id in {item["id"] for item in mine.json()}
    notifications = client.get("/api/notifications", headers=bearer(new_jwt))
    assert notifications.status_code == 200, notifications.text
    # 旧账号的通知已物理清理，不会回填给新账号
    assert notifications.json()["items"] == []


def test_soft_deleted_account_can_be_permanently_deleted_and_uuid_reused(app, client, add_user):
    _admin_id, admin_headers = _admin_headers(client, add_user, "soft_then_hard_admin")
    created = _sim(client, TARGET_UUID, "SoftThenHard")
    user_id = created["user"]["id"]
    username = created["user"]["username"]
    soft = client.request(
        "DELETE", f"/api/admin/users/{user_id}", headers=admin_headers, json=confirmation(username)
    )
    assert soft.status_code == 204
    deleted_rows = client.get("/api/admin/users?status=deleted&include_deleted=true", headers=admin_headers).json()
    assert user_id in {row["id"] for row in deleted_rows}
    hard = client.request(
        "DELETE",
        f"/api/admin/users/{user_id}/permanent",
        headers=admin_headers,
        json=confirmation(username),
    )
    assert hard.status_code == 204, hard.text
    with app.state.session_factory() as db:
        assert db.get(User, user_id) is None
    rows = client.get("/api/admin/users?include_deleted=true", headers=admin_headers).json()
    assert user_id not in {row["id"] for row in rows}
    reborn = _sim(client, TARGET_UUID, "SoftThenHard")
    assert reborn["user"]["id"] != user_id
    assert reborn["user"]["minecraft_uuid"] == TARGET_UUID
    assert reborn["user"]["status"] == "active"


def test_hard_delete_blocks_last_admin_and_allows_self_delete_only_when_another_active_admin_exists(
    client, add_user
):
    root_id, root_headers = _admin_headers(client, add_user, "self_root")
    last = client.request(
        "DELETE",
        f"/api/admin/users/{root_id}/permanent",
        headers=root_headers,
        json=confirmation("self_root"),
    )
    assert last.status_code == 409 and last.json()["detail"]["code"] == "last_admin"
    assert client.get("/api/auth/me", headers=root_headers).status_code == 200

    second_id = add_user("second_admin", role="admin")
    second_headers = bearer(login_token(client, "second_admin"))
    # 存在另一个活跃管理员时允许管理员硬删除自己；旧 JWT 立即失效
    deleted = client.request(
        "DELETE",
        f"/api/admin/users/{root_id}/permanent",
        headers=root_headers,
        json=confirmation("self_root"),
    )
    assert deleted.status_code == 204, deleted.text
    assert client.get("/api/auth/me", headers=root_headers).status_code == 401
    assert client.get("/api/admin/users", headers=second_headers).status_code == 200
    # 第二个管理员成为最后一个管理员后同样不能硬删除
    last_second = client.request(
        "DELETE",
        f"/api/admin/users/{second_id}/permanent",
        headers=second_headers,
        json=confirmation("second_admin"),
    )
    assert last_second.status_code == 409 and last_second.json()["detail"]["code"] == "last_admin"


def test_hard_delete_author_with_models_is_rejected_without_breaking_fk(app, client, add_user):
    _admin_id, admin_headers = _admin_headers(client, add_user, "author_guard_admin")
    author_id = add_user("model_author_guard", role="author", minecraft_uuid=AUTHOR_UUID, minecraft_name="ModelAuthor")
    author_headers = bearer(login_token(client, "model_author_guard"))
    created = upload_model(client, author_headers["Authorization"].split(" ", 1)[1], "阻止硬删除的模型", b"model-guard")
    assert created.status_code == 201, created.text
    blocked = client.request(
        "DELETE",
        f"/api/admin/users/{author_id}/permanent",
        headers=admin_headers,
        json=confirmation("model_author_guard"),
    )
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert detail["code"] == "author_has_models" and detail["count"] == 1
    with app.state.session_factory() as db:
        assert db.get(User, author_id) is not None
        assert db.get(Model, created.json()["id"]) is not None
    # 仅下架但未转移作者时仍受 models.author_id RESTRICT 外键保护：拒绝而非 500 外键错误
    with app.state.session_factory() as db:
        model = db.get(Model, created.json()["id"])
        assert model is not None
        model.status = "taken_down"
        db.commit()
    preserved = client.request(
        "DELETE",
        f"/api/admin/users/{author_id}/permanent",
        headers=admin_headers,
        json=confirmation("model_author_guard"),
    )
    assert preserved.status_code == 409
    detail = preserved.json()["detail"]
    assert detail["code"] == "author_has_models" and detail["count"] == 1
    assert "转移" in detail["message"]
    with app.state.session_factory() as db:
        assert db.get(User, author_id) is not None


def test_api_key_permanent_delete_requires_admin_and_confirmation_and_invalidates_immediately(
    app, client, add_user
):
    _admin_id, admin_headers = _admin_headers(client, add_user, "apikey_delete_admin")
    add_user("apikey_delete_player", role="player", minecraft_uuid=PLAYER1_UUID)
    player_headers = bearer(login_token(client, "apikey_delete_player"))
    first = client.post("/api/admin/api-keys", headers=admin_headers, json={"name": "enabled-to-delete"})
    second = client.post("/api/admin/api-keys", headers=admin_headers, json={"name": "disabled-to-delete"})
    assert first.status_code == 201 and second.status_code == 201
    first_body, second_body = first.json(), second.json()
    first_id, first_key = first_body["id"], first_body["api_key"]
    second_id, second_key = second_body["id"], second_body["api_key"]
    assert client.patch(
        f"/api/admin/api-keys/{second_id}", headers=admin_headers, json={"enabled": False}
    ).status_code == 200
    assert client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers={"X-API-Key": first_key}).status_code == 200

    # 仅管理员；非管理员即使带确认也 403，不删除
    denied = client.request(
        "DELETE",
        f"/api/admin/api-keys/{first_id}",
        headers=player_headers,
        json=confirmation("enabled-to-delete"),
    )
    assert denied.status_code == 403
    assert first_id in {row["id"] for row in client.get("/api/admin/api-keys", headers=admin_headers).json()}
    # 二次确认：缺确认 / 缺立即勾选 / 名称不匹配都 422
    assert client.request("DELETE", f"/api/admin/api-keys/{first_id}", headers=admin_headers).status_code == 422
    no_immediate = client.request(
        "DELETE",
        f"/api/admin/api-keys/{first_id}",
        headers=admin_headers,
        json={"confirm": True, "confirm_text": "enabled-to-delete", "acknowledge_immediate": False},
    )
    assert no_immediate.status_code == 422
    wrong = client.request(
        "DELETE",
        f"/api/admin/api-keys/{first_id}",
        headers=admin_headers,
        json={"confirm": True, "confirm_text": "wrong-key-name", "acknowledge_immediate": True},
    )
    assert wrong.status_code == 422
    assert client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers={"X-API-Key": first_key}).status_code == 200

    # 删除启用中的 Key：204、空响应体、列表消失、后续鉴权失败
    deleted = client.request(
        "DELETE",
        f"/api/admin/api-keys/{first_id}",
        headers=admin_headers,
        json=confirmation(first_body["name"]),
    )
    assert deleted.status_code == 204, deleted.text
    assert deleted.content == b""
    listed = client.get("/api/admin/api-keys", headers=admin_headers).json()
    assert first_id not in {row["id"] for row in listed}
    assert client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers={"X-API-Key": first_key}).status_code == 401
    assert client.get(
        f"/api/server/lookup/{PLAYER1_UUID}", headers={"X-API-Key": first_key}
    ).status_code == 401
    assert first_key not in deleted.text

    # 已禁用的 Key 也可以永久删除；按 ID 确认也可用
    deleted_disabled = client.request(
        "DELETE",
        f"/api/admin/api-keys/{second_id}",
        headers=admin_headers,
        json=confirmation(str(second_id)),
    )
    assert deleted_disabled.status_code == 204, deleted_disabled.text
    listed = client.get("/api/admin/api-keys", headers=admin_headers).json()
    assert listed == []
    assert client.get(f"/api/users/lookup/{PLAYER1_UUID}", headers={"X-API-Key": second_key}).status_code == 401
    assert client.request(
        "DELETE",
        f"/api/admin/api-keys/{second_id}",
        headers=admin_headers,
        json=confirmation(str(second_id)),
    ).status_code == 404


def test_production_mode_login_page_only_microsoft_and_oauth_config_preserved(app, client, add_user):
    # 用同一 SQLite 路径构造生产配置（关闭开发测试登录），保留数据库中的 OAuth 配置
    settings = app.state.settings
    prod_settings = settings.model_copy(update={"dev_test_login_enabled": False, "seed_test_accounts": False})
    admin_id = add_user("prod_oauth_admin", role="admin")
    prod_app = create_app(prod_settings)
    with TestClient(prod_app) as prod_client:
        with prod_app.state.session_factory() as db:
            admin = db.get(User, admin_id)
            assert admin is not None
            token, _ = create_access_token(admin.id, admin.username, admin.role, prod_settings)
        headers = bearer(token)
        configured = _configure(
            prod_client, headers, microsoft_redirect_uri="http://127.0.0.1:8000/api/auth/microsoft/callback"
        )
        assert configured["microsoft_oauth_enabled"] is True
        assert configured["microsoft_redirect_uri"] == "http://127.0.0.1:8000/api/auth/microsoft/callback"
        # 后端开关：只返回 Microsoft 启用；开发登录选项禁用、所有测试/密码入口 403
        assert prod_client.get("/api/auth/microsoft/status").json() == {"enabled": True}
        assert prod_client.get("/api/auth/dev-login/options").json() == {"enabled": False, "accounts": []}
        assert prod_client.post("/api/auth/login", json={"username": "prod_oauth_admin", "password": PASSWORD}).status_code == 403
        assert prod_client.post("/api/auth/dev-login", json={"account": "TestAdmin"}).status_code == 403
        assert prod_client.post("/api/auth/dev-login", json={"account": "TestUser"}).status_code == 403
        assert prod_client.post(
            "/api/auth/dev-login/simulate-microsoft",
            json={"minecraft_uuid": TARGET_UUID, "minecraft_name": "NoDev"},
        ).status_code == 403
        assert prod_client.get("/api/admin/dev-test-accounts", headers=headers).status_code == 403
        assert prod_client.patch(
            "/api/admin/dev-test-accounts/user",
            headers=headers,
            json={"minecraft_uuid": TARGET_UUID, "minecraft_name": "NoDev"},
        ).status_code == 403
        # 前端：登录页只渲染 Microsoft 登录区域；dev 区域静态隐藏、快捷按钮初始为空、无用户名/密码表单
        html = prod_client.get("/admin/").text
        js = prod_client.get("/admin/app.js").text
        assert 'id="dev-login-area" class="dev-login-area hidden"' in html
        assert 'id="oauth-login-area"' in html and 'id="microsoft-login-btn"' in html
        for removed in ('id="login-form"', 'id="register-form"', 'id="login-username"', 'id="login-password"'):
            assert removed not in html
        assert '$("dev-login-area").classList.toggle("hidden", !dev);' in js
        assert '$("oauth-login-area").classList.toggle("hidden", !oauth);' in js
        assert "state.devTestLoginEnabled === true" in js and "state.microsoftEnabled === true" in js
        # OAuth 配置保留：重新读取后台设置仍在
        read_back = prod_client.get("/api/admin/settings", headers=headers)
        assert read_back.status_code == 200
        data = read_back.json()
        assert data["microsoft_oauth_enabled"] is True
        assert data["microsoft_redirect_uri"] == "http://127.0.0.1:8000/api/auth/microsoft/callback"
        assert data["microsoft_client_id"] and data["microsoft_tenant_id"]
        # 发起 OAuth 跳转仍可用（只显示 / 提供 Microsoft 登录）
        started = prod_client.get("/api/auth/microsoft/login?role=player", follow_redirects=False)
        assert started.status_code == 302
        assert started.headers["location"].startswith("https://login.microsoftonline.com/")


def test_startup_bootstrap_admin_promotes_existing_active_account_only(settings, workdir):
    bootstrap_uuid = TARGET_UUID
    startup_settings = settings.model_copy(
        update={
            "bootstrap_admin_minecraft_uuid": bootstrap_uuid,
            "dev_test_login_enabled": False,
            "seed_test_accounts": False,
        }
    )
    app = create_app(startup_settings)
    init_database(app.state.engine)
    with app.state.session_factory() as db:
        active = User(
            username="ambiel_player",
            password_hash="!oauth!startup",
            minecraft_uuid=bootstrap_uuid,
            minecraft_name="Ambiel",
            minecraft_verified_at=utcnow(),
            role="player",
            status="active",
            display_name="Ambiel",
        )
        disabled = User(
            username="disabled_bootstrap",
            password_hash="!oauth!startup",
            minecraft_uuid="dddddddd-1111-4111-8111-111111111111",
            minecraft_name="DisabledBootstrap",
            minecraft_verified_at=utcnow(),
            role="player",
            status="disabled",
            display_name="DisabledBootstrap",
        )
        db.add_all([active, disabled])
        db.commit()
        active_id = active.id
        disabled_id = disabled.id
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        with app.state.session_factory() as db:
            promoted = db.get(User, active_id)
            untouched = db.get(User, disabled_id)
            assert promoted is not None and promoted.role == "admin" and promoted.status == "active"
            assert untouched is not None and untouched.role == "player" and untouched.status == "disabled"
    # 环境变量指向不存在的账号时启动不会创建账号
    settings_other = settings.model_copy(
        update={
            "database_url": f"sqlite:///{(workdir / 'startup-other.db').as_posix()}",
            "bootstrap_admin_minecraft_uuid": "99999999-1111-4111-8111-111111111111",
            "dev_test_login_enabled": False,
            "seed_test_accounts": False,
        }
    )
    other_app = create_app(settings_other)
    with TestClient(other_app):
        pass
    with other_app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_promote_admin_cli_upgrades_existing_active_verified_account_and_refuses_unsafe_targets(
    tmp_path: Path, monkeypatch, capsys
):
    db_path = tmp_path / "promote-admin.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{db_path.as_posix()}",
        bootstrap_admin_minecraft_uuid="",
    )
    engine = build_engine(settings)
    init_database(engine)
    factory = build_session_factory(engine)
    with factory() as db:
        player = User(
            username="ambiel_existing",
            password_hash="!oauth!cli",
            minecraft_uuid=TARGET_UUID,
            minecraft_name="Ambiel",
            minecraft_verified_at=utcnow(),
            role="player",
            status="active",
            display_name="Ambiel",
        )
        pending = User(
            username="pending_target",
            password_hash="!oauth!cli",
            minecraft_uuid="ffffffff-1111-4111-8111-111111111111",
            minecraft_name="PendingTarget",
            minecraft_verified_at=utcnow(),
            role="author",
            status="pending",
            display_name="PendingTarget",
        )
        db.add_all([player, pending])
        db.commit()
        player_id = player.id
        pending_id = pending.id
    engine.dispose()

    assert cli_main(["promote-admin", "--minecraft-uuid", TARGET_UUID]) == 0
    output = capsys.readouterr().out
    assert "已提升为管理员" in output and "ambiel_existing" in output
    assert "postgres" not in output and "sqlite" not in output
    # 再次执行幂等
    assert cli_main(["promote-admin", "--minecraft-uuid", TARGET_UUID]) == 0
    assert "已经是管理员" in capsys.readouterr().out
    # 非 active / 不存在：拒绝且不修改
    assert cli_main(["promote-admin", "--minecraft-uuid", "ffffffff-1111-4111-8111-111111111111"]) == 1
    assert "不是 active" in capsys.readouterr().err
    assert cli_main(["promote-admin", "--minecraft-uuid", "99999999-1111-4111-8111-111111111111"]) == 1
    assert "未找到" in capsys.readouterr().err
    engine = build_engine(settings)
    factory = build_session_factory(engine)
    try:
        with factory() as db:
            assert db.get(User, player_id).role == "admin"
            assert db.get(User, pending_id).role == "author" and db.get(User, pending_id).status == "pending"
    finally:
        engine.dispose()
