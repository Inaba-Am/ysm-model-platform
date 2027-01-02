"""Pydantic 请求/响应模型。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from .utils import (
    clean_model_creator,
    clean_model_description,
    clean_model_name,
    clean_model_source,
    clean_model_version,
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


# ----------------------------- 删除 / 清空二次确认 -----------------------------


class ConfirmationRequest(BaseModel):
    """所有删除 / 撤销 / 物理清理接口的统一后端确认载荷。

    confirm: 已阅读确认弹窗并勾选确认；
    confirm_text: 对象名称 / ID 输入确认（模型 / 账号 / 清理口令）；
    acknowledge_immediate: 当操作是立即执行、立即撤销或物理清理时必须为 true。
    """

    model_config = ConfigDict(extra="forbid")

    confirm: bool = False
    confirm_text: Annotated[str | None, Field(max_length=255)] = None
    acknowledge_immediate: bool = False


# ----------------------------- 认证 -----------------------------


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=64)]
    password: Annotated[str, Field(min_length=1, max_length=256)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str | None = None
    bio: str | None = None
    minecraft_uuid: str | None
    minecraft_name: str | None = None
    minecraft_verified: bool = False
    minecraft_uuid_suffix: str | None = None
    # 正版验证标识：minecraft_name · UUID 后 6 位；不随 display_name 修改
    verified_badge: str | None = None
    avatar_url: str | None = None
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


# ----------------------------- 独立客户端令牌（网页管理） -----------------------------


class ClientTokenCreate(BaseModel):
    """生成客户端令牌：label 可空，默认“客户端令牌”。"""

    model_config = ConfigDict(extra="forbid")

    label: Annotated[str | None, Field(max_length=64)] = None


class ClientTokenOut(BaseModel):
    """客户端令牌元数据：绝不含明文令牌 / 哈希；列表、撤销、重新生成时复用。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    prefix: str
    minecraft_uuid: str
    status: str
    is_active: bool = False
    created_at: UtcDateTime
    last_used_at: UtcDateTime | None = None
    revoked_at: UtcDateTime | None = None


class ClientTokenCreatedOut(ClientTokenOut):
    """生成 / 重新生成响应：明文 token 只在这里返回一次。"""

    token: str


# ----------------------------- 客户端模组专用接口 -----------------------------


class ClientTokenInfoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    prefix: str
    minecraft_uuid: str
    status: str
    created_at: UtcDateTime
    last_used_at: UtcDateTime | None = None


class ClientSessionOut(BaseModel):
    """GET /api/client/me：客户端令牌校验通过后的账号 + 令牌摘要。"""

    user: UserOut
    token: ClientTokenInfoOut


class ClientModelOut(BaseModel):
    """GET /api/client/models/mine：当前已验证 UUID 的有效授权模型。"""

    id: int
    name: str
    version: str
    source_type: str
    file_size: int
    sha256_hash: str
    # 受控下载地址（/api/client/models/{id}/download）；外链 URL 不在此处暴露
    download_url: str
    updated_at: UtcDateTime


# ----------------------------- 模型 -----------------------------


class UrlModelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str = Field(validation_alias=AliasChoices("url", "download_url"))
    sha256_hash: str | None = None
    file_size: int | None = Field(default=None, ge=0)
    description: str = ""
    version: str = "未标注"
    # 作品原作者 / 模型出处（可选公开展示文本；与平台上传账号 author_id 无关）
    model_creator: str | None = None
    model_source: str | None = None
    # 阶段一增量：必填公开 / 不公开
    is_public: bool
    # 同 SHA-256 重复登记提示：作者确认继续时显式传 true
    confirm_duplicate: bool = False

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_model_name(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return clean_model_description(value)

    @field_validator("version")
    @classmethod
    def _version_label(cls, value: str) -> str:
        return clean_model_version(value)

    @field_validator("model_creator")
    @classmethod
    def _model_creator(cls, value: str | None) -> str | None:
        return clean_model_creator(value)

    @field_validator("model_source")
    @classmethod
    def _model_source(cls, value: str | None) -> str | None:
        return clean_model_source(value)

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


class DirectUploadUrlIn(BaseModel):
    """POST /api/models/upload-url：申请浏览器直传 R2 的短时预签名 PUT。"""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=512)
    file_size: int = Field(gt=0)
    sha256: str | None = None
    model_id: int | None = Field(default=None, ge=1)

    @field_validator("sha256")
    @classmethod
    def _sha(cls, value: str | None) -> str | None:
        return None if value in (None, "") else normalize_sha256(value)


class DirectUploadUrlOut(BaseModel):
    upload_url: str
    upload_key: str
    # 兼容调用方按“对象 key”命名读取
    key: str
    expires_in: int
    method: str = "PUT"
    max_upload_bytes: int


class DirectUploadCompleteIn(BaseModel):
    """POST /api/models/upload-complete：校验 R2 对象后登记新模型或更新已有模型文件。"""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    upload_key: str = Field(validation_alias=AliasChoices("upload_key", "key"))
    sha256: str
    file_size: int = Field(gt=0)
    model_id: int | None = Field(default=None, ge=1)
    name: str | None = None
    description: str | None = None
    version: str | None = None
    is_public: bool | None = None
    model_creator: str | None = None
    model_source: str | None = None
    confirm_duplicate: bool = False
    unpublish_authorization_action: Literal["keep", "revoke"] | None = None
    unpublish_revoke_mode: Literal["immediate", "buffer"] = "immediate"
    confirmation: ConfirmationRequest | None = None
    # R2 响应 ETag（可选，仅用于前端确认 PUT 完成；后端仍以流式 SHA-256 / 大小校验为准）
    etag: str | None = Field(default=None, max_length=256)

    @field_validator("upload_key")
    @classmethod
    def _upload_key(cls, value: str) -> str:
        return value.strip()

    @field_validator("sha256")
    @classmethod
    def _sha(cls, value: str) -> str:
        return normalize_sha256(value)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_model_name(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        return None if value is None else clean_model_description(value)

    @field_validator("version")
    @classmethod
    def _version_label(cls, value: str | None) -> str | None:
        return None if value is None else clean_model_version(value)

    @field_validator("model_creator")
    @classmethod
    def _model_creator(cls, value: str | None) -> str | None:
        return clean_model_creator(value)

    @field_validator("model_source")
    @classmethod
    def _model_source(cls, value: str | None) -> str | None:
        return clean_model_source(value)


class DirectUploadCancelIn(BaseModel):
    """POST /api/models/upload-cancel：清理尚未登记的直传对象（尽力而为）。"""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    upload_key: str = Field(validation_alias=AliasChoices("upload_key", "key"))

    @field_validator("upload_key")
    @classmethod
    def _upload_key(cls, value: str) -> str:
        return value.strip()


class ModelUpdate(BaseModel):
    """PATCH /api/models/{id}：元数据 + 外链更新（上传新文件走 /file）。"""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    name: str | None = None
    description: str | None = None
    version: str | None = None
    # 可选：未提交（不在请求体）保持原值；显式空字符串 / null 清空为 None
    model_creator: str | None = None
    model_source: str | None = None
    is_public: bool | None = None
    url: str | None = Field(default=None, validation_alias=AliasChoices("url", "download_url"))
    sha256_hash: str | None = None
    file_size: int | None = Field(default=None, ge=0)
    # 同 SHA-256 重复内容更新提示：确认继续时传 true
    confirm_duplicate: bool = False
    # 公开 → 不公开时必须选择：keep 保留已有授权 / revoke 撤销已有授权
    unpublish_authorization_action: Literal["keep", "revoke"] | None = None
    unpublish_revoke_mode: Literal["immediate", "buffer"] = "immediate"
    # 当 unpublish_authorization_action=revoke 时必填：后端二次确认
    confirmation: ConfirmationRequest | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_model_name(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        return None if value is None else clean_model_description(value)

    @field_validator("version")
    @classmethod
    def _version_label(cls, value: str | None) -> str | None:
        return None if value is None else clean_model_version(value)

    @field_validator("model_creator")
    @classmethod
    def _model_creator(cls, value: str | None) -> str | None:
        return clean_model_creator(value)

    @field_validator("model_source")
    @classmethod
    def _model_source(cls, value: str | None) -> str | None:
        return clean_model_source(value)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not is_valid_http_url(value):
            raise ValueError("url 必须是合法的 http/https 地址（不超过 2048 字符）")
        return value

    @field_validator("sha256_hash")
    @classmethod
    def _sha(cls, value: str | None) -> str | None:
        return None if value in (None, "") else normalize_sha256(value)


class DuplicateModelSummaryOut(BaseModel):
    """同 SHA-256 疑似重复模型的最小摘要；不包含任何下载地址、存储路径、封面路径或完整 UUID。"""

    id: int
    name: str | None = None
    author_display_name: str | None = None
    author_verified_badge: str | None = None
    is_public: bool = False
    created_at: UtcDateTime


class ModelOut(BaseModel):
    id: int
    author_id: int
    author_name: str | None = None
    author_display_name: str | None = None
    author_minecraft_name: str | None = None
    author_verified_badge: str | None = None
    author_bio: str | None = None
    author_avatar_url: str | None = None
    name: str
    description: str = ""
    version: str = "未标注"
    model_creator: str | None = None
    model_source: str | None = None
    source_type: str
    download_url: str | None
    sha256_hash: str
    file_size: int
    is_public: bool = False
    cover_image_path: str | None = None
    cover_image_url: str = "/admin/cover-placeholder.svg"
    status: str = "active"
    delete_after: UtcDateTime | None = None
    purge_after: UtcDateTime | None = None
    created_at: UtcDateTime
    updated_at: UtcDateTime
    authorization_count: int = 0
    # 仅用于上传/更新时的重复提示或管理员疑似重复标记；普通作者列表不填充他人摘要
    duplicate_sha256: bool = False
    duplicate_warning: str | None = None
    duplicate_count: int = 0
    duplicate_models: list[DuplicateModelSummaryOut] = Field(default_factory=list)


class AdminModelOut(ModelOut):
    author_username: str | None = None
    author_deleted: bool = False
    total_authorization_count: int = 0


class AdminModelPageOut(BaseModel):
    items: list[AdminModelOut]
    total: int
    page: int
    page_size: int
    pages: int


class ModelVersionOut(BaseModel):
    id: int
    model_id: int
    name: str
    description: str
    version: str
    source_type: str
    download_url: str | None
    sha256_hash: str
    file_size: int
    is_public: bool
    is_current: bool
    file_available: bool
    file_deleted_at: UtcDateTime | None
    created_at: UtcDateTime


class ModelTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    author_id: int


class ModelTakedownRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revoke_authorizations: bool = False
    revoke_mode: Literal["immediate", "buffer"] = "immediate"
    # 管理员下架 / 撤销授权同样需要后端确认
    confirmation: ConfirmationRequest | None = None


class AuthorizedModelOut(BaseModel):
    """GET /api/models/mine 的契约字段集合。"""

    id: int
    name: str
    source_type: str
    download_url: str
    sha256_hash: str
    file_size: int


class AuthorizedModelCardOut(AuthorizedModelOut):
    """「我的授权」卡片用：保留精确字段契约，同时附带可跳转的公开作者展示信息。"""

    author_id: int
    author_display_name: str | None = None
    author_verified_badge: str | None = None


class MyAuthorizationItemOut(BaseModel):
    """账号管理「我的授权」条目：不包含下载地址 / 存储路径 / SHA / 文件大小 / 其他用户 UUID。"""

    model_id: int
    model_name: str
    author_display_name: str | None = None
    source: str = "manual_uuid"
    created_at: UtcDateTime
    is_public: bool = False
    model_status: str = "active"


class MyAuthorizationsOut(BaseModel):
    items: list[MyAuthorizationItemOut]
    active_count: int
    limit: int
    verified: bool = True
    message: str | None = None


class MyAuthorizationCancelOut(BaseModel):
    model_id: int
    cancelled: bool
    already_cancelled: bool = False
    active_count: int
    limit: int
    message: str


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
    source: str = "manual_uuid"
    is_linked_user: bool = False
    status: str = "active"
    revoke_after: UtcDateTime | None = None
    revoked_at: UtcDateTime | None = None
    created_at: UtcDateTime


# ----------------------------- 公开模型市场 -----------------------------


class MarketModelOut(BaseModel):
    id: int
    author_id: int
    name: str
    description: str
    version: str
    model_creator: str | None = None
    model_source: str | None = None
    author_name: str
    author_display_name: str = ""
    author_verified_badge: str | None = None
    author_bio: str | None = None
    author_avatar_url: str | None = None
    cover_url: str
    file_size: int
    source_type: str
    is_public: bool
    is_authorized: bool = False
    created_at: UtcDateTime
    updated_at: UtcDateTime


class MarketPageOut(BaseModel):
    items: list[MarketModelOut]
    total: int
    page: int
    page_size: int
    pages: int


class MarketFiltersOut(BaseModel):
    """公开市场当前可筛选的模型作者（原作者）与模型出处；仅统计公开且 active 的模型。"""

    creators: list[str]
    sources: list[str]


class PublicAuthorOut(BaseModel):
    """公开作者资料：仅公开身份与公开活跃模型，不返回 UUID / 登录名 / 密码 / 私有模型。"""

    id: int
    display_name: str
    minecraft_name: str | None = None
    verified_badge: str | None = None
    minecraft_verified: bool = False
    avatar_url: str | None = None
    bio: str | None = None
    models: list[MarketModelOut] = Field(default_factory=list)


class ClaimResultOut(BaseModel):
    authorization: AuthorizationOut
    already_authorized: bool


# ----------------------------- 查询接口 -----------------------------


class LookupModelOut(BaseModel):
    id: int
    name: str


class LookupOut(BaseModel):
    uuid: str
    models: list[LookupModelOut]


class ServerLookupModelOut(BaseModel):
    """服务端模组专用 lookup 的完整受控描述（仅 API Key 可访问；下载地址不进入公开 / 普通 lookup）。"""

    id: int
    name: str
    version: str
    source_type: str
    file_size: int
    sha256_hash: str
    download_url: str
    requires_api_key: bool


class ServerLookupOut(BaseModel):
    uuid: str
    models: list[ServerLookupModelOut]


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
    # 阶段一增量：上传限制与版本保留策略（生效值）
    max_model_upload_bytes: int
    max_cover_upload_bytes: int
    max_authorizations_per_player: int = 10
    model_version_retention_mode: str
    model_version_retention_count: int
    model_version_retention_days: int
    duplicate_sha256_block_upload: bool = False
    public_base_url: str = ""
    # 兼容以环境变量风格字段名读取的前端 / 调用方，与 public_base_url 值相同
    PUBLIC_BASE_URL: str = ""


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    auto_approve_authors: bool | None = None
    microsoft_oauth_enabled: bool | None = None
    microsoft_client_id: Annotated[str | None, Field(max_length=128)] = None
    microsoft_tenant_id: Annotated[str | None, Field(max_length=128)] = None
    microsoft_redirect_uri: Annotated[str | None, Field(max_length=512)] = None
    # None=保持不变；空字符串或 microsoft_clear_client_secret=true 表示清除
    microsoft_client_secret: Annotated[str | None, Field(max_length=1024)] = None
    microsoft_clear_client_secret: bool = False
    storage_root: Annotated[str | None, Field(max_length=1024)] = None
    max_model_upload_bytes: Annotated[int | None, Field(ge=1, le=2 * 1024 * 1024 * 1024)] = None
    max_cover_upload_bytes: Annotated[int | None, Field(ge=1, le=100 * 1024 * 1024)] = None
    max_authorizations_per_player: Annotated[int | None, Field(ge=0, le=1_000_000)] = None
    model_version_retention_mode: Literal["count", "days"] | None = None
    model_version_retention_count: Annotated[int | None, Field(ge=0, le=100)] = None
    model_version_retention_days: Annotated[int | None, Field(ge=0, le=3650)] = None
    duplicate_sha256_block_upload: bool | None = None
    public_base_url: str | None = Field(
        default=None, validation_alias=AliasChoices("public_base_url", "PUBLIC_BASE_URL")
    )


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


# ----------------------------- 通知 -----------------------------


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    message: str
    model_id: int | None = None
    authorization_id: int | None = None
    created_at: UtcDateTime
    read_at: UtcDateTime | None = None
    is_read: bool = False


class NotificationListOut(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int


class AdminNotificationOut(NotificationOut):
    user_id: int | None = None
    username: str | None = None
    player_uuid: str | None = None


class AdminNotificationListOut(BaseModel):
    items: list[AdminNotificationOut]
    total: int


# ----------------------------- 管理员：用户 / 作者 -----------------------------


class AdminUserAuthorizationOut(BaseModel):
    id: int
    model_id: int
    model_name: str
    status: str
    created_at: UtcDateTime
    revoke_after: UtcDateTime | None = None


class AdminUserOut(BaseModel):
    id: int
    username: str
    display_name: str | None = None
    bio: str | None = None
    minecraft_uuid: str | None
    minecraft_name: str | None = None
    minecraft_verified: bool = False
    minecraft_uuid_suffix: str | None = None
    verified_badge: str | None = None
    avatar_url: str | None = None
    role: str
    status: str
    created_at: UtcDateTime
    deleted_at: UtcDateTime | None = None
    model_count: int = 0
    total_model_count: int = 0
    authorized_models: list[AdminUserAuthorizationOut] = Field(default_factory=list)


class AdminUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["player", "author", "admin"] | None = None
    status: Literal["active", "disabled"] | None = None
    # 只允许修改平台展示昵称；minecraft_name / UUID 由 OAuth 验证更新，不能手填
    display_name: Annotated[str | None, Field(max_length=64)] = None


class ProfileUpdate(BaseModel):
    """仅当前登录用户可修改自己的 display_name / bio（禁止 UUID / minecraft_name / role）。"""

    model_config = ConfigDict(extra="forbid")

    display_name: Annotated[str | None, Field(max_length=64)] = None
    bio: Annotated[str | None, Field(max_length=1000)] = None


class DevLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 接受 admin / author / user 或 TestAdmin / TestAuthor / TestUser（大小写不敏感）
    account: Annotated[str, Field(min_length=1, max_length=32)]


class DevLoginAccountOut(BaseModel):
    key: str
    label: str
    role: str
    username: str


class DevLoginOptionsOut(BaseModel):
    enabled: bool
    accounts: list[DevLoginAccountOut] = Field(default_factory=list)


class DevSimulatedLoginRequest(BaseModel):
    """仅 DEV_TEST_LOGIN_ENABLED=true：模拟微软验证登录（输入真实正版 UUID + 正版名）。"""

    model_config = ConfigDict(extra="forbid")

    minecraft_uuid: Annotated[str, Field(min_length=1, max_length=64)]
    minecraft_name: Annotated[str, Field(min_length=1, max_length=32)]


class DevTestAccountUpdate(BaseModel):
    """仅 DEV_TEST_LOGIN_ENABLED=true：管理员把测试账号绑定到真实正版 UUID / 正版名（标记已验证）。"""

    model_config = ConfigDict(extra="forbid")

    minecraft_uuid: Annotated[str | None, Field(max_length=64)] = None
    minecraft_name: Annotated[str | None, Field(max_length=64)] = None


class DevTestAccountOut(BaseModel):
    """开发测试账号绑定信息（仅开发测试模式下由管理员接口返回）。"""

    key: str
    label: str
    username: str
    role: str
    status: str
    minecraft_uuid: str | None = None
    minecraft_name: str | None = None
    minecraft_verified: bool = False


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 不传则生成一次性的随机强密码，响应中只返回一次
    new_password: Annotated[str | None, Field(min_length=8, max_length=128)] = None


class ResetPasswordOut(BaseModel):
    user_id: int
    username: str
    temporary_password: str


# ----------------------------- 管理员：删除/撤销队列 -----------------------------


class QueueItemOut(BaseModel):
    kind: str
    id: int
    model_id: int | None = None
    model_name: str | None = None
    target: str | None = None
    status: str
    execute_after: UtcDateTime | None = None
    purge_after: UtcDateTime | None = None
    created_at: UtcDateTime | None = None
    mode: str | None = None


class DeletionQueueOut(BaseModel):
    pending_model_deletions: list[QueueItemOut]
    pending_authorization_revocations: list[QueueItemOut]
    awaiting_purge_models: list[QueueItemOut]
    awaiting_purge_authorizations: list[QueueItemOut]
    history: list[QueueItemOut]


class CleanupResultOut(BaseModel):
    authorizations_revoked: int
    models_deleted: int
    models_purged: int
    authorizations_purged: int
    version_files_deleted: int


class MessageOut(BaseModel):
    detail: str


# ----------------------------- GitHub Releases 模组下载 -----------------------------


class ModDownloadsOut(BaseModel):
    available: bool = False
    client_url: str | None = None
    server_url: str | None = None
    version: str | None = None
    updated_at: str | None = None
    release_url: str | None = None
    releases_url: str
    message: str | None = None


# ----------------------------- 模型分享 / 自动授权链接 -----------------------------


class ShareLinkOut(BaseModel):
    model_id: int
    exists: bool = False
    public_base_url_configured: bool = False
    public_base_url: str | None = None
    share_url: str | None = None
    token_prefix: str | None = None
    enabled: bool = False
    claim_count: int = 0
    expires_at: UtcDateTime | None = None
    max_claims: int | None = None
    remaining_claims: int | None = None
    expired: bool = False
    created_at: UtcDateTime | None = None
    revoked_at: UtcDateTime | None = None
    message: str | None = None


class ShareLinkToggleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    # 创建 / 更新有效期：expires_in_days 与 expires_at 二选一；expires_at=null 表示永久
    expires_in_days: Annotated[int | None, Field(ge=1, le=3650)] = None
    expires_at: datetime | None = None
    # null 或 0 表示不限制领取人数
    max_claims: Annotated[int | None, Field(ge=0, le=1_000_000)] = None


class ShareLinkCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_in_days: Annotated[int | None, Field(ge=1, le=3650)] = None
    expires_at: datetime | None = None
    max_claims: Annotated[int | None, Field(ge=0, le=1_000_000)] = None


class SharePreviewOut(BaseModel):
    id: int
    name: str
    description: str = ""
    version: str = "未标注"
    cover_url: str = "/admin/cover-placeholder.svg"
    author_display_name: str = ""
    author_verified_badge: str | None = None


class ShareClaimOut(SharePreviewOut):
    already_authorized: bool = False
    authorization_id: int
    message: str
