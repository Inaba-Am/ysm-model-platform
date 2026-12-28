"""ORM 表模型 —— 最小字段遵循规格第 3 节，SQLite / PostgreSQL 通用。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


ROLES = ("player", "author", "admin")
STATUSES = ("active", "pending")
SOURCE_TYPES = ("url", "upload")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # 只有通过微软 OAuth 验证的账号才参与唯一约束；历史手填 UUID 的账号 verified_at 为空，不冲突
        Index(
            "uq_users_verified_minecraft_uuid",
            "minecraft_uuid",
            unique=True,
            sqlite_where=text("minecraft_verified_at IS NOT NULL"),
            postgresql_where=text("minecraft_verified_at IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    minecraft_uuid: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    # OAuth 验证通过后由 Minecraft Services profile 返回的正版玩家名（保留原始大小写）
    minecraft_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 仅当通过 Microsoft → Xbox Live → XSTS → Minecraft Services 验证后才写入时间戳
    minecraft_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="player")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    models: Mapped[list["Model"]] = relationship(back_populates="author")

    @property
    def minecraft_verified(self) -> bool:
        return self.minecraft_verified_at is not None


class Model(Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    download_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 上传文件在 upload_dir 下的相对文件名；外链模型为 NULL
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    author: Mapped[User] = relationship(back_populates="models")
    authorizations: Mapped[list["Authorization"]] = relationship(
        back_populates="model",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Authorization(Base):
    __tablename__ = "authorizations"
    __table_args__ = (
        UniqueConstraint("model_id", "player_uuid", name="uq_authorization_model_player"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"), index=True, nullable=False)
    player_uuid: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    model: Mapped[Model] = relationship(back_populates="authorizations")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class OAuthState(Base):
    """一次性的 OAuth 授权请求：只保存 state 的 SHA-256，不保存 state 原文。"""

    __tablename__ = "oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    code_verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="player")
    # 记录发起授权时使用的配置快照，回调换取令牌时必须与授权请求逐项一致
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(String(2048), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)


class OAuthLoginCode(Base):
    """OAuth 回调完成后签发的一次性短期兑换码；浏览器只拿它换取应用自己的 JWT。"""

    __tablename__ = "oauth_login_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
