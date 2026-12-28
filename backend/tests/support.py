"""测试共用的 HTTP 小工具。"""

from __future__ import annotations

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


def login_token(client: TestClient, username: str, password: str = PASSWORD) -> str:
    response = login(client, username, password)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def upload_model(client: TestClient, token: str, name: str, content: bytes, filename: str = "model.ysm"):
    return client.post(
        "/api/models/upload",
        headers=bearer(token),
        data={"name": name},
        files={"file": (filename, content, "application/octet-stream")},
    )
