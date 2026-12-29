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


TEST_ADMIN = TestAccountSpec(
    username="admin",
    password="YesAdmin#2026",
    role="admin",
    minecraft_uuid=None,
    minecraft_name=None,
)
TEST_AUTHOR = TestAccountSpec(
    username="test_author",
    password="YesAuthor#2026",
    role="author",
    minecraft_uuid="22222222-2222-4222-8222-222222222222",
    minecraft_name="TestAuthor",
)
TEST_PLAYER = TestAccountSpec(
    username="test_player",
    password="YesPlayer#2026",
    role="player",
    minecraft_uuid="11111111-1111-4111-8111-111111111111",
    minecraft_name="TestPlayer",
)

TEST_ACCOUNTS = (TEST_ADMIN, TEST_AUTHOR, TEST_PLAYER)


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
            updated.append(spec.username)
        else:
            skipped.append(spec.username)
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}


def public_test_account_rows() -> list[dict[str, str | None]]:
    """供文档 / 脚本打印的测试账号说明（仅本地测试凭据）。"""

    return [
        {
            "username": spec.username,
            "password": spec.password,
            "role": spec.role,
            "minecraft_uuid": spec.minecraft_uuid,
            "minecraft_name": spec.minecraft_name,
        }
        for spec in TEST_ACCOUNTS
    ]
