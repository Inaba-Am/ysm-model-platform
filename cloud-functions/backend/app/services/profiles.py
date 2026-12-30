"""账号展示名 / 正版验证标识辅助与展示名唯一性检查。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User


def user_display_name(user: User | None) -> str:
    if user is None:
        return ""
    return user.display_name or user.minecraft_name or user.username


def user_verified_badge(user: User | None) -> str | None:
    if user is None:
        return None
    return user.verified_badge


def display_name_taken(db: Session, name: str, *, exclude_user_id: int | None = None) -> bool:
    folded = name.strip().casefold()
    rows = db.execute(
        select(User.id, User.display_name).where(
            User.deleted_at.is_(None), User.display_name.is_not(None)
        )
    ).all()
    return any(
        row.display_name and row.display_name.casefold() == folded and row.id != exclude_user_id
        for row in rows
    )


def unique_display_name(db: Session, base: str, *, suffix: str = "", exclude_user_id: int | None = None) -> str:
    """给 OAuth 首次建号选择一个唯一展示名；通常直接使用 minecraft_name，冲突时加短后缀。"""

    cleaned = (base or "player").strip()[:32] or "player"
    if not display_name_taken(db, cleaned, exclude_user_id=exclude_user_id):
        return cleaned
    tail = (suffix or "user").replace("-", "")[:6] or "user"
    candidate = f"{cleaned[: 32 - len(tail) - 1]}_{tail}"
    counter = 1
    while display_name_taken(db, candidate, exclude_user_id=exclude_user_id):
        counter += 1
        tail2 = f"{tail}{counter}"
        candidate = f"{cleaned[: 32 - len(tail2) - 1]}_{tail2}"
    return candidate
