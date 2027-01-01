#!/usr/bin/env python
"""阶段一增量数据库迁移脚本（可重复执行，不删除已有数据）。

做什么：
  - 建新表：model_versions（模型版本记录）、notifications（站内通知）、client_tokens（独立客户端令牌）
  - 给 users / models / authorizations 增量补列：软删除、公开状态、版本、更新时间、"
    封面、删除/撤销缓冲与清理时间等
  - 把旧数据回填为安全默认：is_public=false（旧模型不会突然公开）、version='未标注'、
    status=active、updated_at=created_at，并为每个已有模型补一条当前版本快照
  - 不修改 Microsoft OAuth / 存储设置 / API Key / 账号密码等已有数据

用法（在 backend 目录，读取 backend/.env 与环境变量):
    .venv\\Scripts\\python.exe scripts\\migrate_phase2.py
    .venv\\Scripts\\python.exe scripts\\migrate_phase2.py --database-url sqlite:///.../yes.db
    .venv\\Scripts\\python.exe scripts\\migrate_phase2.py --cleanup
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402

from app.config import load_settings  # noqa: E402
from app.database import build_engine, build_session_factory, init_database  # noqa: E402
from app.models import Authorization, ClientToken, Model, ModelVersion, Notification, User  # noqa: E402
from app.services.lifecycle import run_cleanup  # noqa: E402
from app.services.settings_service import ensure_default_settings  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="YSM 模型授权平台阶段一增量数据库迁移（保留所有现有数据）")
    parser.add_argument("--database-url", default=None, help="可选：覆盖 DATABASE_URL（默认读取 backend/.env / 环境变量）")
    parser.add_argument("--cleanup", action="store_true", help="迁移完成后立即执行一次到期软删除/旧版本清理")
    args = parser.parse_args(argv)

    settings = load_settings(**({"database_url": args.database_url} if args.database_url else {}))
    engine = build_engine(settings)
    try:
        init_database(engine)
        session_factory = build_session_factory(engine)
        with session_factory() as db:
            ensure_default_settings(db)
            counts = {
                "users": db.scalar(select(func.count()).select_from(User)) or 0,
                "models": db.scalar(select(func.count()).select_from(Model)) or 0,
                "authorizations": db.scalar(select(func.count()).select_from(Authorization)) or 0,
                "model_versions": db.scalar(select(func.count()).select_from(ModelVersion)) or 0,
                "notifications": db.scalar(select(func.count()).select_from(Notification)) or 0,
                "client_tokens": db.scalar(select(func.count()).select_from(ClientToken)) or 0,
            }
            cleanup = None
            if args.cleanup:
                cleanup = run_cleanup(db, settings)
        print("阶段一增量迁移完成（可重复执行，未删除任何已有账号 / 模型 / 授权 / 配置）。")
        print(
            "  数据统计：用户 {users} · 模型 {models} · 授权 {authorizations} · "
            "版本记录 {model_versions} · 通知 {notifications} · 客户端令牌 {client_tokens}".format(**counts)
        )
        print("  旧模型默认：is_public=false、version='未标注'、status=active；已有模型已补当前版本快照。")
        if cleanup is not None:
            print(f"  到期清理：{cleanup}")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
