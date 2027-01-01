"""模型作者（原作者）/ 模型出处元数据与公开市场分类筛选增量测试。"""

from __future__ import annotations

import hashlib

from sqlalchemy import create_engine, inspect, text

from app.database import init_database
from support import bearer, login_token, make_ysm, upload_model


def _url_model(
    client,
    token,
    name: str,
    *,
    creator: str | None = None,
    source: str | None = None,
    public: bool = True,
    **extra,
):
    payload = {
        "name": name,
        "url": f"https://cdn.example.com/{hashlib.sha256((name + str(creator) + str(source)).encode()).hexdigest()[:16]}.ysm",
        "is_public": public,
        "version": "1.0",
        "description": f"{name} 的简介",
        "sha256_hash": hashlib.sha256(name.encode("utf-8")).hexdigest(),
        "file_size": 123,
    }
    if creator is not None:
        payload["model_creator"] = creator
    if source is not None:
        payload["model_source"] = source
    payload.update(extra)
    return client.post("/api/models", headers=bearer(token), json=payload)


def _author(client, add_user, username: str) -> tuple[int, str]:
    user_id = add_user(username, role="author")
    return user_id, login_token(client, username)


def test_model_creator_source_create_upload_update_validation_and_admin_views(app, client, add_user):
    author_id, token = _author(client, add_user, "meta_author")
    admin_token = login_token(client, "meta_admin") if add_user("meta_admin", role="admin") else ""

    created = _url_model(
        client,
        token,
        "带元数据的外链模型",
        creator="  Almeta_owx  ",
        source=" 原创 / BlueArchive蔚蓝档案 ",
    )
    assert created.status_code == 201, created.text
    model = created.json()
    model_id = model["id"]
    assert model["author_id"] == author_id
    assert model["model_creator"] == "Almeta_owx"
    assert model["model_source"] == "原创 / BlueArchive蔚蓝档案"

    listing = client.get("/api/models", headers=bearer(token))
    assert listing.status_code == 200
    listed = next(item for item in listing.json() if item["id"] == model_id)
    assert listed["model_creator"] == "Almeta_owx"
    assert listed["model_source"] == "原创 / BlueArchive蔚蓝档案"
    detail = client.get(f"/api/models/{model_id}", headers=bearer(token))
    assert detail.status_code == 200
    assert detail.json()["model_creator"] == "Almeta_owx"
    assert detail.json()["model_source"] == "原创 / BlueArchive蔚蓝档案"

    uploaded = upload_model(
        client,
        token,
        "带元数据的上传模型",
        b"meta-upload-payload",
        model_creator=" UploadAuthor ",
        model_source=" 原创 ",
    )
    assert uploaded.status_code == 201, uploaded.text
    upload_model_id = uploaded.json()["id"]
    assert uploaded.json()["model_creator"] == "UploadAuthor"
    assert uploaded.json()["model_source"] == "原创"

    # 为空也成功：空字符串 / 全空白归一为 None（旧模型字段缺失同样返回 null）
    empty = _url_model(client, token, "空元数据模型", creator="", source="   ")
    assert empty.status_code == 201, empty.text
    assert empty.json()["model_creator"] is None and empty.json()["model_source"] is None
    empty_upload = upload_model(client, token, "空元数据上传", b"meta-empty", model_creator="", model_source="")
    assert empty_upload.status_code == 201, empty_upload.text
    assert empty_upload.json()["model_creator"] is None and empty_upload.json()["model_source"] is None

    # 长度 / 控制字符校验：URL 与上传入口都拒绝，且不产生新模型
    before = len(client.get("/api/models", headers=bearer(token)).json())
    for kwargs in (
        {"creator": "x" * 101},
        {"source": "y" * 101},
        {"creator": "bad\ncreator"},
        {"source": "bad\x00source"},
    ):
        bad = _url_model(client, token, "非法元数据模型", **kwargs)
        assert bad.status_code == 422, (kwargs, bad.text)
    for kwargs in (
        {"model_creator": "x" * 101},
        {"model_source": "y" * 101},
        {"model_creator": "bad\tcreator"},
    ):
        bad_upload = upload_model(client, token, "非法元数据上传", b"meta-bad", **kwargs)
        assert bad_upload.status_code == 422, (kwargs, bad_upload.text)
    assert len(client.get("/api/models", headers=bearer(token)).json()) == before

    # PATCH：可写入 / 修改；未提交字段保持旧值；显式空字符串或 null 清空
    patched = client.patch(
        f"/api/models/{model_id}",
        headers=bearer(token),
        json={"model_creator": "  NewCreator  ", "model_source": " NewSource "},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["model_creator"] == "NewCreator"
    assert patched.json()["model_source"] == "NewSource"
    metadata_only = client.patch(
        f"/api/models/{model_id}", headers=bearer(token), json={"description": "只改简介"}
    )
    assert metadata_only.status_code == 200, metadata_only.text
    assert metadata_only.json()["description"] == "只改简介"
    assert metadata_only.json()["model_creator"] == "NewCreator"
    assert metadata_only.json()["model_source"] == "NewSource"
    cleared = client.patch(
        f"/api/models/{model_id}",
        headers=bearer(token),
        json={"model_creator": "", "model_source": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["model_creator"] is None and cleared.json()["model_source"] is None
    bad_patch = client.patch(
        f"/api/models/{model_id}", headers=bearer(token), json={"model_creator": "x" * 101}
    )
    assert bad_patch.status_code == 422
    assert client.get(f"/api/models/{model_id}", headers=bearer(token)).json()["model_creator"] is None

    # 重新上传文件（POST /{id}/file）：支持提交新字段；不提交时保持原值
    reupload = client.post(
        f"/api/models/{upload_model_id}/file",
        headers=bearer(token),
        data={
            "name": "重新上传后的模型",
            "version": "2.0",
            "description": "新文件",
            "is_public": "false",
            "model_creator": " FileCreator ",
            "model_source": " FileSource ",
        },
        files={"file": ("new.ysm", make_ysm(b"meta-reupload-file"), "application/octet-stream")},
    )
    assert reupload.status_code == 200, reupload.text
    assert reupload.json()["model_creator"] == "FileCreator"
    assert reupload.json()["model_source"] == "FileSource"
    reupload_again = client.post(
        f"/api/models/{upload_model_id}/file",
        headers=bearer(token),
        data={
            "name": "再次重新上传",
            "version": "2.1",
            "description": "新文件 2",
            "is_public": "false",
        },
        files={"file": ("new2.ysm", make_ysm(b"meta-reupload-file-2"), "application/octet-stream")},
    )
    assert reupload_again.status_code == 200, reupload_again.text
    assert reupload_again.json()["model_creator"] == "FileCreator"
    assert reupload_again.json()["model_source"] == "FileSource"

    # 管理员列表 / 详情返回字段，并可通过同一 PATCH 编辑
    admin_list = client.get("/api/admin/models?page_size=50", headers=bearer(admin_token))
    assert admin_list.status_code == 200, admin_list.text
    admin_item = next(item for item in admin_list.json()["items"] if item["id"] == model_id)
    assert admin_item["model_creator"] is None and admin_item["model_source"] is None
    admin_detail = client.get(f"/api/admin/models/{model_id}", headers=bearer(admin_token))
    assert admin_detail.status_code == 200
    assert "model_creator" in admin_detail.json() and "model_source" in admin_detail.json()
    admin_patch = client.patch(
        f"/api/models/{model_id}",
        headers=bearer(admin_token),
        json={"model_creator": "AdminEditedCreator", "model_source": "AdminEditedSource"},
    )
    assert admin_patch.status_code == 200, admin_patch.text
    assert admin_patch.json()["model_creator"] == "AdminEditedCreator"
    assert admin_patch.json()["model_source"] == "AdminEditedSource"


def test_public_market_metadata_search_filters_and_privacy(client, add_user):
    author_id, token = _author(client, add_user, "market_meta_author")

    def make(name: str, creator: str, source: str, public: bool = True) -> dict:
        response = _url_model(client, token, name, creator=creator, source=source, public=public)
        assert response.status_code == 201, response.text
        return response.json()

    alpha = make("星穹列车", "Almeta_owx", "BlueArchive蔚蓝档案")
    beta = make("原神模型", "OtherCreator", "原创")
    gamma = make("同作者作品", "Almeta_owx", "原创")
    hidden = make("隐藏作品", "SecretCreator", "SecretSource", public=False)

    listing = client.get("/api/market/models?page_size=50")
    assert listing.status_code == 200, listing.text
    items = listing.json()["items"]
    assert {item["id"] for item in items} == {alpha["id"], beta["id"], gamma["id"]}
    assert hidden["id"] not in {item["id"] for item in items}
    alpha_item = next(item for item in items if item["id"] == alpha["id"])
    assert alpha_item["model_creator"] == "Almeta_owx"
    assert alpha_item["model_source"] == "BlueArchive蔚蓝档案"

    detail = client.get(f"/api/market/models/{alpha['id']}")
    assert detail.status_code == 200
    assert detail.json()["model_creator"] == "Almeta_owx"
    assert detail.json()["model_source"] == "BlueArchive蔚蓝档案"
    private_detail = client.get(f"/api/market/models/{hidden['id']}")
    assert private_detail.status_code == 404
    assert "隐藏作品" not in private_detail.text and "SecretCreator" not in private_detail.text

    def ids(params: dict) -> set[int]:
        response = client.get("/api/market/models", params={"page_size": 50, **params})
        assert response.status_code == 200, response.text
        return {item["id"] for item in response.json()["items"]}

    # 关键词：名称 / 简介 / 版本 / 平台作者 / 模型作者 / 模型出处
    assert ids({"q": "Almeta"}) == {alpha["id"], gamma["id"]}
    assert ids({"q": "almeta"}) == {alpha["id"], gamma["id"]}
    assert ids({"q": "蔚蓝档案"}) == {alpha["id"]}
    assert ids({"q": "原创"}) == {beta["id"], gamma["id"]}
    assert ids({"q": "OtherCreator"}) == {beta["id"]}
    assert ids({"q": "market_meta_author"}) == {alpha["id"], beta["id"], gamma["id"]}
    assert ids({"q": "SecretCreator"}) == set()
    assert ids({"q": "隐藏作品"}) == set()
    assert ids({"q": "星穹", "source": "原创"}) == set()
    assert ids({"q": "星穹", "source": "BlueArchive蔚蓝档案"}) == {alpha["id"]}

    # 分类精确筛选；creator/source 与 model_creator/model_source 两种参数名都支持
    assert ids({"creator": "Almeta_owx"}) == {alpha["id"], gamma["id"]}
    assert ids({"source": "原创"}) == {beta["id"], gamma["id"]}
    assert ids({"creator": "Almeta_owx", "source": "原创"}) == {gamma["id"]}
    assert ids({"model_creator": "OtherCreator"}) == {beta["id"]}
    assert ids({"model_source": "BlueArchive蔚蓝档案"}) == {alpha["id"]}
    assert ids({"creator": "SecretCreator"}) == set()
    assert ids({"source": "SecretSource"}) == set()
    assert ids({"creator": "", "source": ""}) == {alpha["id"], beta["id"], gamma["id"]}

    # 公开分类列表：去重、排序、只包含公开 active 模型，不泄露非公开模型的存在
    filters = client.get("/api/market/filters")
    assert filters.status_code == 200, filters.text
    assert filters.json() == {
        "creators": ["Almeta_owx", "OtherCreator"],
        "sources": ["BlueArchive蔚蓝档案", "原创"],
    }
    assert "SecretCreator" not in filters.text and "SecretSource" not in filters.text

    # 公开作者资料页复用公开市场卡片字段
    public_author = client.get(f"/api/authors/{author_id}")
    assert public_author.status_code == 200, public_author.text
    author_models = {item["id"]: item for item in public_author.json()["models"]}
    assert author_models[alpha["id"]]["model_creator"] == "Almeta_owx"
    assert author_models[alpha["id"]]["model_source"] == "BlueArchive蔚蓝档案"
    assert hidden["id"] not in author_models


def test_legacy_models_table_gets_nullable_creator_source_columns(workdir):
    db_path = workdir / "legacy_metadata.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE models ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, author_id INTEGER NOT NULL, "
                    "name VARCHAR(128) NOT NULL, source_type VARCHAR(16) NOT NULL, download_url TEXT, "
                    "local_path TEXT, sha256_hash VARCHAR(64) NOT NULL, file_size BIGINT NOT NULL, "
                    "created_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO models (author_id, name, source_type, download_url, local_path, "
                    "sha256_hash, file_size, created_at) VALUES "
                    "(1, '旧模型', 'url', 'https://cdn.example.com/legacy.ysm', NULL, :sha, 123, "
                    "'2026-01-01 00:00:00')"
                ),
                {"sha": "a" * 64},
            )
        init_database(engine)
        columns = {column["name"] for column in inspect(engine).get_columns("models")}
        assert {"model_creator", "model_source"} <= columns
        with engine.connect() as conn:
            row = conn.execute(text("SELECT model_creator, model_source FROM models WHERE id = 1")).one()
            assert row[0] is None and row[1] is None
        # 幂等：重复执行不报错、不丢失旧数据、旧行仍为 NULL
        init_database(engine)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM models")).scalar_one() == 1
            row = conn.execute(text("SELECT model_creator, model_source FROM models WHERE id = 1")).one()
            assert row[0] is None and row[1] is None
    finally:
        engine.dispose()


def test_model_metadata_and_market_filter_frontend_contract(client):
    html = client.get("/admin/").text
    js = client.get("/admin/app.js").text
    css = client.get("/admin/styles.css").text

    for marker in (
        'id="model-creator"',
        'id="model-source"',
        'id="edit-model-creator"',
        'id="edit-model-source"',
        "模型作者（原作者，可选）",
        "模型出处（可选）",
        'placeholder="例如：Almeta_owx"',
        'placeholder="例如：原创 / BlueArchive蔚蓝档案"',
        'maxlength="100"',
    ):
        assert marker in html, marker

    for marker in (
        "/api/market/filters",
        "market-creator",
        "market-source",
        "market-filter-creator",
        "market-filter-source",
        "market-clear-filters",
        "model_creator",
        "model_source",
        "模型作者",
        "模型出处",
        "平台作者",
        "没有找到符合条件的模型",
        "modelCreditLinesHtml",
        "data-value=",
    ):
        assert marker in js, marker

    for marker in (".model-credit-lines", ".model-credit-line", ".meta-filter-link", ".market-filter-row", ".market-filter-clear"):
        assert marker in css, marker
