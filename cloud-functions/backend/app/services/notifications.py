"""站内通知：写入、按用户查询、已读标记。

通知按 user_id 投递；对未来才关联账号的预授权，同时记录 player_uuid，
用户通过 Microsoft OAuth 验证并绑定 UUID 后即可在 /api/notifications 看到。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Notification, User, utcnow

NotificationType = str


def resolve_notification_user_id(db: Session, player_uuid: str | None) -> int | None:
    if not player_uuid:
        return None
    return db.scalar(
        select(User.id)
        .where(User.minecraft_uuid == player_uuid, User.minecraft_verified_at.is_not(None))
        .order_by(User.id.asc())
        .limit(1)
    )


def notify(
    db: Session,
    *,
    type: str,
    title: str,
    message: str,
    user_id: int | None = None,
    player_uuid: str | None = None,
    model_id: int | None = None,
    authorization_id: int | None = None,
) -> Notification:
    """添加一条通知（不提交）；调用方与业务变更同一事务提交。"""

    if user_id is None and player_uuid:
        user_id = resolve_notification_user_id(db, player_uuid)
    record = Notification(
        user_id=user_id,
        player_uuid=player_uuid,
        type=type,
        title=title,
        message=message,
        model_id=model_id,
        authorization_id=authorization_id,
    )
    db.add(record)
    return record


def notify_authorization(
    db: Session,
    *,
    authorization_id: int,
    user_id: int | None,
    player_uuid: str | None,
    type: str,
    title: str,
    message: str,
    model_id: int | None,
) -> Notification:
    return notify(
        db,
        type=type,
        title=title,
        message=message,
        user_id=user_id,
        player_uuid=player_uuid,
        model_id=model_id,
        authorization_id=authorization_id,
    )


def _visible_filter(user: User):
    conditions = [Notification.user_id == user.id]
    if user.minecraft_verified and user.minecraft_uuid:
        conditions.append(Notification.player_uuid == user.minecraft_uuid)
    return or_(*conditions)


def list_for_user(
    db: Session, user: User, *, unread_only: bool = False, limit: int = 50, offset: int = 0
) -> tuple[list[Notification], int, int]:
    criteria = [_visible_filter(user)]
    if unread_only:
        criteria.append(Notification.read_at.is_(None))
    base = select(Notification).where(*criteria)
    total = db.scalar(select(func.count()).select_from(Notification).where(*criteria)) or 0
    unread = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(_visible_filter(user), Notification.read_at.is_(None))
        )
        or 0
    )
    items = list(
        db.scalars(
            base.order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, total, unread


def unread_count(db: Session, user: User) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(_visible_filter(user), Notification.read_at.is_(None))
        )
        or 0
    )


def is_visible_to(notification: Notification, user: User) -> bool:
    if notification.user_id == user.id:
        return True
    return bool(
        user.minecraft_verified
        and user.minecraft_uuid
        and notification.player_uuid == user.minecraft_uuid
        and notification.user_id in (None, user.id)
    )


def mark_read(notification: Notification, user: User, now: datetime | None = None) -> None:
    if notification.read_at is None and is_visible_to(notification, user):
        notification.read_at = now or utcnow()


def backfill_user_notifications(db: Session, user: User) -> int:
    """OAuth 验证账号成功后，把按 UUID 预投递的通知关联到当前账号。"""

    if not user.minecraft_uuid:
        return 0
    rows = db.scalars(
        select(Notification).where(
            Notification.player_uuid == user.minecraft_uuid,
            Notification.user_id.is_(None),
        )
    ).all()
    for row in rows:
        row.user_id = user.id
    return len(rows)
