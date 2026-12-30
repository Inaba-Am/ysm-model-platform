"""管理员可配置的文件存储根目录：规范化、安全校验、固定子目录与容量信息。

storage_root 保存在 system_settings；数据库文件路径仍由 DATABASE_URL 部署配置控制，
不在后台修改。
"""

from __future__ import annotations

import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import BACKEND_DIR, Settings
from .settings_service import DEFAULT_STORAGE_ROOT, STORAGE_ROOT, get_text_setting

MODELS_DIR = "models"
COVERS_DIR = "covers"
TMP_DIR = "tmp"
FIXED_SUBDIRS = (MODELS_DIR, COVERS_DIR, TMP_DIR)
MANAGED_PREFIXES = (f"{MODELS_DIR}/", f"{COVERS_DIR}/")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

APP_DIR = (BACKEND_DIR / "app").resolve()
STATIC_DIR = (APP_DIR / "static").resolve()


class StorageConfigError(ValueError):
    """storage_root 不合法、不可创建或不可写。消息可直接展示给管理员。"""


@dataclass(frozen=True)
class StorageConfig:
    configured_root: str
    effective_root: Path
    available_bytes: int | None
    used_bytes: int


def _norm(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _same_path(a: Path, b: Path) -> bool:
    return _norm(a) == _norm(b)


def _is_same_or_inside(child: Path, parent: Path) -> bool:
    child_n, parent_n = _norm(child), _norm(parent)
    if child_n == parent_n:
        return True
    try:
        return os.path.commonpath([child_n, parent_n]) == parent_n
    except ValueError:
        # 不同盘符 / 不同 UNC 共享
        return False


def _protected_tree_dirs() -> list[tuple[Path, str]]:
    """禁止指向或位于其内部的系统关键目录 / 应用源码 / 公开静态目录。"""

    dirs: list[tuple[Path, str]] = [
        (APP_DIR, "应用源码目录（含 Web 静态资源）"),
        (STATIC_DIR, "Web 公开静态目录 app/static"),
        ((BACKEND_DIR / ".venv").resolve(), "Python 虚拟环境目录"),
    ]
    home = Path.home()
    if os.name == "nt":
        env = os.environ
        system_drive = env.get("SystemDrive") or "C:"
        for raw, label in [
            (env.get("SystemRoot") or env.get("windir") or f"{system_drive}\\Windows", "Windows 系统目录"),
            (env.get("ProgramFiles") or f"{system_drive}\\Program Files", "Program Files 系统程序目录"),
            (env.get("ProgramFiles(x86)") or f"{system_drive}\\Program Files (x86)", "Program Files (x86) 系统程序目录"),
            (env.get("ProgramData") or f"{system_drive}\\ProgramData", "ProgramData 系统数据目录"),
            (f"{system_drive}\\Boot", "Boot 启动目录"),
            (f"{system_drive}\\Recovery", "Recovery 恢复目录"),
            (f"{system_drive}\\System Volume Information", "System Volume Information"),
            (f"{system_drive}\\$Recycle.Bin", "$Recycle.Bin 回收站"),
            (str(home / ".ssh"), "SSH 密钥目录"),
            (str(home / ".gnupg"), "GnuPG 密钥目录"),
        ]:
            try:
                dirs.append((Path(raw).resolve(strict=False), label))
            except OSError:
                continue
    else:
        for raw, label in [
            ("/etc", "系统配置目录 /etc"),
            ("/bin", "系统二进制目录 /bin"),
            ("/sbin", "系统二进制目录 /sbin"),
            ("/usr", "系统程序目录 /usr"),
            ("/boot", "启动目录 /boot"),
            ("/dev", "设备目录 /dev"),
            ("/proc", "内核接口目录 /proc"),
            ("/sys", "内核接口目录 /sys"),
            ("/lib", "系统库目录 /lib"),
            ("/lib64", "系统库目录 /lib64"),
            ("/run", "运行时目录 /run"),
            ("/root", "root 主目录"),
            (str(home / ".ssh"), "SSH 密钥目录"),
            (str(home / ".gnupg"), "GnuPG 密钥目录"),
        ]:
            dirs.append((Path(raw).resolve(strict=False), label))
    return dirs


def _protected_exact_dirs() -> list[tuple[Path, str]]:
    """本身禁止作为存储根，但允许在其下新建独立子目录的顶层位置。"""

    dirs: list[tuple[Path, str]] = [
        (BACKEND_DIR.resolve(), "backend 项目目录本身（请使用其下的独立子目录，如默认 ./storage）"),
        (Path.home().resolve(), "用户主目录本身（请使用其下的独立子目录）"),
    ]
    if os.name == "nt":
        system_drive = os.environ.get("SystemDrive") or "C:"
        dirs.append((Path(f"{system_drive}\\Users").resolve(strict=False), "Users 用户目录根"))
    else:
        for raw, label in [("/home", "用户目录根 /home"), ("/Users", "用户目录根 /Users"), ("/var", "系统可变数据根 /var"), ("/opt", "软件目录根 /opt"), ("/srv", "服务数据根 /srv")]:
            dirs.append((Path(raw).resolve(strict=False), label))
    return dirs


def _check_not_protected(path: Path) -> None:
    if path.parent == path:
        raise StorageConfigError("storage_root 不能指向文件系统根目录或磁盘根目录")
    for protected, label in _protected_tree_dirs():
        if _is_same_or_inside(path, protected):
            raise StorageConfigError(f"storage_root 不能指向或位于受保护目录内：{label}")
    for protected, label in _protected_exact_dirs():
        if _same_path(path, protected):
            raise StorageConfigError(f"storage_root 不能直接指向：{label}")


def resolve_storage_root_path(raw: str | None, base_dir: Path) -> Path:
    """纯路径规范化：去掉首尾空白、拒绝穿越片段、相对路径锚定 base_dir、解析符号链接。"""

    text = (raw if raw is not None else "").strip()
    if not text:
        text = DEFAULT_STORAGE_ROOT
    if _CONTROL_RE.search(text):
        raise StorageConfigError("storage_root 不能包含控制字符或 NUL")
    if text == "~" or text.startswith(("~/", "~\\")):
        raise StorageConfigError("storage_root 不使用 ~ 简写，请填写相对 backend 的路径或绝对路径")
    try:
        candidate = Path(text)
    except (OSError, ValueError) as exc:
        raise StorageConfigError("storage_root 不是合法路径") from exc
    if any(part == ".." for part in candidate.parts):
        raise StorageConfigError("storage_root 不允许包含 .. 路径穿越片段")
    if not candidate.is_absolute():
        candidate = Path(base_dir) / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise StorageConfigError(f"无法规范化 storage_root：{exc}") from exc
    if not str(resolved).strip():
        raise StorageConfigError("storage_root 规范化结果为空")
    return resolved


def _probe_writable(directory: Path) -> None:
    probe = directory / f".yes-write-test-{uuid.uuid4().hex}"
    try:
        with open(probe, "xb") as handle:
            handle.write(b"yes-storage-write-probe")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        raise StorageConfigError(f"存储目录不可写：{directory}（{exc.strerror or type(exc).__name__}）") from exc
    try:
        probe.unlink()
    except OSError as exc:
        raise StorageConfigError(f"存储目录无法删除写入探测文件：{directory}（{exc.strerror or type(exc).__name__}）") from exc


def validate_and_prepare_storage_root(raw: str | None, settings: Settings) -> Path:
    """保存 storage_root 时的完整校验：规范化、受保护目录、自动创建、固定子目录、可写探测。"""

    target = resolve_storage_root_path(raw, settings.storage_base_dir)
    _check_not_protected(target)
    try:
        if target.exists() and not target.is_dir():
            raise StorageConfigError(f"storage_root 已存在但不是目录：{target}")
        target.mkdir(parents=True, exist_ok=True)
        # 创建后重新 resolve，防止路径上的符号链接 / junction 指向受保护位置
        target = target.resolve(strict=True)
    except StorageConfigError:
        raise
    except OSError as exc:
        raise StorageConfigError(f"无法创建存储根目录 {target}：{exc.strerror or type(exc).__name__}") from exc
    _check_not_protected(target)
    for name in FIXED_SUBDIRS:
        sub = target / name
        try:
            if sub.exists() or sub.is_symlink():
                if not sub.is_dir():
                    raise StorageConfigError(f"固定子目录 {name} 已存在但不是目录：{sub}")
                resolved_sub = sub.resolve(strict=True)
                if _norm(resolved_sub) != _norm(target / name):
                    raise StorageConfigError(f"固定子目录 {name} 不能是符号链接或重定向到其他位置：{sub}")
            else:
                sub.mkdir()
        except StorageConfigError:
            raise
        except OSError as exc:
            raise StorageConfigError(f"无法创建固定子目录 {sub}：{exc.strerror or type(exc).__name__}") from exc
        _probe_writable(sub)
    _probe_writable(target)
    return target


def ensure_storage_layout(root: Path) -> None:
    """启动 / 上传时确保当前根目录与固定子目录可用。参数是已解析的根目录。"""

    root = root.resolve(strict=False)
    _check_not_protected(root)
    try:
        root.mkdir(parents=True, exist_ok=True)
        root = root.resolve(strict=True)
    except OSError as exc:
        raise StorageConfigError(f"无法创建存储根目录 {root}：{exc.strerror or type(exc).__name__}") from exc
    for name in FIXED_SUBDIRS:
        sub = root / name
        try:
            if sub.exists() and not sub.is_dir():
                raise StorageConfigError(f"固定子目录 {name} 已存在但不是目录：{sub}")
            if not sub.exists():
                sub.mkdir(parents=True, exist_ok=True)
            if _norm(sub.resolve(strict=True)) != _norm(root / name):
                raise StorageConfigError(f"固定子目录 {name} 不能指向其他位置：{sub}")
        except OSError as exc:
            raise StorageConfigError(f"无法准备固定子目录 {sub}：{exc.strerror or type(exc).__name__}") from exc


def _available_bytes(root: Path) -> int | None:
    try:
        return int(shutil.disk_usage(root).free)
    except OSError:
        return None


def _used_bytes(root: Path) -> int:
    total = 0
    for name in (MODELS_DIR, COVERS_DIR):
        base = root / name
        if not base.is_dir():
            continue
        try:
            for entry in base.rglob("*"):
                if entry.is_file():
                    try:
                        total += entry.stat().st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def get_storage_config(db: Session, settings: Settings) -> StorageConfig:
    configured = get_text_setting(db, STORAGE_ROOT, DEFAULT_STORAGE_ROOT).strip() or DEFAULT_STORAGE_ROOT
    effective = resolve_storage_root_path(configured, settings.storage_base_dir)
    return StorageConfig(
        configured_root=configured,
        effective_root=effective,
        available_bytes=_available_bytes(effective),
        used_bytes=_used_bytes(effective),
    )
