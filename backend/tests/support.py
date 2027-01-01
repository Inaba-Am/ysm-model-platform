"""测试共用的 HTTP 小工具。"""

from __future__ import annotations

import struct

from fastapi.testclient import TestClient

PASSWORD = "CorrectHorse#2026"
NEW_PASSWORD = "AnotherStrong#Pass9"

PLAYER1_UUID = "123e4567-e89b-12d3-a456-426614174000"
PLAYER2_UUID = "223e4567-e89b-12d3-a456-426614174001"
PLAYER3_UUID = "323e4567-e89b-12d3-a456-426614174002"
AUTHOR_UUID = "423e4567-e89b-12d3-a456-426614174003"
GHOST_UUID = "523e4567-e89b-12d3-a456-426614174004"


def login(client: TestClient, username: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def confirmation(name_or_id: str = "", *, immediate: bool = True) -> dict:
    """统一删除确认载荷：confirm=true + 对象名称/ID + （立即操作时）立即确认勾选。"""

    return {
        "confirm": True,
        "confirm_text": str(name_or_id),
        "acknowledge_immediate": immediate,
    }


def login_token(client: TestClient, username: str, password: str = PASSWORD) -> str:
    response = login(client, username, password)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def make_ysm(payload: bytes = b"", *, version: int = 2) -> bytes:
    """生成结构合法的 YSGP v1/v2 测试模型文件（头部 24 字节 + 任意负载）。"""

    assert version in (1, 2)
    return b"YSGP" + version.to_bytes(4, "big") + b"\x00" * 16 + payload


def make_ysm_v3(payload: bytes = b"", *, fmt: int = 26) -> bytes:
    """生成结构合法的 YSGP v3 测试模型文件（BOM 文本头 + NUL + LE crypto 3 + 尾部 64 字节）。"""

    header = "\ufeffYSGP\n<format>{}</format>\n<crypto>3</crypto>\n".format(fmt).encode("utf-8")
    return header + b"\x00" + struct.pack("<I", 3) + payload + b"\x00" * 64


def make_png() -> bytes:
    """最小 PNG 文件头（平台只检查魔数与 IHDR 结构，不实际解码图片）。"""

    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", 1, 1)
        + b"\x08\x06\x00\x00\x00"
        + b"\x00\x00\x00\x00"
    )


def ysm_bytes(content: bytes) -> bytes:
    """旧测试中的任意 content 现需包进合法 YSGP 容器；哈希/大小以实际入库字节为准。"""

    if content.startswith((b"YSGP", b"\xef\xbb\xbfYSGP")):
        return content
    return make_ysm(content)


def upload_model(
    client: TestClient,
    token: str,
    name: str,
    content: bytes,
    filename: str = "model.ysm",
    *,
    is_public: bool = False,
    version: str | None = None,
    description: str | None = None,
    model_creator: str | None = None,
    model_source: str | None = None,
    wrap: bool = True,
):
    body = ysm_bytes(content) if wrap else content
    data = {"name": name, "is_public": "true" if is_public else "false"}
    if version is not None:
        data["version"] = version
    if description is not None:
        data["description"] = description
    if model_creator is not None:
        data["model_creator"] = model_creator
    if model_source is not None:
        data["model_source"] = model_source
    return client.post(
        "/api/models/upload",
        headers=bearer(token),
        data=data,
        files={"file": (filename, body, "application/octet-stream")},
    )
