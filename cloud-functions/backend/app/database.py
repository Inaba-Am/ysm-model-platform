"""SQLAlchemy 2.0 引擎与会话工厂。SQLite 与 PostgreSQL 共用同一套 ORM 模型。"""

from __future__ import annotations

from pathlib import Path
from collections import defaultdict

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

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


def build_engine(settings: Settings, *, migration: bool = False) -> Engine:
    database_url = settings.migration_database_url if migration else settings.sqlalchemy_database_url
    if database_url.startswith("sqlite"):
        db_file = _sqlite_path(database_url)
        if db_file is not None:
            db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):  # pragma: no cover - 驱动回调
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    # PostgreSQL / Neon（生产）：统一由 psycopg 3 同步驱动连接；连接串已在 config 中规范化。
    # 线上 pooled 连接串用于应用运行时，连接池保持很小以适配 Serverless 多实例；
    # 迁移 CLI 使用 DATABASE_URL_UNPOOLED 且 NullPool（一次性连接，结束即释放）。
    connect_args = {
        "connect_timeout": max(1, int(settings.database_connect_timeout_seconds)),
        "application_name": "yes-platform",
    }
    if migration:
        return create_engine(
            database_url,
            poolclass=NullPool,
            connect_args=connect_args,
            future=True,
        )
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=max(1, int(settings.database_pool_size)),
        max_overflow=max(0, int(settings.database_max_overflow)),
        pool_recycle=max(30, int(settings.database_pool_recycle_seconds)),
        pool_timeout=max(1, int(settings.database_pool_timeout_seconds)),
        connect_args=connect_args,
        future=True,
    )


def build_session_factory(engine: Engine):
    return sessionmaker(bind=engine, autoflush=True, expire_on_commit=False, future=True)


def init_database(engine: Engine) -> None:
    """建表，并就地升级旧库（阶段一 OAuth / 存储 → 阶段一增量：市场 / 版本 / 通知）。

    不依赖删除数据库：已有账号、模型、授权全部保留；旧账号的
    minecraft_verified_at 保持 NULL，不会被当作已验证玩家。本函数可重复执行。
    """

    from . import models as _models  # noqa: F401 - 确保所有 ORM 表已注册到 Base.metadata

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    dialect = engine.dialect.name
    timestamp_type = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"
    boolean_default = "FALSE" if dialect == "postgresql" else "0"

    columns_by_table: dict[str, set[str]] = {}
    for table_name in ("users", "models", "authorizations"):
        if table_name in existing_tables:
            columns_by_table[table_name] = {col["name"] for col in inspector.get_columns(table_name)}

    with engine.begin() as conn:
        if "users" in columns_by_table:
            columns = columns_by_table["users"]
            if "minecraft_name" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN minecraft_name VARCHAR(64)"))
            if "minecraft_verified_at" not in columns:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN minecraft_verified_at {timestamp_type}"))
            if "deleted_at" not in columns:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN deleted_at {timestamp_type}"))
            if "display_name" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN display_name VARCHAR(64)"))
            if "bio" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN bio TEXT"))
            conn.execute(
                text(
                    "UPDATE users SET display_name = COALESCE(NULLIF(TRIM(minecraft_name), ''), username) "
                    "WHERE display_name IS NULL OR TRIM(display_name) = ''"
                )
            )
            # 老库可能有多账号同名（例如同一 minecraft_name）；创建唯一索引前给活跃账号追加 id 后缀消歧
            used_display_names: set[str] = set()
            rows = conn.execute(
                text("SELECT id, display_name FROM users WHERE deleted_at IS NULL ORDER BY id")
            ).all()
            for user_id, raw_display_name in rows:
                candidate = (raw_display_name or "").strip() or f"user_{user_id}"
                folded = candidate.casefold()
                if folded in used_display_names:
                    tail = f"_{user_id}"
                    candidate = candidate[: 64 - len(tail)] + tail
                    while candidate.casefold() in used_display_names:
                        candidate = candidate[:60] + f"_{user_id}_{len(used_display_names)}"
                    conn.execute(
                        text("UPDATE users SET display_name = :name WHERE id = :id"),
                        {"name": candidate, "id": user_id},
                    )
                used_display_names.add(candidate.casefold())

        if "models" in columns_by_table:
            columns = columns_by_table["models"]
            additions = {
                "updated_at": timestamp_type,
                "description": "TEXT",
                "version": "VARCHAR(64)",
                "model_creator": "VARCHAR(100)",
                "model_source": "VARCHAR(100)",
                "is_public": "BOOLEAN",
                "cover_image_path": "TEXT",
                "status": "VARCHAR(16)",
                "delete_after": timestamp_type,
                "deleted_at": timestamp_type,
                "purge_after": timestamp_type,
                "purged_at": timestamp_type,
                "deleted_by_id": "INTEGER",
                "delete_reason": "VARCHAR(255)",
            }
            for name, column_type in additions.items():
                if name not in columns:
                    conn.execute(text(f"ALTER TABLE models ADD COLUMN {name} {column_type}"))
            conn.execute(text("UPDATE models SET updated_at = created_at WHERE updated_at IS NULL"))
            conn.execute(text("UPDATE models SET description = '' WHERE description IS NULL"))
            conn.execute(text("UPDATE models SET version = '未标注' WHERE version IS NULL OR TRIM(version) = ''"))
            conn.execute(text(f"UPDATE models SET is_public = {boolean_default} WHERE is_public IS NULL"))
            conn.execute(text("UPDATE models SET status = 'active' WHERE status IS NULL OR status = ''"))

        if "authorizations" in columns_by_table:
            columns = columns_by_table["authorizations"]
            additions = {
                "status": "VARCHAR(16)",
                "revoke_after": timestamp_type,
                "revoked_at": timestamp_type,
                "purge_after": timestamp_type,
                "purged_at": timestamp_type,
                "revoked_by_id": "INTEGER",
                "source": "VARCHAR(16)",
            }
            for name, column_type in additions.items():
                if name not in columns:
                    conn.execute(text(f"ALTER TABLE authorizations ADD COLUMN {name} {column_type}"))
            conn.execute(
                text("UPDATE authorizations SET status = 'active' WHERE status IS NULL OR status = ''")
            )
            conn.execute(
                text(
                    "UPDATE authorizations SET source = 'manual_uuid' "
                    "WHERE source IS NULL OR TRIM(source) = ''"
                )
            )
        if "oauth_states" in existing_tables:
            oauth_columns = {col["name"] for col in inspector.get_columns("oauth_states")}
            if "return_to" not in oauth_columns:
                conn.execute(text("ALTER TABLE oauth_states ADD COLUMN return_to VARCHAR(255)"))
        if "model_share_links" in existing_tables:
            share_columns = {col["name"] for col in inspector.get_columns("model_share_links")}
            if "expires_at" not in share_columns:
                conn.execute(
                    text(f"ALTER TABLE model_share_links ADD COLUMN expires_at {timestamp_type}")
                )
            if "max_claims" not in share_columns:
                conn.execute(text("ALTER TABLE model_share_links ADD COLUMN max_claims INTEGER"))

    Base.metadata.create_all(bind=engine)

    if engine.dialect.name in {"sqlite", "postgresql"}:
        with engine.begin() as conn:
            # 旧约束只对已验证账号唯一（且包含已软删除的墓碑行）；移除它，
            # 改为仅约束未软删除账号的 UUID 部分唯一索引。
            conn.execute(text("DROP INDEX IF EXISTS uq_users_verified_minecraft_uuid"))
            # 旧约束允许未验证手填账号与已验证账号 / 其他未验证账号共用 UUID。
            # 创建新唯一索引前消歧：优先保留已验证、其次 active、再按 id 较小者；其余账号释放 UUID，不删除账号。
            active_uuid_rows = conn.execute(
                text(
                    "SELECT id, minecraft_uuid, minecraft_verified_at, status FROM users "
                    "WHERE minecraft_uuid IS NOT NULL AND deleted_at IS NULL ORDER BY id"
                )
            ).all()
            by_uuid: dict[str, list] = defaultdict(list)
            for row in active_uuid_rows:
                by_uuid[row.minecraft_uuid].append(row)
            for _uuid_value, group in by_uuid.items():
                if len(group) <= 1:
                    continue
                keeper = sorted(
                    group,
                    key=lambda row: (
                        0 if row.minecraft_verified_at is not None else 1,
                        0 if row.status == "active" else 1,
                        row.id,
                    ),
                )[0]
                for row in group:
                    if row.id == keeper.id:
                        continue
                    conn.execute(
                        text(
                            "UPDATE users SET minecraft_uuid = NULL, "
                            "minecraft_verified_at = CASE WHEN minecraft_verified_at IS NOT NULL "
                            "THEN NULL ELSE minecraft_verified_at END WHERE id = :id"
                        ),
                        {"id": row.id},
                    )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_minecraft_uuid_active "
                    "ON users (minecraft_uuid) WHERE deleted_at IS NULL"
                )
            )
            # 旧表上的新增列不会由 create_all 自动补索引，显式幂等创建
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_models_status ON models (status)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_models_is_public ON models (is_public)"))
            # 同 SHA-256 查重只使用普通非唯一索引；不创建任何 sha256 全局唯一约束/索引
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_models_sha256_hash ON models (sha256_hash)"))
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_authorizations_status ON authorizations (status)")
            )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_display_name_active "
                    "ON users (display_name) WHERE deleted_at IS NULL"
                )
            )
            # 为已有模型补一条当前版本快照（已有 version 行的模型跳过）
            conn.execute(
                text(
                    "INSERT INTO model_versions (model_id, name, description, version, source_type, "
                    "download_url, local_path, sha256_hash, file_size, is_public, cover_image_path, "
                    "is_current, file_deleted_at, created_at) "
                    "SELECT m.id, m.name, COALESCE(m.description, ''), COALESCE(m.version, '未标注'), "
                    "m.source_type, m.download_url, m.local_path, m.sha256_hash, m.file_size, "
                    "m.is_public, m.cover_image_path, TRUE, NULL, m.created_at "
                    "FROM models m WHERE NOT EXISTS ("
                    "SELECT 1 FROM model_versions v WHERE v.model_id = m.id"
                    ")"
                )
            )
