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
    max_upload_bytes: int = 512 * 1024 * 1024  # 上传 / 远程计算哈希共用的体积上限
    remote_hash_enabled: bool = True
    remote_hash_timeout_seconds: float = 30.0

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
