"""应用配置。所有配置项都可经环境变量或 backend/.env 覆盖。"""

from __future__ import annotations

import secrets
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "YES 模型授权与分发平台"

    # --- 数据库 ---
    # 开发默认 SQLite；生产示例：postgresql+psycopg://user:pass@host:5432/yes
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'yes.db').as_posix()}"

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

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def using_default_secret(self) -> bool:
        if "secret_key" not in self.model_fields_set:
            return True
        return self.secret_key.strip().lower().startswith("replace_with")


def load_settings(**overrides) -> Settings:
    """便于测试注入配置；未传的字段仍走环境变量 / .env。"""

    return Settings(**overrides)
