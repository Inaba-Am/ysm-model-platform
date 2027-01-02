"""应用配置。所有配置项都可经环境变量或 backend/.env 覆盖。"""

from __future__ import annotations

import re
import secrets
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = f"sqlite:///{(BACKEND_DIR / 'data' / 'yes.db').as_posix()}"
_POSTGRES_SCHEME_RE = re.compile(r"^postgres(?:ql)?(?:\+[A-Za-z0-9_]+)?://")


def normalize_database_url(raw: str | None) -> str:
    """把部署环境常见的数据库连接串规范为 SQLAlchemy 同步驱动 URL。

    - 未配置 / 空字符串：回退本地 SQLite 默认路径（backend/data/yes.db）。
    - ``postgres://``、``postgresql://``、``postgresql+asyncpg://`` 等统一转换为
      ``postgresql+psycopg://``（本项目使用 SQLAlchemy 同步引擎 + psycopg 3；Neon pooled
      与 direct 连接串都适用，查询参数与账号密码原样保留）。
    - 相对路径 SQLite URL 锚定到 backend 目录，保证从仓库根目录执行 ``uvicorn main:app``
      与在 backend 目录内启动指向同一个本地数据库文件。
    """

    text = (raw or "").strip()
    if not text:
        return DEFAULT_DATABASE_URL
    if _POSTGRES_SCHEME_RE.match(text):
        return _POSTGRES_SCHEME_RE.sub("postgresql+psycopg://", text, count=1)
    if text.startswith("sqlite:///"):
        remainder = text[len("sqlite:///"):]
        if remainder and not remainder.startswith(":memory:"):
            path_part, sep, query = remainder.partition("?")
            if path_part and not re.match(r"^(?:[A-Za-z]:[\\/]|/|\\\\)", path_part):
                absolute = (BACKEND_DIR / path_part).resolve().as_posix()
                return f"sqlite:///{absolute}{sep}{query}"
    return text

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "YSM 模型授权与分发平台"

    # --- 数据库 ---
    # 开发默认 SQLite；生产示例：postgresql+psycopg://user:pass@host:5432/yes
    database_url: str = DEFAULT_DATABASE_URL
    # 仅迁移脚本 / CLI 使用：Neon 控制台里的 Direct（非 pooled / 无 -pooler）连接串。
    # 未设置时迁移回退到 DATABASE_URL。
    database_url_unpooled: str = ""
    # PostgreSQL / Neon 连接池：Serverless 实例使用小池、预检与定期回收；本地 SQLite 不使用。
    database_pool_size: int = 2
    database_max_overflow: int = 3
    database_pool_recycle_seconds: int = 300
    database_pool_timeout_seconds: int = 10
    database_connect_timeout_seconds: int = 10

    # --- 认证 ---
    # 不提供任何硬编码默认密钥：未配置时为当前进程生成随机临时密钥（重启后旧 JWT 失效）
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    access_token_expire_days: int = 7
    bcrypt_rounds: int = 12

    # --- 模型文件 ---
    upload_dir: Path = BACKEND_DIR / "data" / "uploads"
    # 旧版上传目录（upload_dir）仅作历史 local_path 的兼容读取来源；
    # 新上传统一写入 DB 配置 storage_root 下的 models/。
    # storage_root 为相对路径时锚定此目录（默认 backend/）。
    storage_base_dir: Path = BACKEND_DIR
    # 阶段一增量：模型文件默认最大 20MB（后台可配置）；外链自动哈希也使用该上限
    max_upload_bytes: int = 20 * 1024 * 1024
    # 封面图片默认最大 5MB（后台可配置）
    max_cover_upload_bytes: int = 5 * 1024 * 1024
    # 每玩家最大有效授权数（默认 10；0 表示不限制）；后台 system_settings 可覆盖
    max_authorizations_per_player: int = Field(default=10, ge=0, le=1_000_000)
    remote_hash_enabled: bool = True
    remote_hash_timeout_seconds: float = 30.0
    # 到期软删除 / 旧版本清理的后台任务间隔；测试可关闭或改小
    cleanup_interval_seconds: float = 300.0
    cleanup_background_enabled: bool = True
    # 仅本地 / 测试：启动时创建固定密码的测试账号（admin / test_author / test_player）。
    # 默认关闭；生产部署必须保持 false，或自行修改密码 / 删除这些账号。
    seed_test_accounts: bool = False
    # 仅本地 / 开发 / 测试：启用 TestAdmin / TestAuthor / TestUser 开发测试登录与本地密码登录。
    # 默认 false（生产只显示 Microsoft OAuth）；生产禁止开启。
    dev_test_login_enabled: bool = False
    # 该正版 UUID 首次通过 Microsoft OAuth 登录后自动成为管理员（管理员初始化）。
    bootstrap_admin_minecraft_uuid: str = ""
    # --- Minecraft 正版头像（仅使用已验证 minecraft_uuid；不请求微软头像）---
    # 模板占位符 {uuid} 会替换为规范化的 36 位 UUID；后端 /api/avatars/{user_id} 代理拉取并短时缓存
    avatar_primary_url_template: str = "https://minotar.net/helm/{uuid}/64.png"
    avatar_fallback_url_template: str = "https://crafatar.com/avatars/{uuid}?size=64&overlay"
    avatar_cache_ttl_seconds: int = 21600
    # 服务不可用时失败结果也缓存一小段时间，避免每个页面 / 用户都重新打第三方服务
    avatar_failure_ttl_seconds: int = 60
    avatar_timeout_seconds: float = 2.5

    # --- EdgeOne / Cloudflare R2 对象存储（全部留空 = 本地 storage，开发默认）---
    # 线上由 EdgeOne 环境变量注入；四个变量齐全才启用 R2，桶保持私有，下载使用短时预签名 URL
    # 或受控代理流。部分配置视为部署错误，不静默回退本地磁盘。
    r2_endpoint: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_presign_ttl_seconds: int = 300
    # 模型文件浏览器直传 R2 的预签名 PUT 有效期（秒，默认 10 分钟，运行时限制在 5-15 分钟）
    r2_upload_presign_ttl_seconds: int = 600
    # 允许跨域访问后端的前端源（逗号分隔，如 https://app.example.com）；留空 = 仅同源，不添加 CORS 中间件
    cors_allow_origins: str = ""
    # GitHub Releases 模组下载来源（公开只读 API，可选 token 仅提高限额，不写日志 / 不返回前端）
    github_repo: str = "Inaba-Am/ysm-model-platform"
    github_token: str = ""
    # 公网基础地址（可由后台系统设置覆盖）；未配置时不能生成分享链接
    public_base_url: str = ""

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_database_url.startswith("sqlite")

    @property
    def sqlalchemy_database_url(self) -> str:
        """应用运行时使用的规范化 URL（pooled Neon / SQLite）。"""

        return normalize_database_url(self.database_url)

    @property
    def migration_database_url(self) -> str:
        """迁移 / 建表使用的规范化 URL（优先 DATABASE_URL_UNPOOLED，否则回退 DATABASE_URL）。"""

        return normalize_database_url(self.database_url_unpooled.strip() or self.database_url)

    @property
    def r2_enabled(self) -> bool:
        return all(
            value.strip()
            for value in (
                self.r2_endpoint,
                self.r2_access_key_id,
                self.r2_secret_access_key,
                self.r2_bucket,
            )
        )

    @property
    def r2_partial(self) -> bool:
        values = (
            self.r2_endpoint,
            self.r2_access_key_id,
            self.r2_secret_access_key,
            self.r2_bucket,
        )
        return any(value.strip() for value in values) and not self.r2_enabled

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_allow_origins.split(",") if origin.strip()]

    @property
    def using_default_secret(self) -> bool:
        if "secret_key" not in self.model_fields_set:
            return True
        return self.secret_key.strip().lower().startswith("replace_with")


def load_settings(**overrides) -> Settings:
    """便于测试注入配置；未传的字段仍走环境变量 / .env。"""

    return Settings(**overrides)
