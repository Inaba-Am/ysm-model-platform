"""公开作者资料：只返回作者公开身份与 is_public=true 且 active 的模型。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from ..deps import DbSession
from ..models import Model, User
from ..schemas import PublicAuthorOut
from .market import _to_market_out

router = APIRouter(prefix="/api/authors", tags=["公开作者"])


@router.get("/{author_id}", response_model=PublicAuthorOut)
def get_public_author(request: Request, author_id: int, db: DbSession) -> PublicAuthorOut:
    author = db.get(User, author_id)
    if (
        author is None
        or author.deleted_at is not None
        or author.status != "active"
        or author.role not in ("author", "admin")
    ):
        # 被禁用 / 软删除 / 待审批 / 非作者统一 404，不泄露账号状态或敏感字段
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="作者不存在或暂不可用")
    models = db.scalars(
        select(Model)
        .where(
            Model.author_id == author.id,
            Model.is_public.is_(True),
            Model.status == "active",
        )
        .order_by(Model.updated_at.desc(), Model.id.desc())
    ).all()
    return PublicAuthorOut(
        id=author.id,
        display_name=author.display_name or author.minecraft_name or author.username,
        minecraft_name=author.minecraft_name if author.minecraft_verified else None,
        verified_badge=author.verified_badge,
        minecraft_verified=author.minecraft_verified,
        avatar_url=author.avatar_url,
        bio=author.bio,
        models=[_to_market_out(request, model, author) for model in models],
    )
