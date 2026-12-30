"""本地 / 测试环境用的种子测试账号。

这些账号带固定、公开的测试密码，**只能用于本地开发与自动化测试**。
默认不会自动创建；需要显式调用本服务、运行 scripts/seed_test_accounts.py，
或设置环境变量 SEED_TEST_ACCOUNTS=true 让应用启动时创建。
生产部署必须保持 SEED_TEST_ACCOUNTS=false 并修改 / 删除这些测试账号。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import User, utcnow
from ..security import hash_password


@dataclass(frozen=True)
class TestAccountSpec:
    username: str
    password: str
    role: str
    minecraft_uuid: str | None
    minecraft_name: str | None
    label: str


TEST_ADMIN = TestAccountSpec(
    username="admin",
    password="YesAdmin#2026",
    role="admin",
    minecraft_uuid=None,
    minecraft_name=None,
    label="TestAdmin",
)
TEST_AUTHOR = TestAccountSpec(
    username="test_author",
    password="YesAuthor#2026",
    role="author",
    minecraft_uuid="22222222-2222-4222-8222-222222222222",
    minecraft_name="TestAuthor",
    label="TestAuthor",
)
TEST_PLAYER = TestAccountSpec(
    username="test_player",
    password="YesPlayer#2026",
    role="player",
    minecraft_uuid="11111111-1111-4111-8111-111111111111",
    minecraft_name="TestPlayer",
    label="TestUser",
)

TEST_ACCOUNTS = (TEST_ADMIN, TEST_AUTHOR, TEST_PLAYER)


def dev_login_options() -> list[dict[str, str]]:
    """开发测试登录按钮：TestAdmin / TestAuthor / TestUser。"""

    keys = {"admin": "admin", "author": "author", "player": "user"}
    return [
        {
            "key": keys[spec.role],
            "label": spec.label,
            "role": spec.role,
            "username": spec.username,
        }
        for spec in TEST_ACCOUNTS
    ]


def resolve_test_account(account: str) -> TestAccountSpec | None:
    """解析 dev-login 的 account 参数（支持 admin / author / user 及 Test* 标签，大小写不敏感）。"""

    normalized = account.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    aliases = {
        "admin": TEST_ADMIN,
        "testadmin": TEST_ADMIN,
        "author": TEST_AUTHOR,
        "testauthor": TEST_AUTHOR,
        "user": TEST_PLAYER,
        "testuser": TEST_PLAYER,
        "player": TEST_PLAYER,
        "testplayer": TEST_PLAYER,
    }
    return aliases.get(normalized)


def seed_test_accounts(
    db: Session, settings: Settings, *, reset_passwords: bool = False
) -> dict[str, list[str]]:
    """创建缺失的种子账号；默认不覆盖任何已存在账号（尤其保留现有管理员）。

    返回 `created / updated / skipped` 用户名列表。
    - admin：只在缺失时创建；即使 reset_passwords=True 也不覆盖现有管理员。
    - test_author / test_player：缺失时创建；reset_passwords=True 时恢复密码、角色、
      启用状态与已验证测试 UUID（用于修复被手工改过的测试账号）。
    """

    created: list[str] = []
    updated: list[str] = []
    skipped: list[str] = []
    for spec in TEST_ACCOUNTS:
        existing = db.scalar(select(User).where(User.username == spec.username))
        if existing is None:
            user = User(
                username=spec.username,
                password_hash=hash_password(spec.password, settings.bcrypt_rounds),
                minecraft_uuid=spec.minecraft_uuid,
                minecraft_name=spec.minecraft_name,
                minecraft_verified_at=utcnow() if spec.minecraft_uuid else None,
                role=spec.role,
                status="active",
                deleted_at=None,
                display_name=spec.label,
            )
            db.add(user)
            created.append(spec.username)
            continue
        if reset_passwords and spec.username != TEST_ADMIN.username:
            existing.password_hash = hash_password(spec.password, settings.bcrypt_rounds)
            existing.role = spec.role
            existing.status = "active"
            existing.deleted_at = None
            existing.minecraft_uuid = spec.minecraft_uuid
            existing.minecraft_name = spec.minecraft_name
            existing.minecraft_verified_at = utcnow() if spec.minecraft_uuid else None
            existing.display_name = spec.label
            updated.append(spec.username)
        else:
            skipped.append(spec.username)
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}


def public_test_account_rows() -> list[dict[str, str | None]]:
    """供文档 / 脚本打印的测试账号说明（仅本地测试凭据）。"""

    return [
        {
            "label": spec.label,
            "username": spec.username,
            "password": spec.password,
            "role": spec.role,
            "minecraft_uuid": spec.minecraft_uuid,
            "minecraft_name": spec.minecraft_name,
        }
        for spec in TEST_ACCOUNTS
    ]
