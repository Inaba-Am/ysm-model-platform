"""阶段一安全自查回归：下载授权、市场脱敏、受控存储、作者所有权、管理员守卫、lookup / API Key。"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import select

from app.models import ApiKey, Authorization, Model
from app.services.storage_config import STATIC_DIR
from support import (
    AUTHOR_UUID,
    PLAYER1_UUID,
    PLAYER2_UUID,
    bearer,
    confirmation,
    login_token,
    make_png,
    make_ysm,
    upload_model,
)


def _admin(client, add_user, username="audit_admin"):
    add_user(username)
    return bearer(login_token(client, username))


def _author(client, add_user, username="audit_author", mc_uuid=AUTHOR_UUID):
    add_user(username, role="author", minecraft_uuid=mc_uuid)
    return bearer(login_token(client, username))


def _player(client, add_user, username="audit_player", uuid=PLAYER1_UUID):
    add_user(username, role="player", minecraft_uuid=uuid)
    return bearer(login_token(client, username))


def test_public_and_private_model_download_requires_jwt_and_effective_authorization(app, client, add_user):
    author_headers = _author(client, add_user)
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    owner_player_headers = _player(client, add_user, "owner_player", PLAYER1_UUID)
    other_player_headers = _player(client, add_user, "other_player", PLAYER2_UUID)
    admin_headers = _admin(client, add_user, "audit_admin_dl")
    public = upload_model(client, author_token, "公开下载需授权", b"public-download", is_public=True).json()
    private = upload_model(client, author_token, "私有下载需授权", b"private-download", is_public=False).json()
    public_id, private_id = public["id"], private["id"]

    # 公开模型也不能只登录就下载：无 JWT 401、错误 JWT 401、未领取的已登录玩家 403
    pub_dl = f"/api/models/{public_id}/download"
    assert client.get(pub_dl).status_code == 401
    assert client.get(pub_dl, headers={"Authorization": "Bearer broken"}).status_code == 401
    assert client.get(pub_dl, headers=owner_player_headers).status_code == 403
    assert client.get(pub_dl, headers=other_player_headers).status_code == 403
    # 作者与管理员可以下载（作者所有权 / 管理员），但不会把权限给其他玩家
    assert client.get(pub_dl, headers=author_headers).status_code == 200
    assert client.get(pub_dl, headers=admin_headers).status_code == 200
    assert client.get("/api/models/mine", headers=owner_player_headers).json() == []

    # 自助领取之后才可下载；撤销授权后立即再次拒绝
    claim = client.post(f"/api/market/models/{public_id}/claim", headers=owner_player_headers)
    assert claim.status_code == 200
    assert client.get(pub_dl, headers=owner_player_headers).status_code == 200
    auth_id = claim.json()["authorization"]["id"]
    revoked = client.request(
        "DELETE",
        f"/api/models/{public_id}/authorizations/{auth_id}?mode=immediate",
        headers=author_headers,
        json=confirmation(),
    )
    assert revoked.status_code == 204
    assert client.get(pub_dl, headers=owner_player_headers).status_code == 403

    # 非公开模型：未被授权玩家不能下载，也不能通过模型 ID 猜测获得任何元数据 / 下载地址
    priv_dl = f"/api/models/{private_id}/download"
    assert client.get(priv_dl).status_code == 401
    assert client.get(priv_dl, headers=owner_player_headers).status_code == 403
    assert client.get(priv_dl, headers=other_player_headers).status_code == 403
    assert client.get(f"/api/models/{private_id}", headers=owner_player_headers).status_code == 403
    assert client.get("/api/models", headers=owner_player_headers).status_code == 403
    # 私有模型按 UUID 授权后，仅被授权玩家可下载；另一玩家仍 403
    granted = client.post(
        f"/api/models/{private_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    assert granted.status_code == 201
    assert client.get(priv_dl, headers=owner_player_headers).status_code == 200
    assert client.get(priv_dl, headers=other_player_headers).status_code == 403
    assert client.get(priv_dl, headers=author_headers).status_code == 200
    assert client.get(priv_dl, headers=admin_headers).status_code == 200


def test_market_only_returns_public_models_and_never_leaks_sensitive_fields(client, add_user):
    author_headers = _author(client, add_user, "audit_market_author")
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    external_url = "https://secret.example.invalid/download/should-not-appear.ysm"
    public = client.post(
        "/api/models",
        headers=author_headers,
        json={
            "name": "市场脱敏公开外链",
            "url": external_url,
            "sha256_hash": "a" * 64,
            "file_size": 123,
            "is_public": True,
            "description": "公开模型",
        },
    )
    assert public.status_code == 201, public.text
    public_id = public.json()["id"]
    private_model = client.post(
        "/api/models",
        headers=author_headers,
        json={
            "name": "市场不可见私有外链",
            "url": "https://secret.example.invalid/private.ysm",
            "sha256_hash": "b" * 64,
            "file_size": 456,
            "is_public": False,
            "description": "私有模型",
        },
    )
    assert private_model.status_code == 201
    private_id = private_model.json()["id"]

    page = client.get("/api/market/models?page_size=50")
    assert page.status_code == 200
    text = page.text
    assert [item["id"] for item in page.json()["items"]] == [public_id]
    assert "市场不可见私有外链" not in text and "private.ysm" not in text
    assert external_url not in text  # 外链 URL 未授权不返回
    for forbidden in ("download_url", "local_path", "sha256_hash", "authorizations", "authorized_users"):
        assert forbidden not in text
    # 搜索同样不泄露私有模型
    assert client.get("/api/market/models", params={"q": "私有"}).json()["total"] == 0
    assert client.get("/api/market/models", params={"q": "不可见"}).json()["items"] == []

    detail = client.get(f"/api/market/models/{public_id}")
    assert detail.status_code == 200
    detail_text = detail.text
    assert external_url not in detail_text
    for forbidden in ("download_url", "local_path", "sha256_hash", "authorizations", "authorized_users"):
        assert forbidden not in detail_text
    # 私有模型详情 / 领取均 404，不返回任何敏感字段
    private_detail = client.get(f"/api/market/models/{private_id}")
    assert private_detail.status_code == 404
    assert "download" not in private_detail.text and "private.ysm" not in private_detail.text
    player_headers = _player(client, add_user, "audit_market_player", PLAYER2_UUID)
    assert client.post(f"/api/market/models/{private_id}/claim", headers=player_headers).status_code == 404

    # 公开外链 URL 只在玩家领取（有效授权）后由 /api/models/mine 返回
    assert client.get("/api/models/mine", headers=player_headers).json() == []
    assert client.post(f"/api/market/models/{public_id}/claim", headers=player_headers).status_code == 200
    mine = client.get("/api/models/mine", headers=player_headers)
    assert mine.status_code == 200
    item = next(m for m in mine.json() if m["id"] == public_id)
    assert item["download_url"] == external_url
    assert item["sha256_hash"] == "a" * 64
    # 领取后仍不能通过市场详情拿到 URL
    assert external_url not in client.get(f"/api/market/models/{public_id}").text


def test_uploaded_files_only_served_via_authenticated_download_not_static_paths(app, client, settings, add_user):
    author_headers = _author(client, add_user, "audit_storage_author")
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    content = make_ysm(b"security-upload-content")
    created = upload_model(client, author_token, "受控文件模型", content, is_public=False, wrap=False)
    assert created.status_code == 201
    model_id = created.json()["id"]
    with app.state.session_factory() as db:
        stored_path = db.get(Model, model_id).local_path
    assert stored_path.startswith("models/") and stored_path.endswith(".ysm")
    # 随机 32 位 hex 文件名，不使用作者提供的原始文件名
    assert len(Path(stored_path).stem) == 32 and Path(stored_path).stem == Path(stored_path).stem.lower()
    storage_root = (settings.storage_base_dir / "storage").resolve()
    assert not storage_root.is_relative_to(STATIC_DIR.resolve())
    assert (storage_root / stored_path).is_file()

    # 常见静态 / 直链路径都不能绕过受控下载（storage 不在 Web 静态目录，Starlette 静态也不允许 .. 穿越）
    filename = Path(stored_path).name
    for path in (
        f"/storage/{stored_path}",
        f"/storage/{filename}",
        f"/uploads/{filename}",
        f"/models/{filename}",
        f"/admin/../storage/{stored_path}",
        f"/admin/%2e%2e/storage/{stored_path}",
        f"/admin/models/{filename}",
    ):
        response = client.get(path)
        assert response.status_code in (404, 400), (path, response.status_code)
        assert content not in response.content

    # 下载接口必须 JWT + 有效授权；仅凭模型 ID 猜测无权限
    dl = f"/api/models/{model_id}/download"
    assert client.get(dl).status_code == 401
    assert client.get(dl, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get(dl, headers=author_headers).status_code == 200
    player_headers = _player(client, add_user, "audit_storage_player", PLAYER2_UUID)
    assert client.get(dl, headers=player_headers).status_code == 403
    assert client.get(f"/api/models/{model_id}/versions", headers=player_headers).status_code == 403


def test_author_endpoints_enforce_ownership_and_block_player_role(app, client, add_user):
    author_headers = _author(client, add_user, "audit_author_owner")
    author_token = author_headers["Authorization"].split(" ", 1)[1]
    other_author_headers = _author(client, add_user, "audit_author_other", mc_uuid=None)
    player_headers = _player(client, add_user, "audit_author_player", PLAYER1_UUID)
    model = upload_model(client, author_token, "作者所有权测试", b"ownership", is_public=True).json()
    model_id = model["id"]
    granted = client.post(
        f"/api/models/{model_id}/authorizations",
        headers=author_headers,
        json={"minecraft_uuid": PLAYER1_UUID},
    )
    assert granted.status_code == 201
    auth_id = granted.json()["id"]
    versions = client.get(f"/api/models/{model_id}/versions", headers=author_headers).json()
    assert versions
    version_id = versions[0]["id"]
    ysm = make_ysm(b"ownership-new")
    png = make_png()
    confirm_model = confirmation(str(model_id))

    # 每个接口都用另一个作者（非管理员）和普通玩家调用：必须 403（而非 404/200）
    operations = [
        ("GET", f"/api/models/{model_id}", None, None),
        ("PATCH", f"/api/models/{model_id}", {"json": {"description": "hack"}}, None),
        ("POST", f"/api/models/{model_id}/file", {"data": {"is_public": "false"}, "files": {"file": ("x.ysm", ysm, "application/octet-stream")}}, None),
        ("GET", f"/api/models/{model_id}/versions", None, None),
        ("GET", f"/api/models/{model_id}/versions/{version_id}/download", None, None),
        ("GET", f"/api/models/{model_id}/authorizations", None, None),
        ("POST", f"/api/models/{model_id}/authorizations", {"json": {"minecraft_uuid": PLAYER2_UUID}}, None),
        ("DELETE", f"/api/models/{model_id}/authorizations/{auth_id}?mode=buffer", {"json": confirmation()}, None),
        ("POST", f"/api/models/{model_id}/authorizations/{auth_id}/cancel-revoke", None, None),
        ("POST", f"/api/models/{model_id}/cover", {"files": {"file": ("x.png", png, "image/png")}}, None),
        ("DELETE", f"/api/models/{model_id}/cover", {"json": confirmation()}, None),
        ("DELETE", f"/api/models/{model_id}?mode=buffer", {"json": confirm_model}, None),
        ("POST", f"/api/models/{model_id}/cancel-delete", None, None),
        (
            "PATCH",
            f"/api/models/{model_id}",
            {
                "json": {
                    "is_public": False,
                    "unpublish_authorization_action": "revoke",
                    "confirmation": confirm_model,
                }
            },
            None,
        ),
    ]
    for headers in (other_author_headers, player_headers):
        for method, url, kwargs, _ in operations:
            kwargs = kwargs or {}
            response = client.request(method, url, headers=headers, **kwargs)
            assert response.status_code == 403, (method, url, response.status_code, response.text[:120])
    # 模型 / 授权未被其他作者或玩家改动
    with app.state.session_factory() as db:
        row = db.get(Model, model_id)
        assert row.status == "active" and row.is_public is True
        auth = db.get(Authorization, auth_id)
        assert auth.status == "active"


def test_every_admin_api_route_rejects_non_admin(client, add_user):
    player_headers = _player(client, add_user, "audit_admin_guard_player", PLAYER1_UUID)
    author_headers = _author(client, add_user, "audit_admin_guard_author")
    spec = client.get("/openapi.json").json()["paths"]
    admin_paths = {path: methods for path, methods in spec.items() if path.startswith("/api/admin/")}
    assert admin_paths
    for path, methods in admin_paths.items():
        url = path
        for param in ("{user_id}", "{model_id}", "{authorization_id}", "{key_id}"):
            url = url.replace(param, "999")
        for method in methods:
            verb = method.upper()
            kwargs = {"json": {}} if verb in {"POST", "PUT", "PATCH", "DELETE"} else {}
            for headers in (player_headers, author_headers):
                response = client.request(verb, url, headers=headers, **kwargs)
                assert response.status_code == 403, (verb, url, response.status_code, response.text[:160])
                # 未登录也不得进入
                anon = client.request(verb, url, **kwargs)
                assert anon.status_code in (401, 403), (verb, url, anon.status_code)
    # PATCH /api/admin/settings 未列入 OpenAPI（include_in_schema=False），同样必须 admin
    assert client.patch("/api/admin/settings", headers=player_headers, json={"auto_approve_authors": True}).status_code == 403
    assert client.patch("/api/admin/settings", headers=author_headers, json={"auto_approve_authors": True}).status_code == 403


def test_lookup_requires_x_api_key_and_plain_key_is_never_logged_or_listed(app, client, add_user, caplog):
    admin_headers = _admin(client, add_user, "audit_key_admin")
    author_headers = _author(client, add_user, "audit_key_author")
    player_headers = _player(client, add_user, "audit_key_player", PLAYER1_UUID)
    caplog.set_level(logging.INFO)
    created = client.post("/api/admin/api-keys", headers=admin_headers, json={"name": "audit-key"})
    assert created.status_code == 201
    plain = created.json()["api_key"]
    assert plain.startswith("ysm_") and len(plain) > 40
    assert plain not in caplog.text  # Key 明文不写日志
    with app.state.session_factory() as db:
        record = db.get(ApiKey, created.json()["id"])
        assert record.key_hash == __import__("hashlib").sha256(plain.encode()).hexdigest()
        assert plain not in (record.key_hash, record.prefix)
    listed = client.get("/api/admin/api-keys", headers=admin_headers)
    assert listed.status_code == 200 and plain not in listed.text and "key_hash" not in listed.text

    lookup = f"/api/users/lookup/{PLAYER1_UUID}"
    assert client.get(lookup).status_code == 401
    assert client.get(lookup, headers=player_headers).status_code == 401  # JWT 不能替代 API Key
    assert client.get(lookup, headers=author_headers).status_code == 401
    assert client.get(lookup, headers={"X-API-Key": "ysm_wrong"}).status_code == 401
    assert client.get(lookup, headers={"X-API-Key": plain}).status_code == 200
    # 禁用后立刻失效
    assert client.patch(
        f"/api/admin/api-keys/{created.json()['id']}",
        headers=admin_headers,
        json={"enabled": False},
    ).status_code == 200
    assert client.get(lookup, headers={"X-API-Key": plain}).status_code == 401
