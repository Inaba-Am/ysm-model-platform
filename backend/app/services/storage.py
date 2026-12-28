"""模型文件落盘与远程 SHA-256 计算。"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import UploadFile

from .storage_config import MANAGED_PREFIXES

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024
_EXT_RE = re.compile(r"^\.[a-z0-9]{1,10}$")


class StorageError(Exception):
    """可安全展示给调用方的存储/下载错误。"""


class EmptyUploadError(StorageError):
    pass


class UploadTooLargeError(StorageError):
    pass


class RemoteHashError(StorageError):
    pass


@dataclass(frozen=True)
class StoredUpload:
    stored_name: str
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

    headers = {"User-Agent": "YES-Model-Platform/0.1 (sha256-registration)"}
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
