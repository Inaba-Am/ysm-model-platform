"""SQLAlchemy 2.0 引擎与会话工厂。SQLite 与 PostgreSQL 共用同一套 ORM 模型。"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import Settings


class Base(DeclarativeBase):
    pass


def _sqlite_path(database_url: str) -> Path | None:
    """从 sqlite:///a/b.db 之类的 URL 中取出文件路径；内存库返回 None。"""

    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return None
    raw = database_url[len(prefix):]
    if not raw or raw.startswith(":memory:"):
        return None
    return Path(raw)


def build_engine(settings: Settings) -> Engine:
    if settings.is_sqlite:
        db_file = _sqlite_path(settings.database_url)
        if db_file is not None:
            db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):  # pragma: no cover - 驱动回调
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    # PostgreSQL（生产）：URL 形如 postgresql+psycopg://...
    return create_engine(settings.database_url, pool_pre_ping=True, future=True)


def build_session_factory(engine: Engine):
    return sessionmaker(bind=engine, autoflush=True, expire_on_commit=False, future=True)


def init_database(engine: Engine) -> None:
    """建表，并就地升级阶段一旧库（为 users 增加正版验证字段与部分唯一索引）。

    不依赖删除数据库：已有账号、模型、授权全部保留；旧账号的
    minecraft_verified_at 保持 NULL，不会被当作已验证玩家。
    """

    from . import models as _models  # noqa: F401 - 确保所有 ORM 表已注册到 Base.metadata

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    if "users" in existing_tables:
        columns = {col["name"] for col in inspector.get_columns("users")}
        dialect = engine.dialect.name
        timestamp_type = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"
        with engine.begin() as conn:
            if "minecraft_name" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN minecraft_name VARCHAR(64)"))
            if "minecraft_verified_at" not in columns:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN minecraft_verified_at {timestamp_type}"))

    Base.metadata.create_all(bind=engine)

    if engine.dialect.name in {"sqlite", "postgresql"}:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_verified_minecraft_uuid "
                    "ON users (minecraft_uuid) WHERE minecraft_verified_at IS NOT NULL"
                )
            )
