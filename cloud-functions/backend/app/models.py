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
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


ROLES = ("player", "author", "admin")
STATUSES = ("active", "pending", "disabled", "deleted")
SOURCE_TYPES = ("url", "upload")
MODEL_STATUSES = ("active", "taken_down", "pending_delete", "deleted", "purged")
AUTHORIZATION_STATUSES = ("active", "pending_revoke", "revoked")
CLIENT_TOKEN_STATUSES = ("active", "revoked")
DEFAULT_MODEL_VERSION = "未标注"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # UUID 唯一约束只对未软删除的账号生效：软删除账号保留墓碑行与历史 UUID，但不占用 UUID。
        # 历史未验证手填 UUID 账号在 OAuth 验证接管或迁移时会释放 UUID（见 services/accounts.py）。
        Index(
            "uq_users_minecraft_uuid_active",
            "minecraft_uuid",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_users_display_name_active",
            "display_name",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        # SQLite 永久删除账号后不复用已删除的 users.id（避免旧 JWT 的 sub 命中新账号；
        # PostgreSQL 的序列本身不复用已删除 id）。不影响 PostgreSQL 建表。
        {"sqlite_autoincrement": True},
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
    # 管理员软删除账号：行保留用于审计与已发生通知，但登录与令牌校验均拒绝
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 平台展示昵称：默认取 OAuth 返回的 minecraft_name；用户可在账号管理修改（唯一、保留词/非法字符校验）
    display_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # 作者自我介绍；仅作者 / 管理员可编辑，普通玩家为 NULL
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)

    models: Mapped[list["Model"]] = relationship(back_populates="author")

    @property
    def minecraft_verified(self) -> bool:
        return self.minecraft_verified_at is not None

    @property
    def minecraft_uuid_suffix(self) -> str | None:
        if not self.minecraft_verified or not self.minecraft_uuid:
            return None
        return self.minecraft_uuid.replace("-", "")[-6:]

    @property
    def verified_badge(self) -> str | None:
        """正版验证标识：Minecraft 正版名 + UUID 后 6 位，不随 display_name 修改。"""

        if not self.minecraft_verified or not self.minecraft_uuid:
            return None
        return f"{self.minecraft_name or self.username} · {self.minecraft_uuid_suffix}"

    @property
    def avatar_url(self) -> str | None:
        """Minecraft 正版头像代理地址；只有已验证 UUID 的账号才有（不泄露完整 UUID）。"""

        if self.deleted_at is not None or not self.minecraft_verified or not self.minecraft_uuid:
            return None
        return f"/api/avatars/{self.id}"


@event.listens_for(User, "before_insert")
def _ensure_user_display_name(_mapper, _connection, target: User) -> None:
    if not target.display_name:
        target.display_name = target.minecraft_name or target.username


class Model(Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    download_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 上传文件在 upload_dir 下的相对文件名；外链模型为 NULL
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 普通（非唯一）索引仅用于查重提示；允许不同作者各自登记相同内容并独立存储
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[str] = mapped_column(String(64), nullable=False, default=DEFAULT_MODEL_VERSION)
    # 作品原作者（可选公开展示文本；与平台上传账号 author_id 相互独立）
    model_creator: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # 模型出处 / 分类（可选公开展示文本，用于公开市场分类筛选）
    model_source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    # 封面：相对 storage_root 的 covers/<随机id>.<安全扩展名>；无封面为 NULL
    cover_image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 软删除生命周期：active → (taken_down) / pending_delete → deleted → purged
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    delete_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    delete_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    author: Mapped[User] = relationship(back_populates="models")
    authorizations: Mapped[list["Authorization"]] = relationship(
        back_populates="model",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    versions: Mapped[list["ModelVersion"]] = relationship(
        back_populates="model",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ModelVersion.id",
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
    # 授权来源：manual_uuid（作者 / 管理员手动填写 UUID）或 self_claim（已验证玩家公开市场自助领取）
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual_uuid", server_default="manual_uuid"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    # 软撤销：active → pending_revoke（7 天缓冲，可取消）→ revoked → purged
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    revoke_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    model: Mapped[Model] = relationship(back_populates="authorizations")

    @property
    def is_linked_user(self) -> bool:
        """是否已绑定平台账号（仅前端显示是 / 否；不强制 UUID 对应的玩家注册）。"""

        return self.user_id is not None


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


class ClientToken(Base):
    """独立客户端令牌（Forge 客户端模组专用）：只存 SHA-256 哈希，不存明文。

    令牌在生成时绑定账号当时的已验证 minecraft_uuid；客户端每次请求必须同时携带
    X-Minecraft-UUID，且必须与令牌绑定的 minecraft_uuid 一致。网页登录 JWT 不是客户端令牌。
    """

    __tablename__ = "client_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 生成令牌时绑定该账号已验证的 Minecraft UUID（规范化小写 36 位）
    minecraft_uuid: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False, default="客户端令牌")
    # 明文只在生成 / 重新生成响应里返回一次；数据库仅保存 SHA-256 哈希与前缀
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    @property
    def is_active(self) -> bool:
        return self.status == "active" and self.revoked_at is None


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
    # 仅允许站内安全路径（如 /claim/<token>），登录成功后返回；空 = 默认 /admin/
    return_to: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)


class OAuthLoginCode(Base):
    """OAuth 回调完成后签发的一次性短期兑换码；浏览器只拿它换取应用自己的 JWT。"""

    __tablename__ = "oauth_login_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)


class ModelVersion(Base):
    """模型每次内容更新的永久版本快照；旧版本文件按保留策略清理，记录永不删除。"""

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[str] = mapped_column(String(64), nullable=False, default=DEFAULT_MODEL_VERSION)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    download_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cover_image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    # 仅对上传版本有意义：旧文件已被保留策略清理的时间
    file_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    model: Mapped[Model] = relationship(back_populates="versions")


class Notification(Base):
    """站内通知：取消授权、模型删除、7 天缓冲开始/到期等事件。"""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # 预授权尚未关联账号时按 UUID 投递；OAuth 验证账号后可见
    player_uuid: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    authorization_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ModelShareLink(Base):
    """模型分享 / 自动授权领取链接（每个模型当前一条未撤销记录，历史记录保留用于审计）。"""

    __tablename__ = "model_share_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    token_cipher: Mapped[str] = mapped_column(Text, nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    claim_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 分享链接有效期：NULL 表示永久有效；超过 expires_at 后不可再领取
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 分享链接最大领取人数：NULL 或 0 表示不限制
    max_claims: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
