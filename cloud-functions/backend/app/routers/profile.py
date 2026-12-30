"""账号管理 / 个人资料：仅当前登录用户可以查看并修改自己的 display_name / bio。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, status

from ..deps import CurrentUser, DbSession
from ..schemas import ProfileUpdate, UserOut
from ..services.profiles import display_name_taken
from ..utils import clean_bio, clean_display_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/profile", tags=["个人资料"])


@router.get("", response_model=UserOut)
def get_my_profile(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("", response_model=UserOut)
def update_my_profile(payload: ProfileUpdate, db: DbSession, user: CurrentUser) -> UserOut:
    if payload.display_name is not None:
        try:
            display_name = clean_display_name(payload.display_name)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        if display_name_taken(db, display_name, exclude_user_id=user.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "display_name_taken", "message": "该显示名称已被占用"},
            )
        user.display_name = display_name
    if payload.bio is not None:
        if user.role not in ("author", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="只有作者可以编辑作者简介 bio",
            )
        try:
            user.bio = clean_bio(payload.bio)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    db.commit()
    db.refresh(user)
    logger.info("profile updated user_id=%s", user.id)
    return UserOut.model_validate(user)
