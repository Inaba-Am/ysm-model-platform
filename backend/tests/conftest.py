"""pytest 夹具：每个测试使用独立的临时 SQLite 数据库与上传目录。"""

from __future__ import annotations

import hashlib
import secrets
import shutil
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import User, utcnow  # noqa: E402
from app.security import hash_password  # noqa: E402

TEST_SECRET_KEY = secrets.token_urlsafe(48)
TEST_PASSWORD = "CorrectHorse#2026"
REMOTE_PAYLOAD = b"YES-REMOTE-MODEL-" + bytes(range(256)) * 12
HUGE_REMOTE_SIZE = 70 * 1024  # 大于测试配置的 max_upload_bytes (64 KiB)


@pytest.fixture()
def workdir():
    """测试专用临时目录：位于工作区内，避免依赖系统 tempfile 的权限行为。"""

    path = BACKEND_DIR / ".test_runs" / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=False)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


@pytest.fixture()
def settings(workdir: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{(workdir / 'test.db').as_posix()}",
        secret_key=TEST_SECRET_KEY,
        bcrypt_rounds=4,
        upload_dir=workdir / "uploads",
        storage_base_dir=workdir,
        max_upload_bytes=64 * 1024,
        remote_hash_enabled=True,
        remote_hash_timeout_seconds=5.0,
        # 测试环境显式启用开发测试登录；生产默认 false，密码登录与 dev-login 均关闭
        dev_test_login_enabled=True,
    )


@pytest.fixture()
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def add_user(app, client):
    """直接在数据库中创建账号（用于管理员 / 已激活作者等无法或无需走注册流程的场景）。"""

    def _add(
        username: str,
        role: str = "admin",
        password: str = TEST_PASSWORD,
        status: str = "active",
        minecraft_uuid: str | None = None,
        minecraft_name: str | None = None,
        verified: bool = True,
    ) -> int:
        with app.state.session_factory() as db:
            user = User(
                username=username.lower(),
                password_hash=hash_password(password, rounds=4),
                minecraft_uuid=minecraft_uuid,
                minecraft_name=minecraft_name,
                minecraft_verified_at=(utcnow() if verified and minecraft_uuid else None),
                role=role,
                status=status,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user.id

    return _add


@pytest.fixture()
def remote_server():
    """本地真实 HTTP 服务，用于验证外链自动计算 SHA-256 / 重定向 / 错误处理。"""

    payload = REMOTE_PAYLOAD
    huge = b"x" * HUGE_REMOTE_SIZE

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, headers: dict[str, str] | None = None):
            self.send_response(status)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self):  # noqa: N802 - http.server 约定
            if self.path == "/model.ysm":
                self._send(200, payload)
            elif self.path == "/redirect-to-model":
                self.send_response(302)
                self.send_header("Location", "/model.ysm")
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif self.path == "/huge":
                self._send(200, huge)
            else:
                self._send(404, b"not found")

        def log_message(self, fmt, *args):  # 静默测试日志
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield SimpleNamespace(
            base_url=f"http://127.0.0.1:{server.server_address[1]}",
            payload=payload,
            sha256=hashlib.sha256(payload).hexdigest(),
            huge_size=HUGE_REMOTE_SIZE,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
