"""账号 UUID 占用修复、软删除恢复等账号生命周期辅助。"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import User
from .profiles import display_name_taken, unique_display_name


class AccountRestoreError(Exception):
    """恢复软删除账号失败（UUID 或显示名冲突）。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def release_legacy_uuid_claims(db: Session, minecraft_uuid: str) -> int:
    """放开历史未验证账号对 UUID 的占用，让新验证的 OAuth / 测试账号取得唯一所有权。

    旧约束只对已验证账号唯一，因此历史上可能存在未验证手填账号与已验证账号共用同一 UUID。
    新约束只对未软删除记录唯一：未验证旧账号不被删除、不被升级为已验证，只清空其 UUID，
    保留用户名、密码与原密码登录能力；调用方负责提交事务。
    """

    result = db.execute(
        update(User)
        .where(
            User.minecraft_uuid == minecraft_uuid,
            User.deleted_at.is_(None),
            User.minecraft_verified_at.is_(None),
        )
        .values(minecraft_uuid=None)
    )
    return int(result.rowcount or 0)


def restore_soft_deleted_user(db: Session, user: User) -> User:
    """恢复软删除账号：清除 deleted_at、状态恢复 active，保留原用户名 / UUID / 角色 / 授权与令牌。

    - 若该 UUID 已被另一个未删除账号占用：拒绝并抛 AccountRestoreError(minecraft_uuid_conflict)；
    - 若显示名已被另一个未删除账号占用：自动追加后缀保证部分唯一索引成立；
    - 已经未删除的账号原样返回（幂等）。
    """

    if user.deleted_at is None and user.status != "deleted":
        return user
    if user.minecraft_uuid:
        conflict = db.scalar(
            select(User).where(
                User.id != user.id,
                User.deleted_at.is_(None),
                User.minecraft_uuid == user.minecraft_uuid,
            )
        )
        if conflict is not None:
            raise AccountRestoreError(
                "minecraft_uuid_conflict",
                f"该 Minecraft UUID 已被账号 {conflict.username} 绑定，无法恢复；请先处理占用账号",
            )
    if user.display_name and display_name_taken(db, user.display_name, exclude_user_id=user.id):
        user.display_name = unique_display_name(
            db,
            user.display_name,
            suffix=user.minecraft_uuid or f"user{user.id}",
            exclude_user_id=user.id,
        )
    user.deleted_at = None
    user.status = "active"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountRestoreError(
            "account_restore_conflict", "恢复失败：UUID 或显示名称已被其他未删除账号占用"
        ) from None
    db.refresh(user)
    return user
