"""本地开发启动入口（仓库根目录）：

    uvicorn main:app --reload

默认读取 backend/.env：未设置 DATABASE_URL 时使用 backend/data/yes.db（SQLite），
未配置 R2_* 时使用本地 backend/storage/。线上 EdgeOne 入口是 cloud-functions/[[default]].py；
本文件不包含 FastAPI 框架实例的源码识别标记，不会被平台注册为云函数。
"""

from __future__ import annotations

from backend.app.main import app

__all__ = ["app"]
