"""账号生命周期辅助：UUID 占用修复、软删除恢复、永久删除清理与 bootstrap 管理员提升。"""

from __future__ import annotations

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import (
    Authorization,
    ClientToken,
    Model,
    Notification,
    OAuthLoginCode,
    User,
)
from ..utils import normalize_minecraft_uuid
from .profiles import display_name_taken, unique_display_name


class AccountRestoreError(Exception):
    """恢复软删除账号失败（UUID 或显示名冲突）。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class AccountHardDeleteError(Exception):
    """永久删除账号被保护规则拒绝或数据库冲突。"""

    def __init__(self, code: str, message: str, extra: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra or {}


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


def active_admin_count(db: Session, *, exclude_id: int | None = None) -> int:
    query = select(func.count()).select_from(User).where(
        User.role == "admin",
        User.status == "active",
        User.deleted_at.is_(None),
    )
    if exclude_id is not None:
        query = query.where(User.id != exclude_id)
    return int(db.scalar(query) or 0)


def assert_hard_delete_allowed(db: Session, user: User) -> None:
    """永久删除前的保护检查（路由在二次确认前调用，服务内再确认一次）。"""

    if user.role == "admin" and user.deleted_at is None and user.status == "active":
        if active_admin_count(db, exclude_id=user.id) == 0:
            raise AccountHardDeleteError("last_admin", "不能永久删除最后一个活跃管理员")
    all_models = int(
        db.scalar(
            select(func.count()).select_from(Model).where(Model.author_id == user.id)
        )
        or 0
    )
    if all_models:
        unhandled = int(
            db.scalar(
                select(func.count())
                .select_from(Model)
                .where(
                    Model.author_id == user.id,
                    Model.status.notin_(("taken_down", "deleted", "purged")),
                )
            )
            or 0
        )
        if unhandled:
            raise AccountHardDeleteError(
                "author_has_models",
                f"该作者仍有 {unhandled} 个未处理模型，请先转移作者或下架模型",
                {"count": unhandled},
            )
        # models.author_id 是 ondelete RESTRICT 的审计外键；即使模型已下架 / 删除 / 清理，
        # 其历史行仍保留 author_id，不能物理删除账号行，必须先转移这些模型的作者。
        raise AccountHardDeleteError(
            "author_has_models",
            f"该作者名下仍有 {all_models} 个已下架或历史模型记录受外键审计保护，永久删除前请先转移这些模型的作者",
            {"count": all_models},
        )


def hard_delete_user(db: Session, user: User) -> dict[str, int]:
    """真正物理删除账号行，并清理个人关联数据（调用方负责权限与二次确认）。

    - 不删除其它账号 / 模型文件；models.author_id 外键 RESTRICT，仍有任何模型行时拒绝。
    - client_tokens、OAuth 登录兑换码、该账号相关通知物理删除；
    - authorizations.user_id 置 NULL，按 player_uuid 保留授权（同 UUID 重新注册后可再关联）；
    - 用户名 / UUID 唯一占用随 users 行消失，立即释放。
    """

    assert_hard_delete_allowed(db, user)
    user_id = user.id
    minecraft_uuid = user.minecraft_uuid
    client_tokens_deleted = int(
        db.execute(delete(ClientToken).where(ClientToken.user_id == user_id)).rowcount or 0
    )
    notification_filter = Notification.user_id == user_id
    if minecraft_uuid:
        # 仅清理已绑定到本账号的通知，以及尚未绑定账号、按本 UUID 预投递的通知；
        # 不误删另一个仍活跃账号（若曾软删除同 UUID 墓碑后重注册）的通知。
        notification_filter = or_(
            notification_filter,
            and_(Notification.user_id.is_(None), Notification.player_uuid == minecraft_uuid),
        )
    notifications_deleted = int(
        db.execute(delete(Notification).where(notification_filter)).rowcount or 0
    )
    oauth_codes_deleted = int(
        db.execute(delete(OAuthLoginCode).where(OAuthLoginCode.user_id == user_id)).rowcount or 0
    )
    authorizations_unlinked = int(
        db.execute(
            update(Authorization)
            .where(Authorization.user_id == user_id)
            .values(user_id=None)
        ).rowcount
        or 0
    )
    try:
        deleted_rows = int(db.execute(delete(User).where(User.id == user_id)).rowcount or 0)
        if deleted_rows != 1:
            raise AccountHardDeleteError("account_delete_conflict", "账号已不存在，请刷新用户列表")
        db.commit()
    except AccountHardDeleteError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise AccountHardDeleteError(
            "account_delete_conflict",
            "永久删除失败：账号仍有关联数据或外键占用，请刷新后重试",
        ) from None
    except Exception:
        db.rollback()
        raise
    try:
        db.expunge(user)
    except Exception:
        pass
    return {
        "client_tokens_deleted": client_tokens_deleted,
        "notifications_deleted": notifications_deleted,
        "oauth_codes_deleted": oauth_codes_deleted,
        "authorizations_unlinked": authorizations_unlinked,
    }


def promote_bootstrap_admin(
    db: Session, minecraft_uuid: str, *, active_only: bool = False
) -> tuple[User | None, bool]:
    """把 BOOTSTRAP_ADMIN_MINECRAFT_UUID 对应的已存在账号提升为管理员。

    返回 (user, changed)；只处理已通过正版验证且未删除的账号，不恢复 disabled 账号。
    ``active_only=True`` 用于启动自愈（只提升当前 active 账号）；OAuth 登录路径允许把
    pending 的 bootstrap 账号直接提升为 active 管理员（与既有首次登录语义一致）。
    调用方负责提交事务。
    """

    try:
        normalized = normalize_minecraft_uuid(minecraft_uuid)
    except ValueError:
        return None, False
    user = db.scalar(
        select(User).where(
            User.minecraft_uuid == normalized,
            User.minecraft_verified_at.is_not(None),
            User.deleted_at.is_(None),
        )
    )
    if user is None or user.status in ("disabled", "deleted"):
        return None, False
    if active_only and user.status != "active":
        return None, False
    changed = False
    if user.role != "admin":
        user.role = "admin"
        changed = True
    if user.status != "active":
        user.status = "active"
        changed = True
    return user, changed
