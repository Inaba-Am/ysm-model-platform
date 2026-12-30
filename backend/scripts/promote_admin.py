"""安全一次性管理员提升 / 数据库修复脚本。

只提升已存在、已验证且 status=active 的指定 Minecraft UUID 账号；不创建账号、
不恢复 disabled / deleted / pending 账号、不修改密码或 OAuth 配置。线上修复时优先设置
Neon Direct 连接串 DATABASE_URL_UNPOOLED（未设置回退 DATABASE_URL）：

    cd backend
    DATABASE_URL_UNPOOLED="postgresql://<user>:<password>@<direct-host>/<database>?sslmode=require" \
        .venv/Scripts/python.exe scripts/promote_admin.py --minecraft-uuid <uuid>

或使用环境变量 BOOTSTRAP_ADMIN_MINECRAFT_UUID 后直接运行脚本 / ``python -m app.cli promote-admin``。
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main(["promote-admin", *sys.argv[1:]]))
