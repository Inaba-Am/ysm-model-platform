"""每玩家有效授权上限与并发保护。

计数口径：仅统计 ``authorizations.status = "active"`` 的记录，按规范化
``player_uuid`` 汇总；已撤销 / 待撤销 / 待清理 / 已清理不计入。上限只限制
新增或重新激活授权，不自动撤销已有超限授权。
"""

from __future__ import annotations

import hashlib
import threading
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Authorization
from .settings_service import MAX_AUTHORIZATIONS_PER_PLAYER, get_int_setting

# SQLite / 单进程本地场景：串行化同一进程内的授权新增（提交完成前不释放）
_LOCAL_AUTHORIZATION_LOCK = threading.RLock()


def get_max_authorizations_per_player(db: Session, settings: Settings) -> int:
    """后台 system_settings 覆盖环境变量 / Settings 默认值；0 表示不限制。"""

    return get_int_setting(
        db,
        MAX_AUTHORIZATIONS_PER_PLAYER,
        settings.max_authorizations_per_player,
        minimum=0,
        maximum=1_000_000,
    )


def count_active_authorizations(db: Session, player_uuid: str) -> int:
    """该 UUID 当前 status=active 的有效授权数。"""

    count = db.scalar(
        select(func.count())
        .select_from(Authorization)
        .where(
            Authorization.player_uuid == player_uuid,
            Authorization.status == "active",
        )
    )
    return int(count or 0)


def authorization_limit_detail(max_allowed: int, *, manual: bool = False) -> dict[str, str]:
    """统一的 409 detail；manual=True 用于作者 / 管理员手动 UUID 授权提示。"""

    if manual:
        message = f"该 UUID 已达到最大有效授权数（{max_allowed}），无法继续分配"
    else:
        message = f"每个玩家最多拥有 {max_allowed} 个有效授权，请先取消部分模型授权后再领取"
    return {"code": "authorization_limit_reached", "message": message}


@contextmanager
def authorization_limit_guard(db: Session, player_uuid: str) -> Iterator[None]:
    """串行化同一 UUID 的授权计数 + 插入 / 重新激活 + 提交。

    - PostgreSQL：事务级 advisory lock（按 UUID 哈希），多实例共享，提交 / 回滚释放。
    - SQLite / 其他：进程内可重入锁，覆盖计数到提交的完整窗口。
    """

    bind = db.get_bind()
    dialect = bind.dialect.name if bind is not None else ""
    if dialect == "postgresql":
        # 清理路由中进入 guard 前可能已开启的只读事务，确保拿到锁后读取最新已提交数据
        db.rollback()
        key = int.from_bytes(hashlib.sha256(player_uuid.encode("utf-8")).digest()[:8], "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
        db.expire_all()
        yield
        return
    with _LOCAL_AUTHORIZATION_LOCK:
        db.rollback()
        db.expire_all()
        yield


@contextmanager
def share_link_claim_guard(db: Session, link_id: int) -> Iterator[None]:
    """串行化同一分享链接的 claim_count 校验 + 递增 + 授权插入。

    调用方先持有 authorization_limit_guard（按玩家 UUID），再进入本 guard：
    PostgreSQL 额外获取按 link_id 派生的事务级 advisory lock；SQLite 由外层
    可重入进程锁覆盖（此处仅重入一次，不 rollback 以免释放外层事务锁）。
    """

    bind = db.get_bind()
    dialect = bind.dialect.name if bind is not None else ""
    if dialect == "postgresql":
        key = int.from_bytes(
            hashlib.sha256(f"share-link:{link_id}".encode("utf-8")).digest()[:8],
            "big",
            signed=True,
        )
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
        db.expire_all()
        yield
        return
    with _LOCAL_AUTHORIZATION_LOCK:
        yield
