"""阶段一基础设施核对：表结构、OpenAPI 契约、静态 Web 后台与健康检查。"""

from __future__ import annotations

from sqlalchemy import create_engine, inspect, text


def test_database_tables_match_minimal_contract(app, client):
    inspector = inspect(app.state.engine)
    tables = set(inspector.get_table_names())
    assert {"users", "models", "authorizations", "system_settings", "api_keys", "oauth_states", "oauth_login_codes"} <= tables

    columns = {table: {c["name"] for c in inspector.get_columns(table)} for table in tables}
    assert {"id", "username", "password_hash", "minecraft_uuid", "minecraft_name", "minecraft_verified_at", "role", "status", "created_at"} <= columns["users"]
    assert {
        "id", "author_id", "name", "source_type", "download_url", "local_path",
        "sha256_hash", "file_size", "created_at",
    } <= columns["models"]
    assert {"id", "model_id", "player_uuid", "user_id", "created_at"} <= columns["authorizations"]
    assert {"key", "value"} <= columns["system_settings"]
    assert {"id", "name", "key_hash", "enabled", "created_at"} <= columns["api_keys"]
    # API Key 表不保存明文
    assert "key" not in columns["api_keys"]
    assert "key_raw" not in columns["api_keys"]
    assert {"state_hash", "code_verifier", "role", "client_id", "tenant_id", "redirect_uri", "expires_at"} <= columns["oauth_states"]
    assert {"code_hash", "user_id", "expires_at"} <= columns["oauth_login_codes"]

    with app.state.session_factory() as db:
        from app.models import SystemSetting

        settings = {row.key: row.value for row in db.query(SystemSetting).all()}
    assert settings["microsoft_oauth_enabled"] == "false"
    assert settings["microsoft_client_id"] == ""
    assert settings["microsoft_tenant_id"] == ""
    assert settings["microsoft_redirect_uri"] == ""
    assert settings["microsoft_client_secret_encrypted"] == ""
    assert settings["storage_root"] == "./storage"


def test_health_openapi_and_required_contract_operations(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["service"] == "ysm-platform-backend"

    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    paths = spec.json()["paths"]
    required = {
        "/api/auth/login": {"post"},
        "/api/auth/me": {"get"},
        "/api/auth/microsoft/status": {"get"},
        "/api/auth/microsoft/login": {"get"},
        "/api/auth/microsoft/callback": {"get"},
        "/api/auth/microsoft/exchange": {"post"},
        "/api/auth/dev-login/options": {"get"},
        "/api/auth/dev-login": {"post"},
        "/api/profile": {"get", "patch"},
        "/api/authors/{author_id}": {"get"},
        "/api/models/mine/cards": {"get"},
        "/api/avatars/{user_id}": {"get"},
        "/api/models": {"get", "post"},
        "/api/models/upload": {"post"},
        "/api/models/mine": {"get"},
        "/api/models/{model_id}/download": {"get"},
        "/api/models/{model_id}/authorizations": {"get", "post"},
        "/api/users/lookup/{minecraft_uuid}": {"get"},
        "/api/admin/settings": {"get", "put"},
        "/api/admin/storage/migrate": {"post"},
        "/api/admin/users": {"get"},
        "/api/admin/users/{user_id}/approve": {"post"},
        "/api/admin/users/{user_id}/restore": {"post"},
        "/api/admin/api-keys": {"get", "post"},
    }
    for path, methods in required.items():
        assert path in paths, path
        assert methods <= set(paths[path].keys()), (path, paths[path].keys())
    # 手填 UUID 的公开注册已下线，不再出现在 OpenAPI 契约中
    assert "/api/auth/register" not in paths
    lookup_spec = paths["/api/users/lookup/{minecraft_uuid}"]["get"]
    header_names = {p["name"].lower() for p in lookup_spec.get("parameters", [])}
    assert "x-api-key" in header_names
    assert spec.json()["info"]["title"].startswith("YSM")


def test_admin_web_assets_are_served_without_external_dependencies(client):
    root = client.get("/", follow_redirects=False)
    assert root.status_code in (302, 307)
    assert root.headers["location"] == "/admin/"

    index = client.get("/admin/")
    assert index.status_code == 200
    assert index.headers["content-type"].startswith("text/html")
    html = index.text
    for marker in ('id="auth-screen"', 'id="app-screen"', 'id="public-screen"', 'id="model-form"', 'id="authz-modal"', 'id="confirm-modal"', 'id="microsoft-login-btn"', 'id="oauth-role"', 'id="dev-login-area"'):
        assert marker in html
    # 登录页清理所有旧的本地密码表单、登录 / 注册 tab 与重复注册 OAuth 按钮
    for removed in ('id="reg-username"', 'id="reg-uuid"', 'id="reg-password"', 'id="reg-password2"', 'id="register-submit"', 'id="register-form"', 'id="login-form"', 'id="tab-login"', 'id="tab-register"', 'id="login-username"', 'id="login-password"', 'id="login-submit"', 'id="microsoft-register-btn"', 'id="reg-role"', 'id="oauth-register-area"'):
        assert removed not in html
    assert "登录后台" not in html
    assert "Microsoft OAuth" in html and "Redirect URI" not in html  # 配置表单位于控制台，由 JS 动态渲染
    assert "/admin/app.js" in html and "/admin/styles.css" in html
    # 无任何外部脚本 / 样式资源（placeholder 文案不算）
    assert '<script src="http' not in html
    assert 'href="http' not in html
    assert '<link rel="stylesheet" href="/admin/styles.css?v=20261230">' in html
    assert '<script src="/admin/app.js?v=20261230" defer></script>' in html

    js = client.get("/admin/app.js")
    assert js.status_code == 200
    assert "application/javascript" in js.headers["content-type"] or "text/javascript" in js.headers["content-type"]
    assert "bootstrap();" in js.text
    assert "/api/auth/microsoft/login" in js.text and "/api/admin/settings" in js.text
    assert "microsoft_oauth_enabled" in js.text and "microsoft_client_secret" in js.text
    assert "storage_root_effective" in js.text and "storage_legacy_file_count" in js.text
    assert "save-storage-settings" in js.text and "storage_migration_required" in js.text
    css = client.get("/admin/styles.css")
    assert css.status_code == 200
    assert "--accent" in css.text
    assert ".btn-microsoft" in css.text and ".oauth-status" in css.text
    assert ".storage-current" in css.text and "white-space: pre-line" in css.text


def test_oauth_profile_and_unified_form_ui_contract(client):
    html = client.get("/admin/").text
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text

    # 登录页条件渲染：旧本地密码表单 / 登录注册 tab 已从 DOM 清除；生产只有 Microsoft（或未启用提示）；
    # 阶段二补丁：dev 模式保留 Test* 快捷按钮 + 模拟微软验证登录；若已启用 OAuth 也同时显示 Microsoft 按钮
    assert 'id="dev-login-area" class="dev-login-area hidden"' in html
    assert 'id="login-username"' not in html and 'id="login-password"' not in html and 'id="login-submit"' not in html
    assert 'id="login-form"' not in html and 'id="register-form"' not in html and 'id="tab-login"' not in html
    assert 'id="oauth-login-area" class="oauth-area hidden"' in html
    assert 'id="oauth-login-unavailable" class="oauth-unavailable hidden"' in html
    assert "dev-login-only" not in html and "dev-login-only" not in js
    assert "/api/auth/dev-login/options" in js and "devTestLoginEnabled" in js and "data-dev-login" in js
    assert "<strong>${esc(account.label)}</strong>" in js
    assert '<div id="dev-login-buttons" class="dev-login-grid"></div>' in html  # 测试账号按钮由 options 接口动态注入
    assert '$("dev-login-area").classList.toggle("hidden", !dev);' in js
    assert '$("oauth-login-area").classList.toggle("hidden", !oauth);' in js  # dev 不再隐藏已启用的 Microsoft 按钮
    assert 'id="dev-sim-login-form"' in html and 'id="dev-sim-uuid"' in html and 'id="dev-sim-name"' in html
    assert "if (!state.microsoftEnabled) return;" in js
    assert '/api/auth/login' not in js  # 前端不再提交通用用户名 / 密码表单
    assert "仅本地 / 自动化测试" in html

    # 侧边栏账号管理入口 / 个人资料页面 / 显示名与正版徽标
    assert 'id: "profile", label: "账号管理"' in js
    assert 'view === "profile"' in js and 'loadProfile()' in js and '/api/profile' in js
    assert "verified_badge" in js and "verifiedBadge(" in js and "author_bio" in js
    assert "minecraft_uuid" in js and "display_name" in js
    # 不允许通过顶部用户名 / 头像进入账号管理：topbar 没有绑定 click 跳转 profile
    assert 'user-name").addEventListener' not in js and 'user-avatar").addEventListener' not in js

    # 登记模型文本框 / 自定义封面上传按钮 / 文件选择显示
    assert 'id="model-cover" class="visually-hidden"' in html
    assert 'id="model-cover-name" class="file-pick-name">未选择文件' in html
    assert 'id="edit-model-cover-name"' in html
    assert "updateCoverLabel" in js and 'target.id === "model-cover"' in js
    assert ".field textarea { height: auto;" in css
    assert ".file-pick-name" in css and ".file-pick-btn" in css
    assert '.field input[type="search"]' in css
    # 市场搜索区三列布局与单独一行提示，不使用旧 inline-form（旧负边距 panel-lead 会与搜索框重叠）
    assert 'id="market-search-form" class="market-search-form"' in js
    assert "inline-form" not in js[js.index("market-search-form"):js.index("market-search-hint") + 500]
    assert ".market-search-form {" in css and ".market-search-hint {" in css
    assert ".market-search-form input[type=\"search\"]" in css and "height: 46px" in css
    # 作者名可点击 + 公开作者资料页契约
    assert 'class="badge author-link"' in js and 'href="/authors/' in js
    assert "function publicAuthorIdFromPath" in js and "/api/authors/" in js and 'id="public-view-root"' in html
    assert "data-public-model" in js and "showPublicModelDetail" in js and "publicModelCardHtml" in js
    assert ".author-link" in css and ".public-author-bio" in css and ".public-model-card" in css


def test_manual_uuid_author_player_claim_and_avatar_frontend_contract(client):
    html = client.get("/admin/").text
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text
    # 手动 UUID 授权入口明确，不出现任何商业化页面文案 / 表单
    assert "手动填写 Minecraft UUID 授权" in html and 'id="grant-submit"' in html and "手动授权" in html
    for forbidden in ("购买", "支付", "订单", "价格", "抽成", "下单", "checkout", "pricing"):
        assert forbidden.lower() not in html.lower(), forbidden
    # 作者侧栏同时两组菜单；玩家中心 / 作者工作台成员正确
    assert 'group: "玩家中心"' in js and 'group: "作者工作台"' in js
    assert 'id: "my", label: "我的授权"' in js and 'id: "models", label: "我的模型"' in js
    assert 'groups.map((group) => `<div class="nav-label">' in js
    # 领取按钮状态：已领取 disabled；后端 is_authorized 字段驱动
    assert "item.is_authorized" in js and "已领取" in js and 'disabled>${icon("check", 16)}已领取</button>' in js
    assert "item.is_authorized ? '<span class=\"badge is-success\">已领取</span>'" in js
    # 手动授权列表：来源 / 平台账号绑定是 / 否
    assert 'a.source === "self_claim" ? "自助领取" : a.source === "share_link" ? "分享链接领取" : "手动 UUID 授权"' in js
    assert "已绑定平台账号：" in js and "a.is_linked_user" in js
    # 正版头像：代理 URL + 加载失败捕获回退字母
    assert "avatar_url" in js and "function avatarInnerHtml" in js
    assert "data-avatar-img" in js and "data-avatar-wrap" in js and "avatar-letter" in js
    assert 'matches("img[data-avatar-img]")' in js and 'addEventListener("error"' in js
    assert "avatarHtml(u, \"avatar-sm\")" in js and "avatarHtml(a, \"avatar-sm\")" in js
    assert 'avatarInnerHtml(profile.avatar_url' in js and 'avatarInnerHtml(author.avatar_url' in js
    assert ".avatar-img" in css and ".avatar-letter" in css and ".table-user" in css


def test_card_action_groups_wrap_within_cards_and_are_narrow_screen_safe(client):
    css = client.get("/admin/styles.css").text

    def rule(selector: str) -> str:
        start = css.index(f"{selector} {{")
        end = css.index("}", start)
        return css[start:end]

    card_actions = rule(".card-actions")
    assert "flex-wrap: wrap" in card_actions
    assert "gap:" in card_actions and "padding:" in card_actions
    assert "min-width: 0" in card_actions and "max-width: 100%" in card_actions
    table_actions = rule(".table-actions")
    assert "flex-wrap: wrap" in table_actions and "gap:" in table_actions
    request_actions = rule(".request-actions")
    assert "flex-wrap: wrap" in request_actions and "gap:" in request_actions
    assert "flex-wrap: wrap" in rule(".my-card")
    assert "flex-wrap: wrap" in rule(".version-row")
    assert "min(330px, 100%)" in rule(".model-grid")
    assert "min(250px, 100%)" in rule(".market-grid")
    assert "overflow-wrap: anywhere" in rule(".mono-text")
    # 窄屏媒体查询中按钮区域归位到左侧，不依赖 nowrap / 溢出隐藏
    assert ".card-actions { justify-content: flex-start; margin-left: 0; }" in css
    assert ".my-card-actions { width: 100%; justify-content: flex-start; margin-left: 0; }" in css


def test_market_detail_cover_stretches_and_fits_vertical_previews(client):
    css = client.get("/admin/styles.css").text

    def rule(selector: str) -> str:
        start = css.index(f"{selector} {{")
        end = css.index("}", start)
        return css[start:end]

    detail = rule(".market-detail")
    assert "align-items: stretch" in detail
    cover = rule(".market-detail-cover")
    assert "position: relative" in cover and "min-height: 340px" in cover
    image = rule(".market-detail-cover img")
    assert "object-fit: contain" in image
    assert "width: 100%" in image and "height: 100%" in image
    # 窄屏堆叠时图片回到普通文档流，宽度 100%、高度自适应，不裁切也不溢出
    assert ".market-detail-cover { display: block; min-height: 0; height: auto; }" in css
    assert ".market-detail-cover img { position: static; width: 100%; height: auto; max-height: min(70vh, 640px); }" in css


def test_unified_destructive_confirmation_frontend_contract(client):
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text
    assert "function confirmDestructive(options)" in js
    # 统一弹窗结构：对象名称 / ID / 授权数量 / 影响范围 / 名称输入 / 立即确认勾选
    for marker in (
        "对象名称",
        "对象 ID",
        "授权数量",
        "影响范围",
        "destructive-confirm-text",
        "data-confirm-read",
        "data-confirm-immediate",
        "我确认立即删除",
        "进入 7 天待删除，期间可取消",
        "立即执行（软删除 + 立即撤销授权）",
        "7 天缓冲",
    ):
        assert marker in js, marker
    # 所有删除类 handler 必须 await 统一确认，取消（result 为空）立即 return，且 DELETE/POST body 携带 confirmation
    for fn in (
        "handleDeleteModel",
        "handleRevokeAuthorization",
        "handleDeleteUser",
        "handleAdminRevokeAuth",
        "handleAdminRunCleanup",
        "handleRejectAuthor",
        "handleTakedownModel",
    ):
        start = js.index(f"async function {fn}(")
        end = js.index("\n  }\n", start)
        block = js[start:end]
        assert "await confirmDestructive(" in block, fn
        assert "if (!result) return;" in block, fn
        assert "body: result.confirmation" in block or "confirmation: result.confirmation" in block or "body: payload" in block, fn
    assert "await confirmDestructive(" in js[js.index("async function onEditModelSubmit("):js.index("function renderVersionItem(")]
    for marker in (".confirm-facts", ".confirm-impact", ".confirm-check", ".confirm-hint.is-buffer", ".modal-md"):
        assert marker in css, marker


def test_init_database_upgrades_legacy_phase1_sqlite_without_losing_data(workdir):
    from app.database import init_database

    db_path = workdir / "legacy.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    try:
        with engine.begin() as conn:
            # 阶段一旧版 users 表（没有 minecraft_name / minecraft_verified_at）
            conn.execute(
                text(
                    "CREATE TABLE users ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, username VARCHAR(64) NOT NULL UNIQUE, "
                    "password_hash VARCHAR(255) NOT NULL, minecraft_uuid VARCHAR(36), "
                    "role VARCHAR(16) NOT NULL, status VARCHAR(16) NOT NULL, created_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO users (username, password_hash, minecraft_uuid, role, status, created_at) "
                    "VALUES ('legacy_admin', '$2b$04$not.real.hash', NULL, 'admin', 'active', '2026-01-01 00:00:00')"
                )
            )
            # 两条历史手填记录即使 UUID 相同也不阻塞迁移（都未验证）
            for name in ("legacy_a", "legacy_b"):
                conn.execute(
                    text(
                        "INSERT INTO users (username, password_hash, minecraft_uuid, role, status, created_at) "
                        "VALUES (:name, '!oauth!legacy', '123e4567-e89b-12d3-a456-426614174000', 'player', 'active', '2026-01-01 00:00:00')"
                    ),
                    {"name": name},
                )

        init_database(engine)
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"users", "models", "authorizations", "system_settings", "api_keys", "oauth_states", "oauth_login_codes"} <= tables
        columns = {col["name"] for col in inspector.get_columns("users")}
        assert {"minecraft_name", "minecraft_verified_at"} <= columns
        indexes = {idx["name"]: idx for idx in inspector.get_indexes("users")}
        assert "uq_users_verified_minecraft_uuid" not in indexes
        assert "uq_users_minecraft_uuid_active" in indexes and indexes["uq_users_minecraft_uuid_active"]["unique"]
        with engine.begin() as conn:
            index_sql = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='index' AND name='uq_users_minecraft_uuid_active'")
            ).scalar_one()
            assert "WHERE deleted_at IS NULL" in index_sql
            rows = conn.execute(
                text("SELECT username, minecraft_uuid, minecraft_verified_at, minecraft_name FROM users ORDER BY id")
            ).all()
        assert [r.username for r in rows] == ["legacy_admin", "legacy_a", "legacy_b"]
        assert all(r.minecraft_verified_at is None and r.minecraft_name is None for r in rows)
        # 两条未验证历史记录仍保留账号，但只允许较早的 legacy_a 持有 UUID；legacy_b 释放占用。
        assert rows[0].minecraft_uuid is None
        assert rows[1].minecraft_uuid == "123e4567-e89b-12d3-a456-426614174000"
        assert rows[2].minecraft_uuid is None
        # 迁移可重复执行
        init_database(engine)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 3
    finally:
        engine.dispose()
