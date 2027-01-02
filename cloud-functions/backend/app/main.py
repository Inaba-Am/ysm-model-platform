"""FastAPI 应用装配（本地：uvicorn app.main:app；EdgeOne：cloud-functions 入口）。"""

from __future__ import annotations

import logging
import os
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import __version__
from .config import Settings, load_settings
from .database import build_engine, build_session_factory, init_database
from .routers import (
    admin,
    auth,
    avatars,
    client,
    client_tokens,
    dev_test,
    market,
    mod_downloads,
    microsoft_oauth,
    models,
    my_authorizations,
    notifications,
    profile,
    public_authors,
    server,
    share_links,
    users,
)
from .security import make_dummy_hash
from .services.accounts import promote_bootstrap_admin
from .services.settings_service import ensure_default_settings
from .services.storage_config import StorageConfigError, ensure_storage_layout, get_storage_config
from .services.lifecycle import run_cleanup
from .services.test_accounts import seed_test_accounts

logger = logging.getLogger("app")

STATIC_DIR = Path(__file__).resolve().parent / "static"
APP_TITLE = "YSM 模型授权与分发平台"
APP_DESCRIPTION = (
    "YSM PLATFORM — Minecraft 1.20.1 Forge + YSM 生态的模型授权与分发平台：账号授权、模型市场、客户端与 Forge 服务端兼容。"
)
APP_VERSION = __version__


def _cleanup_once(app: FastAPI) -> None:
    with app.state.session_factory() as db:
        try:
            run_cleanup(db, app.state.settings)
        except Exception:  # pragma: no cover - 后台任务不能拖垮主服务
            logger.exception("scheduled lifecycle cleanup failed")


async def _cleanup_loop(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    try:
        while True:
            await asyncio.sleep(max(1.0, float(settings.cleanup_interval_seconds)))
            await asyncio.to_thread(_cleanup_once, app)
    except asyncio.CancelledError:  # pragma: no cover - 正常关闭路径
        return


def configure_logging() -> None:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    if settings.using_default_secret:
        logger.warning("SECRET_KEY 未在 backend/.env 或环境变量中固定，已为本次进程生成临时随机密钥；重启后旧令牌会失效，生产部署前必须设置并妥善保存随机 SECRET_KEY")
    if settings.r2_partial:
        raise RuntimeError(
            "R2 存储配置不完整：需同时设置 R2_ENDPOINT、R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY、R2_BUCKET"
        )
    if settings.is_sqlite:
        # 本地开发 / 测试：SQLite 自动建表与就地升级（保持原有开箱即用体验）。
        init_database(app.state.engine)
    else:
        # 线上 Neon：表结构由迁移脚本通过 DATABASE_URL_UNPOOLED（direct）执行，应用不通过 pooled 连接做 DDL。
        with app.state.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    storage_display = "<unavailable>"
    with app.state.session_factory() as db:
        ensure_default_settings(db)
        bootstrap_uuid = (settings.bootstrap_admin_minecraft_uuid or "").strip()
        if bootstrap_uuid:
            # 启动自愈：对已存在且 active 的已验证正版 UUID 账号提升为管理员（不创建新账号、不恢复禁用账号）。
            boot_user, promoted = promote_bootstrap_admin(db, bootstrap_uuid, active_only=True)
            if promoted and boot_user is not None:
                db.commit()
                logger.info(
                    "bootstrap admin promoted existing active account at startup user_id=%s username=%s",
                    boot_user.id,
                    boot_user.username,
                )
        if settings.seed_test_accounts:
            seeded = seed_test_accounts(db, settings)
            logger.warning(
                "SEED_TEST_ACCOUNTS is enabled: test accounts seeded (created=%s). "
                "Do not enable this in production; change those passwords or remove the accounts.",
                ",".join(seeded["created"]) or "none",
            )
        if settings.r2_enabled:
            # 线上不依赖本地磁盘：R2 模式不创建 / 不探测本地 storage_root 目录。
            storage_display = f"r2://{settings.r2_bucket.strip()}"
        else:
            try:
                storage_config = get_storage_config(db, settings)
                ensure_storage_layout(storage_config.effective_root)
                storage_display = str(storage_config.effective_root)
            except StorageConfigError as exc:
                # 配置损坏不应阻止服务启动，否则管理员无法登录后台修复；上传时会被明确拒绝
                storage_display = f"<invalid: {exc}>"
                logger.error("Storage root is invalid or unavailable: %s", exc)
    app.state.dummy_hash = make_dummy_hash(settings.bcrypt_rounds)
    logger.info(
        "YSM PLATFORM backend %s ready | db=%s | storage_root=%s",
        __version__,
        "sqlite" if settings.is_sqlite else "postgresql",
        storage_display,
    )
    cleanup_task = None
    if settings.cleanup_background_enabled:
        cleanup_task = asyncio.create_task(_cleanup_loop(app))
    try:
        yield
    finally:
        if cleanup_task is not None:
            cleanup_task.cancel()
            try:
                await cleanup_task
            except asyncio.CancelledError:
                pass
        app.state.engine.dispose()


def configure_app(application: FastAPI, settings: Settings | None = None) -> FastAPI:
    """为已构造的 FastAPI 实例装配配置、状态、路由与静态资源。

    本地 create_app 与 EdgeOne 云函数入口共用本函数；入口文件本身必须是平台可识别的
    FastAPI 实例定义，因此单独保留在 cloud-functions 入口中。
    """

    configure_logging()
    settings = settings or load_settings()
    application.state.settings = settings
    engine = build_engine(settings)
    application.state.engine = engine
    application.state.session_factory = build_session_factory(engine)
    # 测试可注入 httpx.MockTransport；生产为 None，走真实 HTTPS
    application.state.microsoft_http_transport = None
    application.state.github_http_transport = None
    # 正版头像代理缓存 / 测试可注入 httpx transport（不用于 OAuth）
    application.state.avatar_http_transport = None
    application.state.avatar_cache = {}
    if settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "X-Minecraft-UUID",
                "X-API-Key",
                "Accept",
                "Origin",
            ],
            expose_headers=["X-Content-SHA256", "Content-Disposition"],
        )

    application.include_router(auth.router)
    application.include_router(client_tokens.router)
    application.include_router(client.router)
    application.include_router(dev_test.auth_router)
    application.include_router(dev_test.admin_router)
    application.include_router(avatars.router)
    application.include_router(microsoft_oauth.router)
    application.include_router(profile.router)
    application.include_router(my_authorizations.router)
    application.include_router(public_authors.router)
    application.include_router(models.router)
    application.include_router(share_links.router)
    application.include_router(mod_downloads.router)
    application.include_router(server.router)
    application.include_router(market.router)
    application.include_router(notifications.router)
    application.include_router(users.router)
    application.include_router(admin.router)

    @application.get("/api/health", tags=["运维"], summary="健康检查")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "ysm-platform-backend", "version": __version__}

    @application.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/admin/")

    @application.get("/authors/{author_id:int}", include_in_schema=False)
    def public_author_page(author_id: int) -> FileResponse:
        """公开作者资料页复用同一前端 SPA；数据由 GET /api/authors/{id} 提供。"""

        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/claim/{token}", include_in_schema=False)
    @application.get("/claim/{token}/", include_in_schema=False)
    def share_claim_page(token: str) -> FileResponse:
        """分享 / 自动授权领取落地页复用同一 SPA；实际领取只由登录后的 POST /api/claim/{token} 执行。"""

        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/admin", include_in_schema=False)
    def admin_trailing_slash() -> RedirectResponse:
        """显式用相对地址补尾斜杠，避免反向代理 / 云函数环境下 StaticFiles 生成错误的绝对跳转。"""

        return RedirectResponse(url="/admin/")

    application.mount("/admin", StaticFiles(directory=STATIC_DIR, html=True), name="admin")
    return application


def create_app(settings: Settings | None = None) -> FastAPI:
    """本地 / 测试工厂：自己创建 FastAPI 实例（不是云函数扫描入口）。"""

    application = FastAPI(
        title=APP_TITLE,
        description=APP_DESCRIPTION,
        version=APP_VERSION,
        lifespan=app_lifespan,
    )
    return configure_app(application, settings=settings)


app = create_app()
