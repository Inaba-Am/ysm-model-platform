"""FastAPI 应用入口：uvicorn app.main:app --reload"""

from __future__ import annotations

import logging
import os
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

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
    microsoft_oauth,
    models,
    notifications,
    profile,
    public_authors,
    server,
    users,
)
from .security import make_dummy_hash
from .services.settings_service import ensure_default_settings
from .services.storage_config import StorageConfigError, ensure_storage_layout, get_storage_config
from .services.lifecycle import run_cleanup
from .services.test_accounts import seed_test_accounts

logger = logging.getLogger("app")

STATIC_DIR = Path(__file__).resolve().parent / "static"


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
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    if settings.using_default_secret:
        logger.warning("SECRET_KEY 未在 backend/.env 或环境变量中固定，已为本次进程生成临时随机密钥；重启后旧令牌会失效，生产部署前必须设置并妥善保存随机 SECRET_KEY")
    init_database(app.state.engine)
    storage_display = "<unavailable>"
    with app.state.session_factory() as db:
        ensure_default_settings(db)
        if settings.seed_test_accounts:
            seeded = seed_test_accounts(db, settings)
            logger.warning(
                "SEED_TEST_ACCOUNTS is enabled: test accounts seeded (created=%s). "
                "Do not enable this in production; change those passwords or remove the accounts.",
                ",".join(seeded["created"]) or "none",
            )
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
        "YES backend %s ready | db=%s | storage_root=%s",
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


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or load_settings()
    app = FastAPI(
        title="YES 模型授权与分发平台",
        description=(
            "Minecraft 1.20.1 Forge + YSM 生态的模型授权与分发平台 —— 账号授权、模型市场、客户端与 Forge 服务端兼容。"
        ),
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = settings
    engine = build_engine(settings)
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    # 测试可注入 httpx.MockTransport；生产为 None，走真实 HTTPS
    app.state.microsoft_http_transport = None
    # 正版头像代理缓存 / 测试可注入 httpx transport（不用于 OAuth）
    app.state.avatar_http_transport = None
    app.state.avatar_cache = {}

    app.include_router(auth.router)
    app.include_router(client_tokens.router)
    app.include_router(client.router)
    app.include_router(dev_test.auth_router)
    app.include_router(dev_test.admin_router)
    app.include_router(avatars.router)
    app.include_router(microsoft_oauth.router)
    app.include_router(profile.router)
    app.include_router(public_authors.router)
    app.include_router(models.router)
    app.include_router(server.router)
    app.include_router(market.router)
    app.include_router(notifications.router)
    app.include_router(users.router)
    app.include_router(admin.router)

    @app.get("/api/health", tags=["运维"], summary="健康检查")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "yes-platform-backend", "version": __version__}

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/admin/")

    @app.get("/authors/{author_id:int}", include_in_schema=False)
    def public_author_page(author_id: int) -> FileResponse:
        """公开作者资料页复用同一前端 SPA；数据由 GET /api/authors/{id} 提供。"""

        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/admin", StaticFiles(directory=STATIC_DIR, html=True), name="admin")
    return app


app = create_app()
