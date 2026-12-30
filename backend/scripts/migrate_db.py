"""Neon / PostgreSQL（或本地 SQLite）数据库迁移入口。

线上首次部署或升级时，用 Neon Direct 连接串（DATABASE_URL_UNPOOLED）执行一次：

    cd backend
    DATABASE_URL_UNPOOLED="postgresql://<user>:<password>@<direct-host>/<db>?sslmode=require" \
        .venv/Scripts/python.exe scripts/migrate_db.py

也可使用 ``python -m app.cli migrate-db``。脚本只调用 init_database（可重复执行），
不依赖 pooled 的 DATABASE_URL，不会打印任何连接串 / 密码。
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main(["migrate-db"]))
