"""登录用户站内通知接口。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from ..deps import CurrentUser, DbSession
from ..models import Notification, utcnow
from ..schemas import NotificationListOut, NotificationOut
from ..services.notifications import (
    is_visible_to,
    list_for_user,
    mark_read,
    unread_count as count_unread,
)

router = APIRouter(prefix="/api/notifications", tags=["通知"])


def _to_out(record: Notification) -> NotificationOut:
    return NotificationOut(
        id=record.id,
        type=record.type,
        title=record.title,
        message=record.message,
        model_id=record.model_id,
        authorization_id=record.authorization_id,
        created_at=record.created_at,
        read_at=record.read_at,
        is_read=record.read_at is not None,
    )


@router.get("", response_model=NotificationListOut)
def list_notifications(
    db: DbSession,
    user: CurrentUser,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationListOut:
    records, total, unread = list_for_user(
        db, user, unread_only=unread_only, limit=limit, offset=offset
    )
    return NotificationListOut(items=[_to_out(row) for row in records], total=total, unread_count=unread)


@router.get("/unread-count")
def get_unread_count(db: DbSession, user: CurrentUser) -> dict[str, int]:
    return {"unread_count": count_unread(db, user)}


@router.post("/read-all")
def mark_all_read(db: DbSession, user: CurrentUser) -> dict[str, int]:
    records, _total, _unread = list_for_user(db, user, unread_only=True, limit=10000, offset=0)
    now = utcnow()
    for record in records:
        mark_read(record, user, now)
    db.commit()
    return {"updated": len(records)}


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(notification_id: int, db: DbSession, user: CurrentUser) -> NotificationOut:
    record = db.get(Notification, notification_id)
    if record is None or not is_visible_to(record, user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="通知不存在")
    mark_read(record, user)
    db.commit()
    db.refresh(record)
    return _to_out(record)
