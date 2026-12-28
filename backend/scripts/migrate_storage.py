#!/usr/bin/env python
"""上传模型文件存储迁移脚本（本地运维 / 管理员后台迁移按钮使用同一服务）。

用途：
  1. 不传 --target：把旧版 UPLOAD_DIR 下的裸文件名上传统一迁移进当前生效 storage_root/models/，
     并把数据库 local_path 更新为相对路径（适用于升级前的本地数据，例如 backend/data/uploads）。
  2. 传 --target <目录>：把全部 source_type=upload 的模型迁移到新的 storage_root 并切换配置。

流程：复制到目标目录 → SHA-256 / 字节数校验 → 单事务更新 local_path 与 storage_root → 提交切换。
外链模型不迁移；旧目录文件只复制不删除；任何失败回滚数据库、保留旧配置与原文件。

用法（在 backend 目录，读取 backend/.env 与环境变量）：
    .venv\\Scripts\\python.exe scripts\\migrate_storage.py
    .venv\\Scripts\\python.exe scripts\\migrate_storage.py --target D:\\YESData\\storage
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import load_settings  # noqa: E402
from app.database import build_engine, build_session_factory, init_database  # noqa: E402
from app.services.settings_service import ensure_default_settings  # noqa: E402
from app.services.storage_config import StorageConfigError  # noqa: E402
from app.services.storage_migration import StorageMigrationError, migrate_storage  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="安全迁移 YES 平台上传模型文件到 storage_root（复制→校验→更新数据库→切换配置）")
    parser.add_argument("--target", default=None, help="新的 storage_root 目录（绝对路径，或相对 backend 的路径）；省略则迁移到当前生效根目录以收养旧版 UPLOAD_DIR 文件")
    args = parser.parse_args(argv)

    settings = load_settings()
    engine = build_engine(settings)
    try:
        init_database(engine)
        session_factory = build_session_factory(engine)
        with session_factory() as db:
            ensure_default_settings(db)
            try:
                result = migrate_storage(db, settings, args.target)
            except StorageConfigError as exc:
                print(f"[FAIL] storage_root 校验失败：{exc}", file=sys.stderr)
                return 2
            except StorageMigrationError as exc:
                print(f"[FAIL] 迁移失败，旧配置与全部原文件保持不变：{exc}", file=sys.stderr)
                return 1
        print("存储迁移成功。")
        print(f"  原存储根目录：{result.previous_root}")
        print(f"  新存储根目录：{result.new_root}")
        print(f"  上传模型总数：{result.files_total}（外链模型不迁移）")
        print(f"  已复制并校验：{result.files_copied} 个，{result.bytes_copied} 字节")
        print(f"  复用已存在且校验通过的文件：{result.files_reused} 个")
        print(f"  其中旧版 UPLOAD_DIR 裸文件名迁移：{result.legacy_migrated} 个")
        print(f"  旧目录副本是否保留：{'是（未删除任何原文件）' if result.old_files_retained else '否'}")
        print(f"  说明：{result.message}")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
