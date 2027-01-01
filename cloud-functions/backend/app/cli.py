"""运维命令行：创建管理员、重置密码、初始化数据库、种子测试账号（仅本地）。

用法（在 backend 目录下）：
    .venv\\Scripts\\python.exe -m app.cli create-admin --username admin
    .venv\\Scripts\\python.exe -m app.cli reset-password --username admin
    .venv\\Scripts\\python.exe -m app.cli init-db
    .venv\\Scripts\\python.exe -m app.cli seed-test-accounts
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Sequence

from sqlalchemy import select

from .config import Settings, load_settings
from .database import build_engine, build_session_factory, init_database
from .models import User
from .security import hash_password
from .services.accounts import promote_bootstrap_admin
from .services.settings_service import ensure_default_settings
from .services.storage_config import get_storage_config, validate_and_prepare_storage_root
from .services.test_accounts import public_test_account_rows, seed_test_accounts
from .utils import normalize_minecraft_uuid, normalize_username


def _prepare(settings: Settings):
    engine = build_engine(settings)
    init_database(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as db:
        ensure_default_settings(db)
    return engine, session_factory


def _validate_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("密码至少 8 个字符")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("密码 UTF-8 编码后不能超过 72 字节")
    return password


def _read_password(args: argparse.Namespace) -> str:
    if getattr(args, "password", None):
        return _validate_password(args.password)
    first = getpass.getpass("密码（输入不回显）: ")
    second = getpass.getpass("再次输入密码: ")
    if first != second:
        raise ValueError("两次输入的密码不一致")
    return _validate_password(first)


def cmd_init_db(args: argparse.Namespace, settings: Settings) -> int:
    engine, session_factory = _prepare(settings)
    try:
        with session_factory() as db:
            print("数据库已初始化，默认设置已写入。")
            if settings.r2_enabled:
                print(f"文件存储：Cloudflare R2（bucket={settings.r2_bucket.strip()}，本地 storage_root 不生效）")
            else:
                config = get_storage_config(db, settings)
                root = validate_and_prepare_storage_root(str(config.effective_root), settings)
                print(f"存储根目录：{root}（子目录 models/ covers/ tmp/ 已就绪）")
        return 0
    finally:
        engine.dispose()


def cmd_migrate_db(args: argparse.Namespace, settings: Settings) -> int:
    """线上首次部署 / 升级建表：优先 DATABASE_URL_UNPOOLED（direct），否则回退 DATABASE_URL。

    不使用应用运行时的 pooled 连接；使用 NullPool 一次性连接执行迁移后立即释放。
    仅输出驱动 / 目标数据库类型，不打印连接串、用户名、密码或 Token。
    """

    migration_url = settings.migration_database_url
    migration_settings = settings.model_copy(update={"database_url": migration_url})
    engine = build_engine(migration_settings, migration=True)
    try:
        init_database(engine)
        dialect = engine.dialect.name
        print(f"数据库迁移完成（dialect={dialect}，migration_url={'unpooled/direct' if settings.database_url_unpooled.strip() else 'DATABASE_URL'}）。")
        return 0
    finally:
        engine.dispose()


def cmd_promote_admin(args: argparse.Namespace, settings: Settings) -> int:
    """安全的一次性管理员提升 / 数据库修复：

    只提升已存在、已验证（minecraft_verified_at 非空）、未删除且 status=active 的指定 UUID 账号；
    不创建新账号、不恢复 disabled / deleted / pending 账号、不修改密码或 OAuth 配置。
    线上修复优先使用 DIRECT 连接串 DATABASE_URL_UNPOOLED（未设置时回退 DATABASE_URL）。
    输出仅包含 username / user_id / 状态，不打印连接串或密钥。
    """

    raw_uuid = (getattr(args, "minecraft_uuid", None) or settings.bootstrap_admin_minecraft_uuid or "").strip()
    if not raw_uuid:
        raise ValueError("需要 --minecraft-uuid 或环境变量 BOOTSTRAP_ADMIN_MINECRAFT_UUID")
    normalized = normalize_minecraft_uuid(raw_uuid)
    engine = build_engine(settings, migration=True)
    try:
        session_factory = build_session_factory(engine)
        with session_factory() as db:
            user = db.scalar(
                select(User).where(
                    User.minecraft_uuid == normalized,
                    User.deleted_at.is_(None),
                )
            )
            if user is None:
                print("未找到该 UUID 对应的未删除账号；请确认 UUID 或先完成 Microsoft OAuth 登录创建账号。", file=sys.stderr)
                return 1
            if user.minecraft_verified_at is None:
                print(f"账号 {user.username}（user_id={user.id}）尚未完成正版验证，拒绝提升管理员。", file=sys.stderr)
                return 1
            if user.status != "active":
                print(
                    f"账号 {user.username}（user_id={user.id}）当前状态为 {user.status}，不是 active；"
                    "请先在后台恢复 / 启用 / 审批后再提升。",
                    file=sys.stderr,
                )
                return 1
            if user.role == "admin":
                print(f"账号 {user.username}（user_id={user.id}）已经是管理员，无需修改。")
                return 0
            previous_role = user.role
            user.role = "admin"
            db.commit()
            print(
                f"已提升为管理员：username={user.username} user_id={user.id} "
                f"role={previous_role}->admin uuid={normalized}"
            )
            return 0
    finally:
        engine.dispose()


def cmd_create_admin(args: argparse.Namespace, settings: Settings) -> int:
    username = normalize_username(args.username)
    mc_uuid = normalize_minecraft_uuid(args.minecraft_uuid) if args.minecraft_uuid else None
    password = _read_password(args)
    engine, session_factory = _prepare(settings)
    try:
        with session_factory() as db:
            if db.scalar(select(User.id).where(User.username == username)) is not None:
                print(f"用户名 {username} 已存在；如需改密请使用 reset-password。", file=sys.stderr)
                return 1
            admin = User(
                username=username,
                password_hash=hash_password(password, settings.bcrypt_rounds),
                minecraft_uuid=mc_uuid,
                role="admin",
                status="active",
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            print(f"管理员已创建：id={admin.id} username={admin.username}")
            return 0
    finally:
        engine.dispose()


def cmd_reset_password(args: argparse.Namespace, settings: Settings) -> int:
    username = normalize_username(args.username)
    password = _read_password(args)
    engine, session_factory = _prepare(settings)
    try:
        with session_factory() as db:
            user = db.scalar(select(User).where(User.username == username))
            if user is None:
                print(f"用户 {username} 不存在。", file=sys.stderr)
                return 1
            user.password_hash = hash_password(password, settings.bcrypt_rounds)
            db.commit()
            print(f"已重置用户 {username} 的密码。")
            return 0
    finally:
        engine.dispose()


def cmd_seed_test_accounts(args: argparse.Namespace, settings: Settings) -> int:
    """仅本地 / 测试环境：创建固定密码的 admin / test_author / test_player。"""

    engine, session_factory = _prepare(settings)
    try:
        with session_factory() as db:
            result = seed_test_accounts(db, settings, reset_passwords=args.reset_passwords)
        print("测试账号种子已处理（本地 / 测试环境专用，生产必须修改密码或关闭）。")
        print(f"  新建：{', '.join(result['created']) or '无'}")
        print(f"  重置为测试值：{', '.join(result['updated']) or '无'}")
        print(f"  已存在跳过：{', '.join(result['skipped']) or '无'}")
        for row in public_test_account_rows():
            print(
                "  {username} / {password} / role={role} / uuid={uuid}".format(
                    username=row["username"],
                    password=row["password"],
                    role=row["role"],
                    uuid=row["minecraft_uuid"] or "（无）",
                )
            )
        return 0
    finally:
        engine.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="YSM 模型授权平台运维命令行（阶段一）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-db", help="建表并写入默认系统设置")
    p_init.set_defaults(func=cmd_init_db)

    p_migrate = sub.add_parser(
        "migrate-db",
        help="线上迁移 / 建表：优先使用 DATABASE_URL_UNPOOLED（Neon direct），否则回退 DATABASE_URL",
    )
    p_migrate.set_defaults(func=cmd_migrate_db)

    p_promote = sub.add_parser(
        "promote-admin",
        help="安全一次性修复：把已存在、已验证且 active 的指定 Minecraft UUID 账号提升为管理员",
    )
    p_promote.add_argument(
        "--minecraft-uuid",
        help="目标正版 UUID（可省略，则读取环境变量 BOOTSTRAP_ADMIN_MINECRAFT_UUID）",
    )
    p_promote.set_defaults(func=cmd_promote_admin)

    p_admin = sub.add_parser("create-admin", help="创建初始管理员（role=admin, status=active）")
    p_admin.add_argument("--username", required=True, help="管理员用户名（3-32 位字母/数字/_.-）")
    p_admin.add_argument("--password", help="密码；省略则交互式不回显输入（推荐）")
    p_admin.add_argument("--minecraft-uuid", help="管理员的正版 Minecraft UUID（可选）")
    p_admin.set_defaults(func=cmd_create_admin)

    p_reset = sub.add_parser("reset-password", help="重置任意已存在账号的密码")
    p_reset.add_argument("--username", required=True)
    p_reset.add_argument("--password", help="新密码；省略则交互式不回显输入（推荐）")
    p_reset.set_defaults(func=cmd_reset_password)

    p_seed = sub.add_parser(
        "seed-test-accounts",
        help="本地/测试：创建 admin / test_author / test_player 固定密码测试账号（生产勿用）",
    )
    p_seed.add_argument(
        "--reset-passwords",
        action="store_true",
        help="把已存在的 test_author / test_player 重置为文档测试密码（不会改动现有 admin）",
    )
    p_seed.set_defaults(func=cmd_seed_test_accounts)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args, load_settings())
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
