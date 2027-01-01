#!/usr/bin/env python
"""仅本地 / 测试环境：创建固定密码的测试账号，方便在 Minecraft API 审批前走完整流程。

创建（已存在则默认跳过，不覆盖现有账号密码）：
  admin        / YesAdmin#2026  / role=admin  / 无 Minecraft UUID（保留现有管理员）
  test_author  / YesAuthor#2026 / role=author / UUID 22222222-2222-4222-8222-222222222222（已验证）
  test_player  / YesPlayer#2026 / role=player / UUID 11111111-1111-4111-8111-111111111111（已验证）

生产部署禁止使用这些固定密码：应修改 / 删除测试账号，并保持
SEED_TEST_ACCOUNTS=false（默认）。

用法（在 backend 目录，读取 backend/.env 与环境变量）：
    .venv\\Scripts\\python.exe scripts\\seed_test_accounts.py
    .venv\\Scripts\\python.exe scripts\\seed_test_accounts.py --reset-passwords
    .venv\\Scripts\\python.exe scripts\\seed_test_accounts.py --database-url sqlite:///.../yes.db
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
from app.services.test_accounts import public_test_account_rows, seed_test_accounts  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="创建 / 重置 YSM 模型授权平台本地测试账号（禁止用于生产）")
    parser.add_argument("--database-url", default=None, help="可选：覆盖 DATABASE_URL")
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="把已存在的 test_author / test_player 重置为文档测试密码（不会改动现有 admin）",
    )
    args = parser.parse_args(argv)
    settings = load_settings(**({"database_url": args.database_url} if args.database_url else {}))
    engine = build_engine(settings)
    try:
        init_database(engine)
        session_factory = build_session_factory(engine)
        with session_factory() as db:
            ensure_default_settings(db)
            result = seed_test_accounts(db, settings, reset_passwords=args.reset_passwords)
        print("本地测试账号种子处理完成（生产环境禁止使用固定测试密码；设置 DEV_TEST_LOGIN_ENABLED=true 后可在登录页用 TestAdmin / TestAuthor / TestUser 按钮登录）。")
        print(f"  新建：{', '.join(result['created']) or '无'}")
        print(f"  重置为测试值：{', '.join(result['updated']) or '无'}")
        print(f"  已存在跳过：{', '.join(result['skipped']) or '无'}")
        for row in public_test_account_rows():
            print(
                "  {label} → {username} / {password} / role={role} / uuid={uuid}".format(
                    label=row["label"],
                    username=row["username"],
                    password=row["password"],
                    role=row["role"],
                    uuid=row["minecraft_uuid"] or "（无）",
                )
            )
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
