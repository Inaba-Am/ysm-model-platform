"""同 SHA-256 模型查重提示与管理员疑似重复摘要。

约定：
- SHA-256 只用于提示可能存在相同内容，绝不用于判断版权归属、自动合并作者/授权或共享对象文件；
- 查重候选为当前未处于 deleted / purged 的其他模型（排除当前模型自身）；
- 面向普通作者只披露公开且 active 模型的名称 / 作者 / 正版标识；非公开模型只给最小提示
  （id / is_public=false / 创建时间），不包含下载地址、存储路径、封面路径或完整 UUID；
- 管理员摘要可供人工判断，不自动下架 / 合并。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Model, User
from ..schemas import DuplicateModelSummaryOut
from .profiles import user_display_name

DUPLICATE_WARNING_TEXT = "平台已存在内容完全相同的模型，请确认是否为本人作品或有权重复登记。"


def _sha_key(sha256_hash: str | None) -> str:
    return (sha256_hash or "").strip().lower()


def find_duplicate_models(
    db: Session, sha256_hash: str | None, *, exclude_model_id: int | None = None
) -> list[Model]:
    """查找其他仍处于生命周期中的同 SHA-256 模型；普通索引查询，无唯一约束。"""

    key = _sha_key(sha256_hash)
    if not key:
        return []
    stmt = select(Model).where(
        Model.sha256_hash == key,
        Model.status.notin_(("deleted", "purged")),
    )
    if exclude_model_id is not None:
        stmt = stmt.where(Model.id != exclude_model_id)
    return list(db.scalars(stmt.order_by(Model.created_at.asc(), Model.id.asc())).all())


def _summary(db: Session, model: Model, *, for_admin: bool) -> DuplicateModelSummaryOut:
    author = db.get(User, model.author_id)
    publicly_visible = bool(model.is_public and model.status == "active")
    if for_admin:
        return DuplicateModelSummaryOut(
            id=model.id,
            name=model.name,
            author_display_name=user_display_name(author) if author else None,
            author_verified_badge=author.verified_badge if author else None,
            is_public=bool(model.is_public),
            created_at=model.created_at,
        )
    if publicly_visible:
        return DuplicateModelSummaryOut(
            id=model.id,
            name=model.name,
            author_display_name=user_display_name(author) if author else None,
            author_verified_badge=author.verified_badge if author else None,
            is_public=True,
            created_at=model.created_at,
        )
    # 非公开模型：只给最小提示，不泄露名称、作者、正版标识、下载地址或存储信息
    return DuplicateModelSummaryOut(
        id=model.id,
        name=None,
        author_display_name=None,
        author_verified_badge=None,
        is_public=False,
        created_at=model.created_at,
    )


def duplicate_summaries(
    db: Session, models: list[Model], *, for_admin: bool = False
) -> list[DuplicateModelSummaryOut]:
    return [_summary(db, model, for_admin=for_admin) for model in models]


def duplicate_fields_for_author(
    db: Session, sha256_hash: str | None, *, exclude_model_id: int | None = None
) -> dict:
    models = find_duplicate_models(db, sha256_hash, exclude_model_id=exclude_model_id)
    summaries = duplicate_summaries(db, models, for_admin=False)
    return _success_fields(summaries)


def duplicate_fields_for_admin(
    db: Session, sha256_hash: str | None, *, exclude_model_id: int | None = None
) -> dict:
    models = find_duplicate_models(db, sha256_hash, exclude_model_id=exclude_model_id)
    summaries = duplicate_summaries(db, models, for_admin=True)
    return _success_fields(summaries)


def _success_fields(summaries: list[DuplicateModelSummaryOut]) -> dict:
    if not summaries:
        return {
            "duplicate_sha256": False,
            "duplicate_warning": None,
            "duplicate_count": 0,
            "duplicate_models": [],
        }
    return {
        "duplicate_sha256": True,
        "duplicate_warning": DUPLICATE_WARNING_TEXT,
        "duplicate_count": len(summaries),
        "duplicate_models": summaries,
    }


def duplicate_error_detail(summaries: list[DuplicateModelSummaryOut], *, blocked: bool) -> dict:
    """未确认重复提示或管理员开启阻止时返回的结构化 409 detail。"""

    code = "duplicate_sha256_blocked" if blocked else "duplicate_sha256_confirmation_required"
    return {
        "code": code,
        "message": DUPLICATE_WARNING_TEXT,
        "duplicate_sha256": True,
        "duplicate_warning": DUPLICATE_WARNING_TEXT,
        "duplicate_count": len(summaries),
        "duplicate_models": [item.model_dump(mode="json") for item in summaries],
        "blocked": bool(blocked),
        "confirm_required": not blocked,
    }
