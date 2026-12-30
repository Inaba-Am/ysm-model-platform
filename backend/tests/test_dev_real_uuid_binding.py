"""阶段二测试补丁：仅 DEV_TEST_LOGIN_ENABLED=true 的真实正版 UUID 本地联调能力。

覆盖：
- 模拟微软验证登录（仅开发模式）：按真实正版 UUID 查找或创建已验证账号并登录；
- 管理员把 TestAdmin / TestAuthor / TestUser 绑定到真实正版 UUID / 正版名（标记已验证）；
- 绑定真实 UUID 的测试 / 模拟账号可生成独立客户端令牌，令牌绑定该真实 UUID，UUID 不匹配仍 403；
- 生产模式（DEV_TEST_LOGIN_ENABLED=false）全部入口返回 403 / 隐藏，不创建账号、不改测试账号。
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import Settings
from app.main import create_app
from app.models import ClientToken, User, utcnow
from app.security import create_access_token, hash_password
from support import bearer, login_token, upload_model

REAL_UUID_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
REAL_UUID_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
REAL_UUID_C = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
REAL_UUID_D = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
REAL_UUID_E = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"


def _client_headers(token: str, minecraft_uuid: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Minecraft-UUID": minecraft_uuid}


def _dev_login(client, account: str) -> dict:
    response = client.post("/api/auth/dev-login", json={"account": account})
    assert response.status_code == 200, response.text
    return response.json()


def test_simulated_microsoft_login_binds_real_uuid_and_issues_bound_client_token(app, client):
    # 模拟微软验证登录：大写 + 无连字符 UUID 也会被规范化；不经过微软 / Minecraft 网络
    created = client.post(
        "/api/auth/dev-login/simulate-microsoft",
        json={"minecraft_uuid": REAL_UUID_A.replace("-", "").upper(), "minecraft_name": "RealSteve"},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    user = body["user"]
    assert user["minecraft_uuid"] == REAL_UUID_A
    assert user["minecraft_name"] == "RealSteve"
    assert user["minecraft_verified"] is True
    assert user["minecraft_uuid_suffix"] == "aaaaaa"
    assert user["role"] == "player" and user["status"] == "active"
    assert user["display_name"] == "RealSteve"
    # 接口返回与 /api/auth/login 相同结构的有效会话：token == access_token、bearer、7 天有效
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 7 * 86400
    assert body["access_token"] and body["access_token"] == body["token"]
    jwt = body["access_token"]
    # 返回的 JWT 是真实可用登录态：能访问 /api/auth/me、/api/profile，并可签发独立客户端令牌
    me = client.get("/api/auth/me", headers=bearer(jwt))
    assert me.status_code == 200 and me.json()["id"] == user["id"]
    assert me.json()["minecraft_uuid"] == REAL_UUID_A and me.json()["minecraft_verified"] is True
    profile = client.get("/api/profile", headers=bearer(jwt))
    assert profile.status_code == 200 and profile.json()["id"] == user["id"]

    with app.state.session_factory() as db:
        row = db.get(User, user["id"])
        assert row.password_hash.startswith("!oauth!")  # 不是可用 bcrypt 密码，不能密码登录
        assert row.minecraft_verified_at is not None

    # 同一正版 UUID 再次模拟登录：复用同一账号，不重复建号，刷新 minecraft_name
    again = client.post(
        "/api/auth/dev-login/simulate-microsoft",
        json={"minecraft_uuid": REAL_UUID_A, "minecraft_name": "RealSteve2"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["user"]["id"] == user["id"]
    assert again.json()["user"]["minecraft_name"] == "RealSteve2"
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.minecraft_uuid == REAL_UUID_A)) == 1

    # 绑定真实 UUID 的模拟账号可以生成独立客户端令牌，令牌绑定该真实 UUID
    jwt2 = again.json()["access_token"]
    issued = client.post(
        "/api/auth/client-tokens", headers=bearer(jwt2), json={"label": "真实正版客户端"}
    )
    assert issued.status_code == 201, issued.text
    token = issued.json()
    assert token["minecraft_uuid"] == REAL_UUID_A
    assert token["token"].startswith("ysm_client_")

    ok = client.get("/api/client/me", headers=_client_headers(token["token"], REAL_UUID_A))
    assert ok.status_code == 200, ok.text
    assert ok.json()["user"]["minecraft_uuid"] == REAL_UUID_A
    assert ok.json()["user"]["minecraft_verified"] is True

    # 已有正版 UUID 校验不变：令牌绑定 UUID != 当前游戏 UUID 仍拒绝
    mismatch = client.get("/api/client/me", headers=_client_headers(token["token"], REAL_UUID_B))
    assert mismatch.status_code == 403
    assert mismatch.json()["detail"]["code"] == "client_token_uuid_mismatch"
    assert mismatch.json()["detail"]["message"] == "该令牌属于其他正版账号"
    mine_mismatch = client.get("/api/client/models/mine", headers=_client_headers(token["token"], REAL_UUID_B))
    assert mine_mismatch.status_code == 403
    download_mismatch = client.get(
        "/api/client/models/1/download", headers=_client_headers(token["token"], REAL_UUID_B)
    )
    assert download_mismatch.status_code == 403

    # 参数校验：非法 UUID / 非法正版名 / 多余字段 → 422
    for payload in (
        {"minecraft_uuid": "not-a-uuid", "minecraft_name": "Steve"},
        {"minecraft_uuid": REAL_UUID_B, "minecraft_name": "x"},
        {"minecraft_uuid": REAL_UUID_B, "minecraft_name": "中文名字"},
        {"minecraft_uuid": REAL_UUID_B, "minecraft_name": "Too_Long_Name_123"},
        {"minecraft_uuid": REAL_UUID_B, "minecraft_name": "ValidName", "role": "admin"},
    ):
        bad = client.post("/api/auth/dev-login/simulate-microsoft", json=payload)
        assert bad.status_code == 422, (payload, bad.status_code, bad.text)

    # 已存在账号被禁用后模拟登录同样拒绝（不绕过禁用状态）
    with app.state.session_factory() as db:
        row = db.get(User, user["id"])
        row.status = "disabled"
        db.commit()
    refused = client.post(
        "/api/auth/dev-login/simulate-microsoft",
        json={"minecraft_uuid": REAL_UUID_A, "minecraft_name": "RealSteve2"},
    )
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "account_disabled"


def test_admin_binds_test_accounts_to_real_uuid_and_tokens_use_real_uuid(app, client):
    # 先以初始测试 UUID 登录 TestAuthor 并生成旧令牌，用于验证重新绑定后旧令牌自动失效
    old_author = _dev_login(client, "author")
    assert old_author["user"]["minecraft_uuid"] == "22222222-2222-4222-8222-222222222222"
    old_token_resp = client.post(
        "/api/auth/client-tokens", headers=bearer(old_author["access_token"]), json={"label": "旧测试 UUID 令牌"}
    )
    assert old_token_resp.status_code == 201
    old_token = old_token_resp.json()["token"]
    assert client.get(
        "/api/client/me",
        headers=_client_headers(old_token, "22222222-2222-4222-8222-222222222222"),
    ).status_code == 200

    admin_login = _dev_login(client, "TestAdmin")
    admin_jwt = admin_login["access_token"]

    listed = client.get("/api/admin/dev-test-accounts", headers=bearer(admin_jwt))
    assert listed.status_code == 200, listed.text
    rows = {row["key"]: row for row in listed.json()}
    assert set(rows) == {"admin", "author", "user"}
    assert {row["label"] for row in rows.values()} == {"TestAdmin", "TestAuthor", "TestUser"}
    assert rows["admin"]["minecraft_uuid"] is None and rows["admin"]["minecraft_verified"] is False
    assert rows["author"]["minecraft_uuid"] == "22222222-2222-4222-8222-222222222222"
    assert rows["user"]["minecraft_uuid"] == "11111111-1111-4111-8111-111111111111"

    # 非管理员不能访问开发测试账号接口
    assert client.get("/api/admin/dev-test-accounts", headers=bearer(old_author["access_token"])).status_code == 403

    # 管理员把 TestAuthor 绑定到真实正版 UUID（无连字符大写也可）
    patched = client.patch(
        "/api/admin/dev-test-accounts/author",
        headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_C.replace("-", "").upper(), "minecraft_name": "RealAuthor"},
    )
    assert patched.status_code == 200, patched.text
    author_row = patched.json()
    assert author_row["key"] == "author" and author_row["label"] == "TestAuthor"
    assert author_row["username"] == "test_author" and author_row["role"] == "author"
    assert author_row["minecraft_uuid"] == REAL_UUID_C
    assert author_row["minecraft_name"] == "RealAuthor"
    assert author_row["minecraft_verified"] is True
    assert author_row["status"] == "active"

    with app.state.session_factory() as db:
        author_db = db.scalar(select(User).where(User.username == "test_author"))
        assert author_db.minecraft_verified_at is not None
        assert author_db.minecraft_uuid == REAL_UUID_C

    # TestAuthor 快捷登录现在返回真实 UUID，并可生成绑定真实 UUID 的独立客户端令牌
    new_author = _dev_login(client, "TestAuthor")
    assert new_author["user"]["id"] == old_author["user"]["id"]
    assert new_author["user"]["minecraft_uuid"] == REAL_UUID_C
    assert new_author["user"]["minecraft_name"] == "RealAuthor"
    assert new_author["user"]["minecraft_verified"] is True
    new_author_jwt = new_author["access_token"]

    # 旧令牌绑定旧测试 UUID：账号当前 UUID 已变化 → 立即 401
    stale = client.get(
        "/api/client/me",
        headers=_client_headers(old_token, "22222222-2222-4222-8222-222222222222"),
    )
    assert stale.status_code == 401
    assert stale.json()["detail"]["code"] == "client_token_invalid"

    issued_author = client.post(
        "/api/auth/client-tokens", headers=bearer(new_author_jwt), json={"label": "作者真实正版令牌"}
    )
    assert issued_author.status_code == 201, issued_author.text
    author_token = issued_author.json()
    assert author_token["minecraft_uuid"] == REAL_UUID_C
    ok_author = client.get("/api/client/me", headers=_client_headers(author_token["token"], REAL_UUID_C))
    assert ok_author.status_code == 200 and ok_author.json()["user"]["username"] == "test_author"
    assert ok_author.json()["user"]["minecraft_name"] == "RealAuthor"

    # 真实 UUID 的 TestAuthor 可以正常上传模型并按真实 UUID 授权；客户端令牌按真实 UUID 拿到模型
    model = upload_model(client, new_author_jwt, "真实 UUID 模型", b"real-uuid-model", version="v1").json()
    granted = client.post(
        f"/api/models/{model['id']}/authorizations",
        headers=bearer(new_author_jwt),
        json={"minecraft_uuid": REAL_UUID_C},
    )
    assert granted.status_code == 201, granted.text
    assert granted.json()["player_uuid"] == REAL_UUID_C
    assert granted.json()["user_id"] == new_author["user"]["id"]  # 自动关联到已验证的 TestAuthor 账号
    mine = client.get("/api/client/models/mine", headers=_client_headers(author_token["token"], REAL_UUID_C))
    assert mine.status_code == 200
    assert model["id"] in {item["id"] for item in mine.json()}
    # 用真实 UUID 下载成功；换成其他 UUID 仍 403
    download = client.get(
        f"/api/client/models/{model['id']}/download", headers=_client_headers(author_token["token"], REAL_UUID_C)
    )
    assert download.status_code == 200
    assert client.get(
        f"/api/client/models/{model['id']}/download", headers=_client_headers(author_token["token"], REAL_UUID_B)
    ).status_code == 403

    # TestUser 别名 + 真实 UUID 绑定
    user_patch = client.patch(
        "/api/admin/dev-test-accounts/TestUser",
        headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_D, "minecraft_name": "RealUser"},
    )
    assert user_patch.status_code == 200, user_patch.text
    assert user_patch.json()["key"] == "user"
    assert user_patch.json()["minecraft_uuid"] == REAL_UUID_D and user_patch.json()["minecraft_verified"] is True
    new_user = _dev_login(client, "user")
    assert new_user["user"]["minecraft_uuid"] == REAL_UUID_D
    assert new_user["user"]["minecraft_name"] == "RealUser"
    user_token = client.post(
        "/api/auth/client-tokens", headers=bearer(new_user["access_token"]), json={"label": "玩家真实正版令牌"}
    ).json()
    assert user_token["minecraft_uuid"] == REAL_UUID_D
    assert client.get("/api/client/me", headers=_client_headers(user_token["token"], REAL_UUID_D)).status_code == 200
    assert client.get("/api/client/me", headers=_client_headers(user_token["token"], REAL_UUID_C)).status_code == 403

    # TestAdmin 也可绑定真实 UUID 并生成令牌（角色仍为 admin）
    admin_patch = client.patch(
        "/api/admin/dev-test-accounts/admin",
        headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_E, "minecraft_name": "RealAdmin"},
    )
    assert admin_patch.status_code == 200, admin_patch.text
    assert admin_patch.json()["key"] == "admin" and admin_patch.json()["role"] == "admin"
    assert admin_patch.json()["minecraft_verified"] is True
    admin_again = _dev_login(client, "admin")
    assert admin_again["user"]["minecraft_uuid"] == REAL_UUID_E
    assert admin_again["user"]["minecraft_name"] == "RealAdmin"
    assert admin_again["user"]["role"] == "admin"
    admin_token = client.post(
        "/api/auth/client-tokens", headers=bearer(admin_again["access_token"]), json={}
    )
    assert admin_token.status_code == 201
    assert admin_token.json()["minecraft_uuid"] == REAL_UUID_E

    # UUID 已被其他已验证账号绑定 → 409 minecraft_uuid_conflict
    conflict = client.patch(
        "/api/admin/dev-test-accounts/user",
        headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": "ConflictName"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "minecraft_uuid_conflict"

    # 参数校验与未知账号
    assert client.patch(
        "/api/admin/dev-test-accounts/author", headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": None},
    ).status_code == 422
    assert client.patch(
        "/api/admin/dev-test-accounts/author", headers=bearer(admin_jwt),
        json={"minecraft_uuid": "not-a-uuid", "minecraft_name": "RealAuthor"},
    ).status_code == 422
    assert client.patch(
        "/api/admin/dev-test-accounts/author", headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": "bad name!"},
    ).status_code == 422
    assert client.patch(
        "/api/admin/dev-test-accounts/author", headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": "RealAuthor", "role": "admin"},
    ).status_code == 422
    assert client.patch(
        "/api/admin/dev-test-accounts/nobody", headers=bearer(admin_jwt),
        json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": "RealAuthor"},
    ).status_code == 404

    # 清除 TestUser 绑定：回到未验证，不能生成客户端令牌；之前生成的令牌也因 UUID 不匹配失效
    cleared = client.patch(
        "/api/admin/dev-test-accounts/user",
        headers=bearer(admin_jwt),
        json={"minecraft_uuid": None, "minecraft_name": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["minecraft_uuid"] is None and cleared.json()["minecraft_verified"] is False
    cleared_user_login = _dev_login(client, "user")
    assert cleared_user_login["user"]["minecraft_verified"] is False
    assert cleared_user_login["user"]["minecraft_uuid"] is None
    cannot_issue = client.post(
        "/api/auth/client-tokens", headers=bearer(cleared_user_login["access_token"]), json={}
    )
    assert cannot_issue.status_code == 403
    assert cannot_issue.json()["detail"]["code"] == "minecraft_not_verified"
    remaining = client.get("/api/client/me", headers=_client_headers(user_token["token"], REAL_UUID_D))
    assert remaining.status_code == 403
    assert remaining.json()["detail"]["code"] == "minecraft_not_verified"


def test_dev_binding_and_simulated_login_are_fully_disabled_in_production(workdir):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(workdir / 'prod-dev-patch.db').as_posix()}",
        secret_key="prod-dev-patch-secret-0123456789-abcdefghijklmnopqrstuvwxyz",
        bcrypt_rounds=4,
        upload_dir=workdir / "uploads",
        storage_base_dir=workdir,
        max_upload_bytes=64 * 1024,
        cleanup_background_enabled=False,
    )
    assert settings.dev_test_login_enabled is False
    app = create_app(settings)
    with TestClient(app) as client:
        # 模拟微软验证登录：生产 403 dev_test_login_disabled
        simulated = client.post(
            "/api/auth/dev-login/simulate-microsoft",
            json={"minecraft_uuid": REAL_UUID_A, "minecraft_name": "RealSteve"},
        )
        assert simulated.status_code == 403
        assert simulated.json()["detail"]["code"] == "dev_test_login_disabled"
        # 既有开发测试入口也全部保持关闭
        assert client.get("/api/auth/dev-login/options").json() == {"enabled": False, "accounts": []}
        assert client.post("/api/auth/dev-login", json={"account": "user"}).status_code == 403

        # 管理员 JWT（生产模式创建普通管理员账号）访问开发测试账号接口仍 403；未登录 401
        with app.state.session_factory() as db:
            admin = User(
                username="prodadmin",
                password_hash=hash_password("ProdAdmin#2026", rounds=4),
                minecraft_uuid=REAL_UUID_B,
                minecraft_name="ProdAdmin",
                minecraft_verified_at=utcnow(),
                role="admin",
                status="active",
                display_name="ProdAdmin",
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            admin_id = admin.id
        admin_jwt, _ = create_access_token(admin_id, "prodadmin", "admin", settings)

        denied_get = client.get("/api/admin/dev-test-accounts", headers=bearer(admin_jwt))
        assert denied_get.status_code == 403
        assert denied_get.json()["detail"]["code"] == "dev_test_login_disabled"
        denied_patch = client.patch(
            "/api/admin/dev-test-accounts/author",
            headers=bearer(admin_jwt),
            json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": "RealAuthor"},
        )
        assert denied_patch.status_code == 403
        assert denied_patch.json()["detail"]["code"] == "dev_test_login_disabled"
        assert client.get("/api/admin/dev-test-accounts").status_code == 401
        assert client.patch(
            "/api/admin/dev-test-accounts/author", json={"minecraft_uuid": REAL_UUID_C, "minecraft_name": "RealAuthor"}
        ).status_code == 401

        # 生产模式下这些调用不创建任何账号，也不改动 / 种子测试账号
        with app.state.session_factory() as db:
            users = db.scalars(select(User)).all()
            assert [u.username for u in users] == ["prodadmin"]
            assert db.scalar(select(func.count()).select_from(ClientToken)) == 0


def test_web_console_dev_binding_ui_and_production_hiding_contract(client):
    html = client.get("/admin/").text
    # 登录页开发测试区：保留 Test* 快捷按钮 + 新增模拟微软验证登录表单（都在 dev-login-area 内，由后端开关控制显隐）
    for marker in (
        'id="dev-login-area" class="dev-login-area hidden"',
        'id="dev-login-buttons" class="dev-login-grid"',
        'id="dev-sim-login-form"',
        'id="dev-sim-uuid"',
        'id="dev-sim-name"',
        'type="button" id="dev-sim-login-btn"',
        'id="oauth-dev-hint"',
        "仅本地测试",
        "仅本地 / 自动化测试",
        "仅 DEV_TEST_LOGIN_ENABLED=true",
        '/admin/app.js?v=20261230',
        '/admin/styles.css?v=20261230',
    ):
        assert marker in html, f"missing dev login markup: {marker}"
    # 模拟登录按钮必须是 type="button"，点击不会触发浏览器原生表单提交 / 整页刷新
    assert '<button type="submit" id="dev-sim-login-btn"' not in html
    # 过时的“阶段一仅包含后端、数据库、API 与 Web 后台”文案已改为通用说明
    assert "阶段一仅包含后端、数据库、API 与 Web 后台" not in html
    assert "模型授权 · 分发 · Forge 客户端同步" in html
    # 生产模式不允许出现本地密码表单 / 注册 UUID 表单（原有清理保持）
    for removed in ('id="login-form"', 'id="register-form"', 'id="login-username"', 'id="login-password"'):
        assert removed not in html

    js = client.get("/admin/app.js").text
    for marker in (
        "/api/auth/dev-login/simulate-microsoft",
        "onDevSimulatedLoginSubmit",
        "dev-sim-login-form",
        "/api/admin/dev-test-accounts",
        "renderDevTestAccountsPanel",
        "devTestAccountAdmin",
        "devTestAccountsAvailable",
        "devSimSubmitting",
        "save-dev-test-account",
        "开发测试账号绑定（仅本地测试）",
        'state.devTestAccountsAvailable === true && state.user && state.user.role === "admin"',
        'devSimBtn.addEventListener("click"',
        'devSimForm.addEventListener("submit"',
        "if (state.devSimSubmitting) return;",
        'res.access_token || !res.user',
        'event.preventDefault();',
    ):
        assert marker in js, f"missing dev binding JS marker: {marker}"
    # 开发模式下若 OAuth 已启用，Microsoft 登录按钮也同时显示；且不再被 dev 模式拦截
    assert '$("oauth-login-area").classList.toggle("hidden", !oauth);' in js
    assert '$("oauth-dev-hint")' in js
    assert "if (!state.microsoftEnabled || state.devTestLoginEnabled) return;" not in js
    assert "if (!state.microsoftEnabled) return;" in js
    # 开发测试区域与设置面板的渲染都依赖 DEV_TEST_LOGIN_ENABLED=true 的运行时开关
    assert '$("dev-login-area").classList.toggle("hidden", !dev);' in js
    # 设置面板显示与否由后端开发测试账号接口是否可用决定（生产 403 → 完全不渲染）
    assert "state.devTestAccountsAvailable = true;" in js
    assert "state.devTestAccountsAvailable = false;" in js

    # OpenAPI 注册了新增的开发测试接口（生产行为由后端测试验证 403）
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/auth/dev-login/simulate-microsoft" in paths
    assert "/api/admin/dev-test-accounts" in paths
    assert "/api/admin/dev-test-accounts/{account}" in paths
