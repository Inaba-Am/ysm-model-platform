"""R2 预签名直传：upload-url / upload-complete / upload-cancel 增量测试。"""

from __future__ import annotations

import hashlib
import io
import re

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app.main import create_app
from app.models import Model, User, utcnow
from app.security import hash_password
from support import PASSWORD, bearer, login_token, make_ysm, upload_model

R2_VALUES = {
    "r2_endpoint": "https://r2.example.invalid",
    "r2_access_key_id": "test-access-key",
    "r2_secret_access_key": "test-secret-key",
    "r2_bucket": "ysm-test-bucket",
}


class FakeS3:
    def __init__(self):
        self.objects: dict[tuple[str, str], bytes] = {}
        self.calls: list[tuple] = []

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn, HttpMethod=None):
        self.calls.append((ClientMethod, Params, ExpiresIn, HttpMethod))
        if ClientMethod == "put_object":
            return (
                f"https://r2.example.invalid/{Params['Bucket']}/{Params['Key']}"
                f"?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=fake-put"
            )
        if ClientMethod == "get_object":
            return (
                f"https://r2.example.invalid/{Params['Bucket']}/{Params['Key']}"
                f"?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=fake-get"
            )
        raise AssertionError(ClientMethod)

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {"ContentLength": len(self.objects[(Bucket, Key)])}

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject")
        body = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(body), "ContentLength": len(body)}

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)

    def upload_fileobj(self, fileobj, Bucket, Key, ExtraArgs=None):
        self.objects[(Bucket, Key)] = fileobj.read()


def _add_user(app, username: str, *, role: str = "author") -> int:
    with app.state.session_factory() as db:
        user = User(
            username=username,
            password_hash=hash_password(PASSWORD, rounds=4),
            role=role,
            status="active",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id


def test_direct_upload_endpoints_require_r2_author_permissions_and_validate(client, add_user):
    add_user("direct_author", role="author")
    add_user("direct_other", role="author")
    add_user("direct_player", role="player")
    author_token = login_token(client, "direct_author")
    other_token = login_token(client, "direct_other")
    player_token = login_token(client, "direct_player")

    payload = {"filename": "big.ysm", "file_size": 1024, "sha256": "a" * 64}
    assert client.post("/api/models/upload-url", json=payload).status_code == 401
    assert client.post("/api/models/upload-url", headers=bearer(player_token), json=payload).status_code == 403

    # 本地 SQLite / 未启用 R2：明确返回 direct_upload_unavailable，前端据此回退旧上传入口
    unavailable = client.post("/api/models/upload-url", headers=bearer(author_token), json=payload)
    assert unavailable.status_code == 409, unavailable.text
    assert unavailable.json()["detail"]["code"] == "direct_upload_unavailable"

    bad_name = client.post(
        "/api/models/upload-url", headers=bearer(author_token), json={**payload, "filename": "model.exe"}
    )
    assert bad_name.status_code == 422
    bad_sha = client.post(
        "/api/models/upload-url", headers=bearer(author_token), json={**payload, "sha256": "not-a-sha"}
    )
    assert bad_sha.status_code == 422
    too_big = client.post(
        "/api/models/upload-url",
        headers=bearer(author_token),
        json={**payload, "file_size": 64 * 1024 + 1},
    )
    assert too_big.status_code == 413

    owned_by_other = upload_model(client, other_token, "其他作者的模型", b"direct-owner").json()
    forbidden = client.post(
        "/api/models/upload-url",
        headers=bearer(author_token),
        json={**payload, "model_id": owned_by_other["id"]},
    )
    assert forbidden.status_code == 403

    assert client.post(
        "/api/models/upload-complete",
        headers=bearer(author_token),
        json={"upload_key": "../escape.ysm", "sha256": "a" * 64, "file_size": 1, "name": "x", "is_public": True},
    ).status_code == 422
    assert client.post(
        "/api/models/upload-cancel",
        headers=bearer(author_token),
        json={"upload_key": "../escape.ysm"},
    ).status_code == 422
    assert client.post("/api/models/upload-complete", json={"upload_key": "x"}).status_code == 401


def test_r2_direct_upload_presign_put_complete_duplicate_update_cancel(settings, monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr("boto3.client", lambda *args, **kwargs: fake)
    r2_settings = settings.model_copy(update={**R2_VALUES, "r2_upload_presign_ttl_seconds": 600})
    app = create_app(r2_settings)
    with TestClient(app) as client:
        _add_user(app, "r2_direct_author", role="author")
        _add_user(app, "r2_direct_other", role="author")
        author_token = login_token(client, "r2_direct_author")
        other_token = login_token(client, "r2_direct_other")
        headers = bearer(author_token)
        bucket = R2_VALUES["r2_bucket"]

        def request_url(file_bytes: bytes, *, model_id: int | None = None, file_size: int | None = None):
            payload = {
                "filename": "Large.YSM",
                "file_size": len(file_bytes) if file_size is None else file_size,
                "sha256": hashlib.sha256(file_bytes).hexdigest(),
            }
            if model_id is not None:
                payload["model_id"] = model_id
            return client.post("/api/models/upload-url", headers=headers, json=payload)

        def put(key: str, data: bytes) -> None:
            fake.objects[(bucket, key)] = data

        def complete(key: str, data: bytes, **metadata):
            payload = {
                "upload_key": key,
                "sha256": hashlib.sha256(data).hexdigest(),
                "file_size": len(data),
            }
            payload.update(metadata)
            return client.post("/api/models/upload-complete", headers=headers, json=payload)

        data = make_ysm(b"direct-r2-large-model-payload")
        ticket = request_url(data)
        assert ticket.status_code == 200, ticket.text
        ticket_body = ticket.json()
        key = ticket_body["upload_key"]
        assert re.fullmatch(r"models/[0-9a-f]{32}\.ysm", key)
        assert ticket_body["upload_url"].startswith("https://r2.example.invalid/")
        assert ticket_body["method"] == "PUT"
        assert ticket_body["expires_in"] == 600
        assert ticket_body["max_upload_bytes"] == 64 * 1024
        assert fake.calls[-1][0] == "put_object"
        assert fake.calls[-1][1] == {"Bucket": bucket, "Key": key}
        assert fake.calls[-1][2] == 600 and fake.calls[-1][3] == "PUT"

        # 尚未 PUT：complete 返回 404 upload_not_found，不产生模型
        missing = complete(key, data, name="未上传完成", is_public=True)
        assert missing.status_code == 404, missing.text
        assert missing.json()["detail"]["code"] == "upload_not_found"

        put(key, data)
        created = complete(
            key,
            data,
            name="R2 直传模型",
            is_public=True,
            description="直传登记",
            version="1.0",
            model_creator="DirectCreator",
            model_source="DirectSource",
        )
        assert created.status_code == 200, created.text
        model = created.json()
        model_id = model["id"]
        assert model["source_type"] == "upload"
        assert model["file_size"] == len(data)
        assert model["sha256_hash"] == hashlib.sha256(data).hexdigest()
        assert model["model_creator"] == "DirectCreator" and model["model_source"] == "DirectSource"
        with app.state.session_factory() as db:
            stored = db.get(Model, model_id)
            assert stored.local_path == key
        assert (bucket, key) in fake.objects

        # 非作者不能为该模型申请直传地址或 complete 更新
        other_headers = bearer(other_token)
        assert client.post(
            "/api/models/upload-url",
            headers=other_headers,
            json={"filename": "x.ysm", "file_size": len(data), "model_id": model_id},
        ).status_code == 403
        other_complete = client.post(
            "/api/models/upload-complete",
            headers=other_headers,
            json={
                "upload_key": key,
                "sha256": hashlib.sha256(data).hexdigest(),
                "file_size": len(data),
                "model_id": model_id,
            },
        )
        assert other_complete.status_code == 403

        # 同 SHA 重复直传：未确认返回 409，且保留对象供确认后重试同一个 key
        duplicate_ticket = request_url(data)
        assert duplicate_ticket.status_code == 200
        duplicate_key = duplicate_ticket.json()["upload_key"]
        put(duplicate_key, data)
        duplicate = complete(duplicate_key, data, name="重复直传模型", is_public=False)
        assert duplicate.status_code == 409, duplicate.text
        assert duplicate.json()["detail"]["duplicate_sha256"] is True
        assert (bucket, duplicate_key) in fake.objects
        confirmed = complete(
            duplicate_key, data, name="重复直传模型", is_public=False, confirm_duplicate=True
        )
        assert confirmed.status_code == 200, confirmed.text

        # 真实失败：SHA 不一致 / 非 YSM 文件 / 实际对象超过大小上限，均应删除临时对象
        wrong_sha_ticket = request_url(data)
        wrong_sha_key = wrong_sha_ticket.json()["upload_key"]
        put(wrong_sha_key, data)
        wrong_sha = complete(wrong_sha_key, data, name="坏哈希", is_public=False, sha256="0" * 64)
        assert wrong_sha.status_code == 422, wrong_sha.text
        assert (bucket, wrong_sha_key) not in fake.objects

        invalid_bytes = b"not-a-ysm-file" * 20
        invalid_ticket = request_url(invalid_bytes)
        invalid_key = invalid_ticket.json()["upload_key"]
        put(invalid_key, invalid_bytes)
        invalid = complete(invalid_key, invalid_bytes, name="伪装模型", is_public=False)
        assert invalid.status_code == 422, invalid.text
        assert (bucket, invalid_key) not in fake.objects

        oversized_bytes = make_ysm(b"x" * (70 * 1024))
        oversized_ticket = request_url(oversized_bytes, file_size=100)
        oversized_key = oversized_ticket.json()["upload_key"]
        put(oversized_key, oversized_bytes)
        oversized = complete(oversized_key, oversized_bytes, name="超大对象", is_public=False, file_size=100)
        assert oversized.status_code == 413, oversized.text
        assert (bucket, oversized_key) not in fake.objects

        # 更新已有模型文件：新增版本并替换 local_path；旧模型保持可用
        updated_bytes = make_ysm(b"direct-r2-updated-payload")
        update_ticket = request_url(updated_bytes, model_id=model_id)
        assert update_ticket.status_code == 200, update_ticket.text
        update_key = update_ticket.json()["upload_key"]
        put(update_key, updated_bytes)
        updated = complete(
            update_key,
            updated_bytes,
            model_id=model_id,
            name="R2 直传模型（更新）",
            is_public=True,
            version="2.0",
            model_creator="DirectCreator2",
            model_source="DirectSource2",
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["version"] == "2.0"
        assert updated.json()["model_creator"] == "DirectCreator2"
        with app.state.session_factory() as db:
            stored = db.get(Model, model_id)
            assert stored.local_path == update_key
            assert stored.file_size == len(updated_bytes)
        versions = client.get(f"/api/models/{model_id}/versions", headers=headers)
        assert versions.status_code == 200
        assert len(versions.json()) >= 2

        # 清理未完成对象：未登记 key 可删除；已绑定模型的 key 拒绝删除
        cancel_ticket = request_url(data)
        cancel_key = cancel_ticket.json()["upload_key"]
        put(cancel_key, data)
        cancelled = client.post("/api/models/upload-cancel", headers=headers, json={"upload_key": cancel_key})
        assert cancelled.status_code == 200, cancelled.text
        assert (bucket, cancel_key) not in fake.objects
        in_use = client.post("/api/models/upload-cancel", headers=headers, json={"upload_key": update_key})
        assert in_use.status_code == 409
        assert in_use.json()["detail"]["code"] == "upload_key_in_use"
        assert (bucket, update_key) in fake.objects


def test_direct_upload_frontend_contract(client):
    js = client.get("/admin/app.js").text
    assert "async function sha256FileHex(file)" in js
    assert 'subtle.digest("SHA-256", buffer)' in js
    assert '"/api/models/upload-url"' in js
    assert '"/api/models/upload-complete"' in js
    assert '"/api/models/upload-cancel"' in js
    assert "fetch(ticket.upload_url, { method: ticket.method || \"PUT\", body: file })" in js
    assert "direct_upload_unavailable" in js
    assert "正在计算 SHA-256…" in js and "正在直传 R2…" in js and "正在校验上传文件…" in js
    # 本地 / 未启用 R2 时降级到旧入口；更新模型降级到原 /{id}/file
    assert '"/api/models/upload"' in js
    assert "`/api/models/${id}/file`" in js
