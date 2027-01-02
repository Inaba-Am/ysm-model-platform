"""对象存储抽象：本地开发用本地 storage/，线上通过环境变量切换到 Cloudflare R2。

数据库中的 ``local_path`` / ``cover_image_path`` 始终保存平台管理的相对 key
（``models/<随机id>.ysm`` / ``covers/<随机id>.<ext>``），不保存 R2 绝对 URL 或密钥。
R2 桶保持私有：普通下载返回短时 presigned GET 的 307 跳转；Forge 服务端模组的受控下载
（其 HTTP 客户端不跟随重定向）走受控代理流，仍返回原始文件字节。
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import tempfile
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO, Iterator

from fastapi import UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from ..config import Settings
from .storage import (
    CHUNK_SIZE,
    COVER_MEDIA_TYPES,
    COVER_SUFFIXES,
    EmptyUploadError,
    InvalidUploadError,
    StorageError,
    StoredCover,
    StoredUpload,
    UploadedObjectNotFoundError,
    UploadTooLargeError,
    _cover_extension_for,
    _sniff_cover_type,
    is_managed_local_path,
    is_valid_ysm_header,
    remove_stored_file,
    resolve_stored_file,
    store_cover_upload,
    store_model_upload,
    validate_model_filename,
)
from .storage_config import (
    COVERS_DIR,
    MODELS_DIR,
    StorageConfigError,
    ensure_storage_layout,
    get_storage_config,
)

logger = logging.getLogger(__name__)

_YSM_HEADER_LIMIT = 256 * 1024
_STAGE_MEMORY_LIMIT = 1024 * 1024
_STREAM_CHUNK_SIZE = 64 * 1024
_DIRECT_UPLOAD_KEY_RE = re.compile(r"^models/[0-9a-f]{32}\.ysm$")


def generate_model_upload_key() -> str:
    """为浏览器直传生成不可猜测的平台对象 key（models/<32位随机hex>.ysm）。"""

    return f"{MODELS_DIR}/{uuid.uuid4().hex}.ysm"


def is_valid_model_upload_key(key: str | None) -> bool:
    """只接受本平台 upload-url 生成的模型 key 格式。"""

    return bool(key and _DIRECT_UPLOAD_KEY_RE.fullmatch(key))


def _load_boto3_and_config():
    """懒加载 boto3/botocore（仅在真正访问 R2 时导入）。

    这样即使 EdgeOne 依赖产物异常缺少 botocore.docs，Web 入口 / api/health / admin
    仍可正常加载；R2 调用时再明确抛出可读的 StorageError。
    """

    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:
        raise StorageError(
            "对象存储依赖 boto3/botocore 运行时模块缺失，请检查 EdgeOne 函数包依赖与 docs 兜底"
        ) from exc
    return boto3, Config


def _boto_error_types():
    try:
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError as exc:
        raise StorageError(
            "对象存储依赖 boto3/botocore 运行时模块缺失，请检查 EdgeOne 函数包依赖与 docs 兜底"
        ) from exc
    return BotoCoreError, ClientError


class StorageBackend(ABC):
    """模型 / 封面的存储后端接口。"""

    kind: str

    def prepare(self) -> None:
        """上传前检查 / 准备后端；本地创建目录，R2 无需本地目录。"""

    @abstractmethod
    async def store_model(self, upload: UploadFile, max_bytes: int) -> StoredUpload: ...

    @abstractmethod
    async def store_cover(self, upload: UploadFile, max_bytes: int) -> StoredCover: ...

    @abstractmethod
    def exists(self, relative_path: str | None) -> bool: ...

    @abstractmethod
    def delete(self, relative_path: str | None) -> None: ...

    @abstractmethod
    def download_response(
        self,
        relative_path: str | None,
        *,
        media_type: str,
        filename: str | None = None,
        headers: dict[str, str] | None = None,
        expires_in: int | None = None,
    ) -> Response | None: ...

    @abstractmethod
    def stream_response(
        self,
        relative_path: str | None,
        *,
        media_type: str,
        filename: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response | None: ...


class LocalObjectStorage(StorageBackend):
    """本地磁盘后端：沿用既有 storage_root / legacy upload_dir 解析与原子落盘逻辑。"""

    kind = "local"

    def __init__(self, storage_root: Path, legacy_upload_dir: Path):
        self.storage_root = storage_root
        self.legacy_upload_dir = legacy_upload_dir

    def prepare(self) -> None:
        ensure_storage_layout(self.storage_root)

    async def store_model(self, upload: UploadFile, max_bytes: int) -> StoredUpload:
        return await store_model_upload(upload, self.storage_root / MODELS_DIR, max_bytes)

    async def store_cover(self, upload: UploadFile, max_bytes: int) -> StoredCover:
        return await store_cover_upload(upload, self.storage_root / COVERS_DIR, max_bytes)

    def exists(self, relative_path: str | None) -> bool:
        return resolve_stored_file(relative_path, self.storage_root, self.legacy_upload_dir) is not None

    def delete(self, relative_path: str | None) -> None:
        if not relative_path:
            return
        if is_managed_local_path(relative_path):
            remove_stored_file(self.storage_root, relative_path)
        else:
            remove_stored_file(self.legacy_upload_dir, relative_path)

    def download_response(
        self,
        relative_path: str | None,
        *,
        media_type: str,
        filename: str | None = None,
        headers: dict[str, str] | None = None,
        expires_in: int | None = None,
    ) -> Response | None:
        target = resolve_stored_file(relative_path, self.storage_root, self.legacy_upload_dir)
        if target is None:
            return None
        return FileResponse(path=target, media_type=media_type, filename=filename, headers=headers)

    def stream_response(
        self,
        relative_path: str | None,
        *,
        media_type: str,
        filename: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response | None:
        return self.download_response(
            relative_path,
            media_type=media_type,
            filename=filename,
            headers=headers,
        )


def _r2_key(relative_path: str | None) -> str | None:
    """只允许平台管理的 models/ 与 covers/ 相对 key；拒绝绝对路径 / 越界 / 旧版裸文件名。"""

    if not relative_path or "\x00" in relative_path:
        return None
    normalized = relative_path.replace("\\", "/")
    if normalized.startswith("/") or normalized.startswith("../"):
        return None
    if not normalized.startswith(("models/", "covers/")):
        return None
    parts = normalized.split("/")
    if len(parts) != 2 or not parts[1] or parts[1] in (".", ".."):
        return None
    return normalized


def _iter_stream(body: BinaryIO) -> Iterator[bytes]:
    try:
        while True:
            chunk = body.read(_STREAM_CHUNK_SIZE)
            if not chunk:
                break
            yield chunk
    finally:
        close = getattr(body, "close", None)
        if callable(close):
            try:
                close()
            except Exception:  # pragma: no cover - 关闭失败不影响已发送内容
                logger.debug("closing R2 download body failed", exc_info=True)


def _content_disposition(filename: str) -> str:
    safe = filename.replace("\\", "_").replace('"', "_").replace("\r", "").replace("\n", "")
    return f'attachment; filename="{safe}"'


class R2ObjectStorage(StorageBackend):
    """Cloudflare R2（S3 兼容私有桶）后端：流式 PUT / 私有预签名 GET / 受控代理流。"""

    kind = "r2"

    def __init__(self, settings: Settings, client=None):
        self.settings = settings
        self.bucket = settings.r2_bucket.strip()
        self.presign_ttl_seconds = max(30, min(3600, int(settings.r2_presign_ttl_seconds)))
        self.upload_presign_ttl_seconds = max(300, min(900, int(settings.r2_upload_presign_ttl_seconds)))
        self._client = client

    @property
    def client(self):
        if self._client is None:
            boto3, Config = _load_boto3_and_config()
            self._client = boto3.client(
                "s3",
                endpoint_url=self.settings.r2_endpoint.strip(),
                region_name="auto",
                aws_access_key_id=self.settings.r2_access_key_id.strip(),
                aws_secret_access_key=self.settings.r2_secret_access_key.strip(),
                config=Config(
                    signature_version="s3v4",
                    connect_timeout=5,
                    read_timeout=30,
                    retries={"max_attempts": 2, "mode": "standard"},
                ),
            )
        return self._client

    async def _stage(
        self,
        upload: UploadFile,
        max_bytes: int,
        *,
        label: str,
        empty_message: str,
    ) -> tuple[BinaryIO, str, int, bytes]:
        """流式读取上传内容到内存/临时 spool 文件并计算 SHA-256 / 大小 / 文件头。

        临时 spool 仅用于校验，上传 R2 完成后立即关闭释放；不作为持久存储依赖。
        """

        spool = tempfile.SpooledTemporaryFile(max_size=_STAGE_MEMORY_LIMIT, mode="w+b")
        hasher = hashlib.sha256()
        size = 0
        head = bytearray()
        try:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLargeError(
                        f"{label}超过大小上限 {max_bytes} 字节（{max_bytes / (1024 * 1024):g} MB）"
                    )
                hasher.update(chunk)
                spool.write(chunk)
                if len(head) < _YSM_HEADER_LIMIT:
                    head.extend(chunk[: _YSM_HEADER_LIMIT - len(head)])
            if size == 0:
                raise EmptyUploadError(empty_message)
            spool.seek(0)
            return spool, hasher.hexdigest(), size, bytes(head)
        except BaseException:
            spool.close()
            raise

    async def _put_stream(self, spool: BinaryIO, key: str, content_type: str) -> None:
        BotoCoreError, ClientError = _boto_error_types()
        try:
            await asyncio.to_thread(
                self.client.upload_fileobj,
                spool,
                self.bucket,
                key,
                ExtraArgs={"ContentType": content_type},
            )
        except (BotoCoreError, ClientError, OSError) as exc:
            logger.error("R2 上传失败 key=%s error=%s", key, type(exc).__name__)
            await asyncio.to_thread(self._delete_quietly, key)
            raise StorageError("上传到对象存储失败，请检查 R2 配置后重试") from None

    def _delete_quietly(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception:  # pragma: no cover - 失败清理不覆盖原始错误
            logger.warning("R2 清理未完成对象失败 key=%s", key)

    async def store_model(self, upload: UploadFile, max_bytes: int) -> StoredUpload:
        validate_model_filename(upload.filename)
        spool, sha256, size, head = await self._stage(
            upload, max_bytes, label="模型文件", empty_message="上传的文件为空"
        )
        try:
            if not is_valid_ysm_header(head, size):
                raise InvalidUploadError(
                    "文件不是有效的 YSM 模型：仅接受 YSGP v1/v2（YSGP 魔数）或 v3（BOM+YSGP 文本头）"
                )
            stored_name = f"{uuid.uuid4().hex}.ysm"
            key = f"{MODELS_DIR}/{stored_name}"
            await self._put_stream(spool, key, "application/octet-stream")
            return StoredUpload(stored_name=stored_name, sha256=sha256, file_size=size)
        finally:
            spool.close()

    async def store_cover(self, upload: UploadFile, max_bytes: int) -> StoredCover:
        filename = upload.filename or ""
        safe_name = filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
        suffix = Path(safe_name).suffix
        if suffix not in COVER_SUFFIXES:
            raise InvalidUploadError("封面仅允许 jpg / jpeg / png / webp 格式")
        spool, sha256, size, head = await self._stage(
            upload, max_bytes, label="封面", empty_message="上传的封面文件为空"
        )
        try:
            sniffed = _sniff_cover_type(head)
            stored_suffix = _cover_extension_for(filename, sniffed)
            if sniffed is None or stored_suffix is None:
                raise InvalidUploadError("封面文件头与扩展名不匹配，或不是受支持的 jpg / png / webp 图片")
            stored_name = f"{uuid.uuid4().hex}{stored_suffix}"
            key = f"{COVERS_DIR}/{stored_name}"
            await self._put_stream(spool, key, COVER_MEDIA_TYPES[stored_suffix])
            return StoredCover(
                stored_name=stored_name,
                content_type=COVER_MEDIA_TYPES[stored_suffix],
                sha256=sha256,
                file_size=size,
            )
        finally:
            spool.close()

    def exists(self, relative_path: str | None) -> bool:
        key = _r2_key(relative_path)
        if key is None:
            return False
        BotoCoreError, ClientError = _boto_error_types()
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code not in {"404", "NoSuchKey", "NotFound"}:
                logger.warning("R2 head_object 失败 key=%s error=%s", key, code or "ClientError")
            return False
        except (BotoCoreError, OSError) as exc:
            logger.warning("R2 head_object 失败 key=%s error=%s", key, type(exc).__name__)
            return False

    def delete(self, relative_path: str | None) -> None:
        key = _r2_key(relative_path)
        if key is None:
            if relative_path:
                logger.warning("R2 拒绝删除非平台管理 key=%r", relative_path)
            return
        BotoCoreError, ClientError = _boto_error_types()
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError, OSError) as exc:
            logger.error("R2 删除对象失败 key=%s error=%s", key, type(exc).__name__)

    def presigned_download_url(self, relative_path: str | None, *, expires_in: int | None = None) -> str | None:
        key = _r2_key(relative_path)
        if key is None:
            return None
        BotoCoreError, ClientError = _boto_error_types()
        ttl = self.presign_ttl_seconds if expires_in is None else max(30, min(3600, int(expires_in)))
        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=ttl,
            )
        except (BotoCoreError, ClientError, OSError) as exc:
            logger.error("R2 生成预签名下载 URL 失败 key=%s error=%s", key, type(exc).__name__)
            return None

    def presigned_upload_url(self, key: str, *, expires_in: int | None = None) -> str | None:
        """生成短时预签名 PUT URL；只允许平台模型 key，不暴露桶凭据。"""

        if not is_valid_model_upload_key(key):
            return None
        BotoCoreError, ClientError = _boto_error_types()
        ttl = (
            self.upload_presign_ttl_seconds
            if expires_in is None
            else max(300, min(900, int(expires_in)))
        )
        try:
            return self.client.generate_presigned_url(
                "put_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=ttl,
                HttpMethod="PUT",
            )
        except (BotoCoreError, ClientError, OSError) as exc:
            logger.error("R2 生成预签名上传 URL 失败 key=%s error=%s", key, type(exc).__name__)
            return None

    def verify_uploaded_model(
        self,
        key: str,
        *,
        max_bytes: int,
        expected_sha256: str,
        expected_size: int,
    ) -> StoredUpload:
        """校验浏览器直传到 R2 的模型对象：存在性 / 大小 / 流式 SHA-256 / YSGP 文件头。

        校验失败（非 not-found）会尽力删除这个尚未登记的临时对象；校验通过返回实际哈希与大小。
        """

        if not is_valid_model_upload_key(key):
            raise InvalidUploadError("上传对象 key 不合法")
        BotoCoreError, ClientError = _boto_error_types()
        try:
            head = self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise UploadedObjectNotFoundError("上传对象不存在或已过期，请重新上传") from None
            logger.error("R2 直传校验 head_object 失败 key=%s error=%s", key, code or "ClientError")
            raise StorageError("检查上传对象失败，请稍后重试") from None
        except (BotoCoreError, OSError) as exc:
            logger.error("R2 直传校验 head_object 失败 key=%s error=%s", key, type(exc).__name__)
            raise StorageError("检查上传对象失败，请稍后重试") from None

        actual_size = int(head.get("ContentLength") or 0)
        if actual_size <= 0:
            self._delete_quietly(key)
            raise InvalidUploadError("上传的文件为空")
        if actual_size > max_bytes:
            self._delete_quietly(key)
            raise UploadTooLargeError(
                f"模型文件超过大小上限 {max_bytes} 字节（{max_bytes / (1024 * 1024):g} MB）"
            )
        if actual_size != int(expected_size):
            self._delete_quietly(key)
            raise InvalidUploadError("上传对象大小与声明不一致，请重新上传")

        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise UploadedObjectNotFoundError("上传对象不存在或已过期，请重新上传") from None
            logger.error("R2 直传校验 get_object 失败 key=%s error=%s", key, code or "ClientError")
            raise StorageError("读取上传对象失败，请稍后重试") from None
        except (BotoCoreError, OSError) as exc:
            logger.error("R2 直传校验 get_object 失败 key=%s error=%s", key, type(exc).__name__)
            raise StorageError("读取上传对象失败，请稍后重试") from None

        body = obj["Body"]
        hasher = hashlib.sha256()
        head_bytes = bytearray()
        read_size = 0
        try:
            while True:
                chunk = body.read(_STREAM_CHUNK_SIZE)
                if not chunk:
                    break
                read_size += len(chunk)
                if read_size > max_bytes:
                    raise UploadTooLargeError(
                        f"模型文件超过大小上限 {max_bytes} 字节（{max_bytes / (1024 * 1024):g} MB）"
                    )
                hasher.update(chunk)
                if len(head_bytes) < _YSM_HEADER_LIMIT:
                    head_bytes.extend(chunk[: _YSM_HEADER_LIMIT - len(head_bytes)])
        except UploadTooLargeError:
            self._delete_quietly(key)
            raise
        except (BotoCoreError, OSError) as exc:
            logger.error("R2 直传校验流读取失败 key=%s error=%s", key, type(exc).__name__)
            raise StorageError("读取上传对象失败，请稍后重试") from None
        finally:
            close = getattr(body, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # pragma: no cover - 关闭失败不影响校验
                    logger.debug("closing R2 upload verification body failed", exc_info=True)

        if read_size != actual_size:
            self._delete_quietly(key)
            raise InvalidUploadError("上传对象读取大小不一致，请重新上传")
        if not is_valid_ysm_header(bytes(head_bytes), read_size):
            self._delete_quietly(key)
            raise InvalidUploadError(
                "文件不是有效的 YSM 模型：仅接受 YSGP v1/v2（YSGP 魔数）或 v3（BOM+YSGP 文本头）"
            )
        actual_sha = hasher.hexdigest()
        if actual_sha != expected_sha256.lower():
            self._delete_quietly(key)
            raise InvalidUploadError("文件 SHA-256 与声明不一致，请重新上传")
        return StoredUpload(stored_name=key.rsplit("/", 1)[-1], sha256=actual_sha, file_size=read_size)

    def download_response(
        self,
        relative_path: str | None,
        *,
        media_type: str,
        filename: str | None = None,
        headers: dict[str, str] | None = None,
        expires_in: int | None = None,
    ) -> Response | None:
        if not self.exists(relative_path):
            return None
        url = self.presigned_download_url(relative_path, expires_in=expires_in)
        if not url:
            raise StorageError("生成对象存储下载链接失败，请检查 R2 配置")
        return RedirectResponse(
            url=url,
            status_code=307,
            headers=dict(headers or {}),
        )

    def stream_response(
        self,
        relative_path: str | None,
        *,
        media_type: str,
        filename: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response | None:
        key = _r2_key(relative_path)
        if key is None:
            return None
        BotoCoreError, ClientError = _boto_error_types()
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return None
            logger.error("R2 代理下载失败 key=%s error=%s", key, code or "ClientError")
            raise StorageError("读取对象存储文件失败，请稍后重试") from None
        except (BotoCoreError, OSError) as exc:
            logger.error("R2 代理下载失败 key=%s error=%s", key, type(exc).__name__)
            raise StorageError("读取对象存储文件失败，请稍后重试") from None
        out_headers = dict(headers or {})
        length = obj.get("ContentLength")
        if length:
            out_headers.setdefault("Content-Length", str(int(length)))
        if filename:
            out_headers.setdefault("Content-Disposition", _content_disposition(filename))
        body = obj["Body"]
        return StreamingResponse(
            _iter_stream(body),
            media_type=media_type,
            headers=out_headers,
        )


def get_object_storage(db: Session, settings: Settings) -> StorageBackend:
    """按环境配置选择对象存储后端：R2 四变量齐全 → R2，否则本地 storage/。"""

    if settings.r2_partial:
        raise StorageConfigError(
            "R2 存储配置不完整：需同时设置 R2_ENDPOINT、R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY、R2_BUCKET"
        )
    if settings.r2_enabled:
        return R2ObjectStorage(settings)
    storage_config = get_storage_config(db, settings)
    return LocalObjectStorage(storage_config.effective_root, settings.upload_dir)
