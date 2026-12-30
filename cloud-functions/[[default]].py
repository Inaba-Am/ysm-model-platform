"""EdgeOne Pages Python 云函数入口（根级 catch-all，不剥离 /api 前缀）。

平台通过源码中的 FastAPI 框架实例标记识别入口；本文件是全仓唯一包含该字面标记的
入口文件。实际业务实现仍位于 backend/app/，本地开发与 EdgeOne 共用同一套装配函数，
不在云函数中重写业务逻辑。

EdgeOne 只自动打包 cloud-functions/ 目录内的辅助模块；本目录下的 backend/app 是与
backend/app 同步的部署镜像（scripts/sync_edgeone_backend.py），同时 edgeone.json 的
includeFiles 显式包含 backend/app/** 与 cloud-functions/backend/app/**（含静态资源）。
本入口在常见构建目录布局中定位 backend/app/main.py，并兼容被扁平为 app/main.py 的情况。
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from fastapi import FastAPI

SCRIPT_DIR = Path(__file__).resolve().parent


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


def _ensure_optional_dependency_docs() -> None:
    """EdgeOne 依赖打包可能裁剪 boto3/botocore 的 docs 子包；缺失时挂载随函数打包的 1.35.99 运行库副本。

    正常情况下安装的包自带 docs 时直接返回；只有 ImportError 时才启用
    vendor/botocore_extra 或 vendor/boto3_extra（这些目录本身不含包的 __init__.py，
    不会覆盖完整包，只追加到对应包的 __path__ 供 ``import <pkg>.docs`` 解析）。
    """

    for package_name, vendor_dirname in (("botocore", "botocore_extra"), ("boto3", "boto3_extra")):
        try:
            spec = importlib.util.find_spec(package_name)
        except (ImportError, ValueError, AttributeError):
            continue
        if spec is None or spec.submodule_search_locations is None:
            continue
        loaded_package = sys.modules.get(package_name)
        search_locations = (
            list(loaded_package.__path__)
            if loaded_package is not None and hasattr(loaded_package, "__path__")
            else list(spec.submodule_search_locations)
        )
        if any((Path(location) / "docs" / "__init__.py").is_file() for location in search_locations):
            continue
        vendor_path: str | None = None
        for root in _candidate_roots():
            found = False
            for rel in (("vendor", vendor_dirname), ("cloud-functions", "vendor", vendor_dirname)):
                candidate = root.joinpath(*rel)
                if not (candidate / "docs" / "__init__.py").is_file():
                    continue
                vendor_path = str(candidate)
                found = True
                break
            if found:
                break
        if vendor_path is None:
            continue
        if loaded_package is not None:
            if hasattr(loaded_package, "__path__") and vendor_path not in loaded_package.__path__:
                loaded_package.__path__.append(vendor_path)
            continue
        # boto3 的 __init__ 会在导入时立刻访问 boto3.docs；必须在执行包体前把 vendor
        # 目录放入模块 __path__，因此手动 module_from_spec + exec_module 预加载。
        spec.submodule_search_locations = list(search_locations) + [vendor_path]
        module = importlib.util.module_from_spec(spec)
        sys.modules[package_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(package_name, None)
            raise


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
        "已包含 backend/app 源码与静态资源"
    )



_ensure_optional_dependency_docs()
_backend_main = _load_backend_main()


def _ensure_static_dir() -> None:
    default = Path(getattr(_backend_main, "STATIC_DIR", ""))
    if default.is_dir():
        return
    for root in _candidate_roots():
        for rel in (
            ("backend", "app", "static"),
            ("cloud-functions", "backend", "app", "static"),
            ("app", "static"),
        ):
            candidate = root.joinpath(*rel)
            if candidate.is_dir():
                _backend_main.STATIC_DIR = candidate
                return


_ensure_static_dir()

app = FastAPI(
    title=_backend_main.APP_TITLE,
    description=_backend_main.APP_DESCRIPTION,
    version=_backend_main.APP_VERSION,
    lifespan=_backend_main.app_lifespan,
)
_backend_main.configure_app(app)
