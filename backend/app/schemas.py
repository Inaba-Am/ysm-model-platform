"""Pydantic 请求/响应模型。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from .utils import (
    clean_model_name,
    is_valid_http_url,
    normalize_minecraft_uuid,
    normalize_sha256,
    normalize_username,
)


def _serialize_utc(dt: datetime) -> str:
    """SQLite 取出的时间不带时区；统一标记为 UTC，前端才能正确换算本地时间。"""

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


UtcDateTime = Annotated[datetime, PlainSerializer(_serialize_utc, return_type=str, when_used="json")]


# ----------------------------- 认证 -----------------------------


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=64)]
    password: Annotated[str, Field(min_length=1, max_length=256)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    minecraft_uuid: str | None
    minecraft_name: str | None = None
    minecraft_verified: bool = False
    role: str
    status: str
    created_at: UtcDateTime


class TokenOut(BaseModel):
    access_token: str
    # 兼容只读取 token 字段的调用方；与 access_token 完全相同
    token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ----------------------------- 模型 -----------------------------


class UrlModelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str = Field(validation_alias=AliasChoices("url", "download_url"))
    sha256_hash: str | None = None
    file_size: int | None = Field(default=None, ge=0)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_model_name(value)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        value = value.strip()
        if not is_valid_http_url(value):
            raise ValueError("url 必须是合法的 http/https 地址（不超过 2048 字符）")
        return value

    @field_validator("sha256_hash")
    @classmethod
    def _sha(cls, value: str | None) -> str | None:
        return None if value in (None, "") else normalize_sha256(value)


class ModelOut(BaseModel):
    id: int
    author_id: int
    name: str
    source_type: str
    download_url: str | None
    sha256_hash: str
    file_size: int
    created_at: UtcDateTime


class AuthorizedModelOut(BaseModel):
    """GET /api/models/mine 的契约字段集合。"""

    id: int
    name: str
    source_type: str
    download_url: str
    sha256_hash: str
    file_size: int


class AuthorizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    minecraft_uuid: str = Field(validation_alias=AliasChoices("minecraft_uuid", "player_uuid"))

    @field_validator("minecraft_uuid")
    @classmethod
    def _uuid(cls, value: str) -> str:
        return normalize_minecraft_uuid(value)


class AuthorizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    model_id: int
    player_uuid: str
    user_id: int | None
    created_at: UtcDateTime


# ----------------------------- 查询接口 -----------------------------


class LookupModelOut(BaseModel):
    id: int
    name: str


class LookupOut(BaseModel):
    uuid: str
    models: list[LookupModelOut]


# ----------------------------- 管理后台 -----------------------------


class SettingsOut(BaseModel):
    auto_approve_authors: bool
    microsoft_oauth_enabled: bool
    microsoft_client_id: str
    microsoft_tenant_id: str
    microsoft_redirect_uri: str
    # 只暴露“是否已保存”，永不返回 Secret 明文或密文
    microsoft_has_client_secret: bool
    # enabled 且 Client ID / Tenant ID / Redirect URI 齐全时才算可用
    microsoft_oauth_ready: bool
    # 文件存储设置：configured 为用户保存值（默认 ./storage），effective 为实际解析的绝对路径
    storage_root: str
    storage_root_effective: str
    storage_available_bytes: int | None
    storage_used_bytes: int
    # 旧版裸文件名 local_path 的数量；>0 时后台提示并提供迁移
    storage_legacy_file_count: int


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_approve_authors: bool | None = None
    microsoft_oauth_enabled: bool | None = None
    microsoft_client_id: Annotated[str | None, Field(max_length=128)] = None
    microsoft_tenant_id: Annotated[str | None, Field(max_length=128)] = None
    microsoft_redirect_uri: Annotated[str | None, Field(max_length=512)] = None
    # None=保持不变；空字符串或 microsoft_clear_client_secret=true 表示清除
    microsoft_client_secret: Annotated[str | None, Field(max_length=1024)] = None
    microsoft_clear_client_secret: bool = False
    storage_root: Annotated[str | None, Field(max_length=1024)] = None


class MicrosoftStatusOut(BaseModel):
    enabled: bool


class StorageMigrateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 为空时迁移到当前生效 storage_root（用于收养旧版 UPLOAD_DIR 文件）
    storage_root: Annotated[str | None, Field(max_length=1024)] = None


class StorageMigrationOut(BaseModel):
    previous_root: str
    new_root: str
    files_total: int
    files_copied: int
    files_reused: int
    legacy_migrated: int
    bytes_copied: int
    old_files_retained: bool
    message: str


class ApiKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=64)]

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("API Key 名称不能为空")
        if any(ord(ch) < 32 for ch in value):
            raise ValueError("API Key 名称不能包含控制字符")
        return value


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    prefix: str
    enabled: bool
    created_at: UtcDateTime


class ApiKeyCreatedOut(ApiKeyOut):
    # 明文只在创建响应中出现一次
    api_key: str


class ApiKeyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class MessageOut(BaseModel):
    detail: str
