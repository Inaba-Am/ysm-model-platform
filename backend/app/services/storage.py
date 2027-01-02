"""模型文件落盘与远程 SHA-256 计算。"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import struct
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import UploadFile

from .storage_config import MANAGED_PREFIXES

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024
_EXT_RE = re.compile(r"^\.[a-z0-9]{1,10}$")
YSM_SUFFIX = ".ysm"
COVER_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
COVER_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
_YSM_V3_HEADER_SCAN_BYTES = 256 * 1024


class StorageError(Exception):
    """可安全展示给调用方的存储/下载错误。"""


class EmptyUploadError(StorageError):
    pass


class UploadTooLargeError(StorageError):
    pass


class RemoteHashError(StorageError):
    pass


class InvalidUploadError(StorageError):
    """上传内容不符合类型 / 文件结构要求（422）。"""


class UploadedObjectNotFoundError(StorageError):
    """预签名直传对象不存在或已过期（完成校验时）。"""


@dataclass(frozen=True)
class StoredUpload:
    stored_name: str
    sha256: str
    file_size: int


@dataclass(frozen=True)
class StoredCover:
    stored_name: str
    content_type: str
    sha256: str
    file_size: int


def _safe_extension(filename: str | None) -> str:
    if not filename:
        return ""
    ext = Path(filename).suffix.lower()
    return ext if _EXT_RE.fullmatch(ext) else ""


async def store_upload(upload: UploadFile, target_dir: Path, max_bytes: int) -> StoredUpload:
    """流式写入上传文件到 target_dir（新上传为 <storage_root>/models），同时计算 SHA-256 与大小。

    先写 .part 临时文件，校验通过后原子改名；任何失败都会清理临时文件。
    存储文件名由服务端随机生成，不使用客户端文件名，避免路径穿越与重名覆盖。
    """

    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{_safe_extension(upload.filename)}"
    final_path = target_dir / stored_name
    tmp_path = target_dir / f"{stored_name}.part"
    hasher = hashlib.sha256()
    size = 0
    handle = None
    try:
        handle = open(tmp_path, "wb")
        while True:
            chunk = await upload.read(CHUNK_SIZE)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise UploadTooLargeError(f"文件超过大小上限 {max_bytes} 字节")
            hasher.update(chunk)
            handle.write(chunk)
        handle.flush()
        handle.close()
        handle = None
        if size == 0:
            raise EmptyUploadError("上传的文件为空")
        os.replace(tmp_path, final_path)
    except StorageError:
        _close_quietly(handle)
        _unlink_quietly(tmp_path)
        _unlink_quietly(final_path)
        raise
    except OSError as exc:
        _close_quietly(handle)
        _unlink_quietly(tmp_path)
        _unlink_quietly(final_path)
        logger.exception("保存上传文件失败 stored_name=%s", stored_name)
        raise StorageError("保存上传文件失败，请检查服务器存储") from exc
    return StoredUpload(stored_name=stored_name, sha256=hasher.hexdigest(), file_size=size)


def validate_model_filename(filename: str | None) -> None:
    """模型上传仅允许 .ysm（大小写不敏感）；不使用作者原文件名落盘。"""

    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if not name.lower().endswith(YSM_SUFFIX) or name.lower() == YSM_SUFFIX:
        raise InvalidUploadError("模型文件仅允许 .ysm 格式")


def _looks_like_v3(prefix: bytes) -> bool:
    """YSGP v3：UTF-8 BOM + 'YSGP' 文本头（含 <format>/<crypto>），NUL 后小端 uint32=3。"""

    if not prefix.startswith(b"\xef\xbb\xbfYSGP"):
        return False
    nul = prefix.find(b"\x00", 3)
    if nul < 0:
        return False
    try:
        header_text = prefix[3:nul].decode("utf-8")
    except UnicodeDecodeError:
        return False
    crypto_match = re.search(r"<crypto>\s*(\d+)", header_text)
    format_match = re.search(r"<format>\s*(\d+)", header_text)
    if crypto_match is None or format_match is None:
        return False
    if int(crypto_match.group(1)) != 3 or int(format_match.group(1)) <= 0:
        return False
    if len(prefix) < nul + 5:
        return False
    crypto_version = int.from_bytes(prefix[nul + 1 : nul + 5], "little")
    return crypto_version == 3


def is_valid_ysm_header(prefix: bytes, size: int) -> bool:
    """仅凭文件头前缀与总大小判断 YSGP 结构（供本地文件与 R2 流式暂存共用）。"""

    if size < 24 or len(prefix) < 8:
        return False
    if prefix.startswith(b"YSGP"):
        version = int.from_bytes(prefix[4:8], "big")
        return version in (1, 2)
    if prefix.startswith(b"\xef\xbb\xbfYSGP"):
        nul = prefix.find(b"\x00", 3)
        if nul < 0 or not _looks_like_v3(prefix):
            return False
        # 文本头 + NUL + 4 字节 crypto 版本 + 至少 64 字节尾部（key/iv/hash）
        return size >= nul + 1 + 4 + 64
    return False


def is_valid_ysm_file(path: Path) -> bool:
    """检查 .ysm 文件头/基础结构，拒绝仅改扩展名的伪装文件。

    - YSGP v1 / v2：偏移 0 直接是 'YSGP' 魔数 + 4 字节大端 crypto 版本 1/2，头部至少 24 字节。
    - YSGP v3：UTF-8 BOM + 'YSGP' 文本头（<crypto>3</crypto> 与 <format>），NUL 后 4 字节
      小端 crypto 版本必须为 3，且文件至少还包含 64 字节尾部校验/密钥区。
    这里只做平台侧结构预检，不尝试解密或执行模型内容。
    """

    try:
        size = path.stat().st_size
        with open(path, "rb") as handle:
            prefix = handle.read(_YSM_V3_HEADER_SCAN_BYTES)
    except OSError:
        return False
    return is_valid_ysm_header(prefix, size)


def _sniff_cover_type(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _cover_extension_for(filename: str | None, sniffed: str | None) -> str | None:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    suffix = Path(name).suffix
    if suffix not in COVER_SUFFIXES:
        return None
    expected = {"png": (".png",), "jpeg": (".jpg", ".jpeg"), "webp": (".webp",)}.get(sniffed or "", ())
    if suffix not in expected:
        return None
    return suffix


async def store_cover_upload(upload: UploadFile, target_dir: Path, max_bytes: int) -> StoredCover:
    """封面单张上传：先写 .part、校验后缀与文件头一致后原子改名；文件名随机。"""

    target_dir.mkdir(parents=True, exist_ok=True)
    filename = upload.filename or ""
    if Path(filename.replace("\\", "/").rsplit("/", 1)[-1]).suffix.lower() not in COVER_SUFFIXES:
        raise InvalidUploadError("封面仅允许 jpg / jpeg / png / webp 格式")
    temp_name = f"cover-{uuid.uuid4().hex}.part"
    tmp_path = target_dir / temp_name
    hasher = hashlib.sha256()
    size = 0
    handle = None
    head = b""
    try:
        handle = open(tmp_path, "wb")
        while True:
            chunk = await upload.read(CHUNK_SIZE)
            if not chunk:
                break
            if len(head) < 32:
                head += chunk[: 32 - len(head)]
            size += len(chunk)
            if size > max_bytes:
                raise UploadTooLargeError(
                    f"封面超过大小上限 {max_bytes} 字节（{max_bytes / (1024 * 1024):g} MB）"
                )
            hasher.update(chunk)
            handle.write(chunk)
        handle.flush()
        handle.close()
        handle = None
        if size == 0:
            raise EmptyUploadError("上传的封面文件为空")
        sniffed = _sniff_cover_type(head)
        suffix = _cover_extension_for(filename, sniffed)
        if sniffed is None or suffix is None:
            raise InvalidUploadError("封面文件头与扩展名不匹配，或不是受支持的 jpg / png / webp 图片")
        stored_name = f"{uuid.uuid4().hex}{suffix}"
        os.replace(tmp_path, target_dir / stored_name)
    except StorageError:
        _close_quietly(handle)
        _unlink_quietly(tmp_path)
        raise
    except OSError as exc:
        _close_quietly(handle)
        _unlink_quietly(tmp_path)
        logger.exception("保存封面文件失败 temp=%s", temp_name)
        raise StorageError("保存封面文件失败，请检查服务器存储") from exc
    return StoredCover(
        stored_name=stored_name,
        content_type=COVER_MEDIA_TYPES[suffix],
        sha256=hasher.hexdigest(),
        file_size=size,
    )


async def store_model_upload(upload: UploadFile, target_dir: Path, max_bytes: int) -> StoredUpload:
    """模型上传：仅 .ysm、检查 YSGP 文件头、随机 ID 命名、流式哈希与大小。"""

    validate_model_filename(upload.filename)
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{YSM_SUFFIX}"
    final_path = target_dir / stored_name
    tmp_path = target_dir / f"{stored_name}.part"
    hasher = hashlib.sha256()
    size = 0
    handle = None
    try:
        handle = open(tmp_path, "wb")
        while True:
            chunk = await upload.read(CHUNK_SIZE)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise UploadTooLargeError(
                    f"模型文件超过大小上限 {max_bytes} 字节（{max_bytes / (1024 * 1024):g} MB）"
                )
            hasher.update(chunk)
            handle.write(chunk)
        handle.flush()
        handle.close()
        handle = None
        if size == 0:
            raise EmptyUploadError("上传的文件为空")
        if not is_valid_ysm_file(tmp_path):
            raise InvalidUploadError(
                "文件不是有效的 YSM 模型：仅接受 YSGP v1/v2（YSGP 魔数）或 v3（BOM+YSGP 文本头）"
            )
        os.replace(tmp_path, final_path)
    except StorageError:
        _close_quietly(handle)
        _unlink_quietly(tmp_path)
        _unlink_quietly(final_path)
        raise
    except OSError as exc:
        _close_quietly(handle)
        _unlink_quietly(tmp_path)
        _unlink_quietly(final_path)
        logger.exception("保存模型文件失败 stored_name=%s", stored_name)
        raise StorageError("保存上传文件失败，请检查服务器存储") from exc
    return StoredUpload(stored_name=stored_name, sha256=hasher.hexdigest(), file_size=size)


def is_managed_local_path(local_path: str | None) -> bool:
    """新存储布局：相对 storage_root 的 POSIX 风格路径，位于 models/ 或 covers/ 下。"""

    return bool(local_path) and local_path.replace("\\", "/").startswith(MANAGED_PREFIXES)


def is_legacy_local_path(local_path: str | None) -> bool:
    """旧版阶段一：local_path 是 UPLOAD_DIR 下的裸文件名。外链模型 local_path 为空。"""

    return bool(local_path) and not is_managed_local_path(local_path)


def resolve_stored_file(local_path: str | None, storage_root: Path, legacy_upload_dir: Path) -> Path | None:
    """把数据库相对路径解析为磁盘文件；只允许落在对应根目录内且必须是已存在的普通文件。

    新布局相对 storage_root；旧版裸文件名仅在迁移前兼容地从 legacy_upload_dir 读取。
    """

    if not local_path or "\x00" in local_path:
        return None
    rel_text = local_path.replace("\\", "/") if is_managed_local_path(local_path) else local_path
    rel = Path(rel_text)
    if rel.is_absolute() or any(part == ".." for part in rel.parts) or not rel.parts:
        return None
    if is_managed_local_path(local_path):
        base = storage_root
    else:
        # 旧版只生成过裸文件名；若出现分隔符视为异常数据
        if len(rel.parts) != 1 or "/" in local_path or "\\" in local_path:
            return None
        base = legacy_upload_dir
    try:
        root = base.resolve()
        target = (root / rel).resolve()
        if target == root or not target.is_relative_to(root) or not target.is_file():
            return None
        return target
    except OSError:
        return None


def remove_stored_file(base_dir: Path, relative_path: str | None) -> None:
    """删除某根目录内由 local_path 指向的文件；拒绝越界路径，失败仅记录日志。"""

    if not relative_path:
        return
    try:
        rel = Path(relative_path)
        if rel.is_absolute() or any(part == ".." for part in rel.parts):
            logger.error("拒绝删除根目录之外的路径 local_path=%r", relative_path)
            return
        root = base_dir.resolve()
        target = (root / rel).resolve()
        if target == root or not target.is_relative_to(root):
            logger.error("拒绝删除根目录之外的路径 local_path=%r", relative_path)
            return
        if target.is_file():
            target.unlink()
    except OSError:
        logger.exception("删除上传文件失败 local_path=%r", relative_path)


def _close_quietly(handle) -> None:
    if handle is not None:
        try:
            handle.close()
        except OSError:  # pragma: no cover - 极端 IO 错误
            logger.warning("关闭临时上传文件句柄失败", exc_info=True)


def _unlink_quietly(path: Path) -> None:
    try:
        if path.is_file():
            path.unlink()
    except OSError:  # pragma: no cover - 极端 IO 错误
        logger.warning("清理上传临时文件失败 path=%s", path, exc_info=True)


async def hash_remote_file(url: str, max_bytes: int, timeout_seconds: float) -> tuple[str, int]:
    """流式读取外链内容以计算 SHA-256 与字节数；内容不落盘、不信任其任何字节。"""

    headers = {"User-Agent": "YSM-Platform/0.1 (sha256-registration)"}
    timeout = httpx.Timeout(
        timeout_seconds,
        connect=min(timeout_seconds, 10.0),
        pool=min(timeout_seconds, 10.0),
    )
    hasher = hashlib.sha256()
    total = 0
    try:
        async with httpx.AsyncClient(follow_redirects=True, max_redirects=5, timeout=timeout) as client:
            async with client.stream("GET", url, headers=headers) as response:
                if response.status_code != 200:
                    raise RemoteHashError(f"远程地址返回 HTTP {response.status_code}，无法计算 SHA-256")
                declared = response.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > max_bytes:
                    raise RemoteHashError(f"远程文件超过大小上限 {max_bytes} 字节")
                async for chunk in response.aiter_bytes(CHUNK_SIZE):
                    total += len(chunk)
                    if total > max_bytes:
                        raise RemoteHashError(f"远程文件超过大小上限 {max_bytes} 字节")
                    hasher.update(chunk)
    except RemoteHashError:
        raise
    except httpx.TimeoutException as exc:
        logger.warning("远程哈希超时 url=%s", url)
        raise RemoteHashError("读取远程文件超时，无法计算 SHA-256；可手动填写 sha256_hash 与 file_size") from exc
    except httpx.HTTPError as exc:
        logger.warning("远程哈希请求失败 url=%s error=%s", url, type(exc).__name__)
        raise RemoteHashError(
            f"无法读取远程文件（{type(exc).__name__}），无法计算 SHA-256；可手动填写 sha256_hash 与 file_size"
        ) from exc
    if total == 0:
        raise RemoteHashError("远程文件为空，无法登记")
    return hasher.hexdigest(), total
