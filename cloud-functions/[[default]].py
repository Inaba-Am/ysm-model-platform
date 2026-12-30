"""EdgeOne Pages Python 云函数入口（根级 catch-all，不剥离 /api 前缀）。

平台通过源码中的 FastAPI 框架实例标记识别入口；本文件是全仓唯一包含该字面标记的
入口文件。实际业务实现仍位于 backend/app/，本地开发与 EdgeOne 共用同一套装配函数，
不在云函数中重写业务逻辑。

EdgeOne 只自动打包 cloud-functions/ 目录内的辅助模块；本目录下的 backend/app 是与
backend/app 同步的部署镜像（scripts/sync_edgeone_backend.py），同时 edgeone.json 的
includeFiles 显式包含 backend/app/**、cloud-functions/backend/app/** 与 vendor 兜底副本。
本入口在导入 FastAPI / 后端前先检查并注入 boto3/botocore 的 docs 运行时子包。
"""

from __future__ import annotations

import atexit
import base64
import importlib
import importlib.util
import shutil
import sys
import tempfile
import zlib
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
_DOCS_STAGING_ROOT: Path | None = None
_STATIC_STAGING_ROOT: Path | None = None


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    for candidate in (
        SCRIPT_DIR,
        SCRIPT_DIR / "cloud-functions",
        SCRIPT_DIR.parent,
        SCRIPT_DIR.parent / "cloud-functions",
        SCRIPT_DIR.parent.parent,
        Path.cwd(),
        Path.cwd() / "cloud-functions",
        Path.cwd().parent,
    ):
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved not in roots:
            roots.append(resolved)
    return roots


def _bootstrap_log(message: str) -> None:
    print(f"[edgeone-bootstrap] {message}", flush=True)


def _find_vendor_runtime_docs(vendor_dirname: str) -> Path | None:
    for root in _candidate_roots():
        for rel in (("vendor", vendor_dirname), ("cloud-functions", "vendor", vendor_dirname)):
            candidate = root.joinpath(*rel, "runtime_docs")
            if (candidate / "__init__.py").is_file():
                return candidate
    return None


def _materialize_docs(package_name: str, vendor_docs: Path) -> Path | None:
    """把非 docs 命名的 vendor/runtime_docs 复制到临时目录的 <pkg>/docs。

    EdgeOne 构建器可能裁剪名为 docs 的目录（包括安装依赖与 includeFiles 中的 docs）；
    vendor 文件以 runtime_docs 命名随函数打包，运行时再临时物化为可被 Python
    ``<pkg>.docs`` 子模块导入的目录结构；仅使用 /tmp 临时空间，进程退出时清理。
    """

    global _DOCS_STAGING_ROOT
    try:
        if _DOCS_STAGING_ROOT is None:
            _DOCS_STAGING_ROOT = Path(tempfile.mkdtemp(prefix="yes-edgeone-docs-"))
            atexit.register(shutil.rmtree, str(_DOCS_STAGING_ROOT), ignore_errors=True)
        search_root = _DOCS_STAGING_ROOT / package_name
        target = search_root / "docs"
        if not target.is_dir():
            search_root.mkdir(parents=True, exist_ok=True)
            shutil.copytree(vendor_docs, target)
        return search_root
    except OSError as exc:
        _bootstrap_log(f"package={package_name} docs_staging_failed={type(exc).__name__}")
        return None


def _ensure_optional_dependency_docs() -> None:
    """在导入 FastAPI / 后端前运行：只补齐缺失的 botocore.docs / boto3.docs。

    boto3 1.35.99 的 __init__ 会立即访问 boto3.docs，因此缺失时必须以扩展后的
    搜索路径预加载完整 boto3 包；若安装包自带 docs 则完全跳过，不改变正常导入行为。
    """

    _bootstrap_log("starting dependency docs check")
    for package_name, vendor_dirname in (("botocore", "botocore_extra"), ("boto3", "boto3_extra")):
        try:
            spec = importlib.util.find_spec(package_name)
        except (ImportError, ValueError, AttributeError):
            spec = None
        if spec is None or spec.submodule_search_locations is None:
            _bootstrap_log(f"package={package_name} installed=false")
            continue
        loaded_package = sys.modules.get(package_name)
        search_locations = (
            list(loaded_package.__path__)
            if loaded_package is not None and hasattr(loaded_package, "__path__")
            else list(spec.submodule_search_locations)
        )
        if any((Path(location) / "docs" / "__init__.py").is_file() for location in search_locations):
            _bootstrap_log(f"package={package_name} installed_docs=present injected=not_needed")
            continue
        vendor_docs = _find_vendor_runtime_docs(vendor_dirname)
        if vendor_docs is None:
            _bootstrap_log(f"package={package_name} installed_docs=missing vendor_found=false injected=false")
            continue
        _bootstrap_log(f"package={package_name} installed_docs=missing vendor_found=true vendor_path={vendor_docs}")
        search_root = _materialize_docs(package_name, vendor_docs)
        if search_root is None:
            _bootstrap_log(f"package={package_name} injected=false")
            continue
        if loaded_package is not None:
            if hasattr(loaded_package, "__path__") and str(search_root) not in loaded_package.__path__:
                loaded_package.__path__.append(str(search_root))
            _bootstrap_log(f"package={package_name} injected=true search_root={search_root} mode=existing_module")
            continue
        try:
            spec.submodule_search_locations = list(search_locations) + [str(search_root)]
            module = importlib.util.module_from_spec(spec)
            sys.modules[package_name] = module
            if spec.loader is None:
                raise ImportError("module spec loader missing")
            spec.loader.exec_module(module)
            _bootstrap_log(f"package={package_name} injected=true search_root={search_root} mode=preload")
        except Exception as exc:
            sys.modules.pop(package_name, None)
            _bootstrap_log(f"package={package_name} injected=false preload_failed={type(exc).__name__}: {exc}")


# 方向 A：在任何可能触发 boto3/botocore 导入的语句之前执行（甚至早于 FastAPI 导入）
_ensure_optional_dependency_docs()

from fastapi import FastAPI  # noqa: E402


def _load_backend_main():
    roots = _candidate_roots()
    for root in roots:
        if (root / "backend" / "app" / "main.py").is_file():
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            return importlib.import_module("backend.app.main")
    for root in roots:
        if (root / "app" / "main.py").is_file():
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            return importlib.import_module("app.main")
    raise RuntimeError(
        "无法定位 backend/app/main.py；请确认 edgeone.json 的 cloudFunctions.python.includeFiles "
        "已包含 backend/app 源码或 cloud-functions/backend/app 部署镜像"
    )


_backend_main = _load_backend_main()
_bootstrap_log(f"backend_loaded=true static_dir={getattr(_backend_main, 'STATIC_DIR', '')}")


def _has_static_assets(directory: Path) -> bool:
    return all(
        (directory / name).is_file()
        for name in ("index.html", "app.js", "styles.css", "cover-placeholder.svg")
    )


def _find_static_bundle() -> Path | None:
    for root in _candidate_roots():
        for rel in (("vendor", "edgeone_static_bundle.py"), ("cloud-functions", "vendor", "edgeone_static_bundle.py")):
            candidate = root.joinpath(*rel)
            if candidate.is_file():
                return candidate
    return None


def _materialize_static_assets() -> Path | None:
    """从纯 Python 辅助模块还原 /admin 静态文件到临时目录。

    EdgeOne Python 打包只可靠复制 cloud-functions 内 .py 辅助模块；即使构建产物中没有
    任何非 .py 静态文件（或 static 目录为空），也能通过 vendor/edgeone_static_bundle.py
    在冷启动时把 index.html / app.js / styles.css / cover-placeholder.svg 写入 /tmp 并挂载。
    """

    global _STATIC_STAGING_ROOT
    bundle_path = _find_static_bundle()
    if bundle_path is None:
        _bootstrap_log("static_bundle_found=false materialized=false")
        return None
    try:
        if _STATIC_STAGING_ROOT is None:
            _STATIC_STAGING_ROOT = Path(tempfile.mkdtemp(prefix="yes-edgeone-static-"))
            atexit.register(shutil.rmtree, str(_STATIC_STAGING_ROOT), ignore_errors=True)
        if _has_static_assets(_STATIC_STAGING_ROOT):
            _bootstrap_log(f"static_bundle_found=true materialized=true static_dir={_STATIC_STAGING_ROOT} mode=reused")
            return _STATIC_STAGING_ROOT
        spec = importlib.util.spec_from_file_location("edgeone_static_bundle", bundle_path)
        if spec is None or spec.loader is None:
            raise ImportError("static bundle loader missing")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assets = getattr(module, "ASSETS", None)
        if not isinstance(assets, dict) or not assets:
            raise ValueError("static bundle ASSETS empty")
        for relative_name, payload in assets.items():
            relative = Path(str(relative_name))
            if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
                continue
            destination = _STATIC_STAGING_ROOT / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(zlib.decompress(base64.b64decode(str(payload))))
        if _has_static_assets(_STATIC_STAGING_ROOT):
            _bootstrap_log(
                f"static_bundle_found=true bundle_path={bundle_path} materialized=true "
                f"static_dir={_STATIC_STAGING_ROOT} files={len(assets)}"
            )
            return _STATIC_STAGING_ROOT
        _bootstrap_log(f"static_bundle_found=true bundle_path={bundle_path} materialized=false")
        return None
    except Exception as exc:
        _bootstrap_log(f"static_bundle_found=true materialize_failed={type(exc).__name__}: {exc}")
        return None


def _ensure_static_dir() -> None:
    default = Path(getattr(_backend_main, "STATIC_DIR", ""))
    if _has_static_assets(default):
        _bootstrap_log(f"static_dir_source=package_default static_dir={default}")
        return
    for root in _candidate_roots():
        for rel in (
            ("backend", "app", "static"),
            ("cloud-functions", "backend", "app", "static"),
            ("app", "static"),
        ):
            candidate = root.joinpath(*rel)
            if _has_static_assets(candidate):
                _backend_main.STATIC_DIR = candidate
                _bootstrap_log(f"static_dir_source=package_fallback static_dir={candidate}")
                return
    materialized = _materialize_static_assets()
    if materialized is not None:
        _backend_main.STATIC_DIR = materialized
        _bootstrap_log(f"static_dir_source=python_bundle static_dir={materialized}")
        return
    _bootstrap_log(f"static_dir_source=missing default={default}")


_ensure_static_dir()
_bootstrap_log(f"entry_ready=true static_dir={getattr(_backend_main, 'STATIC_DIR', '')}")

app = FastAPI(
    title=_backend_main.APP_TITLE,
    description=_backend_main.APP_DESCRIPTION,
    version=_backend_main.APP_VERSION,
    lifespan=_backend_main.app_lifespan,
)
_backend_main.configure_app(app)
