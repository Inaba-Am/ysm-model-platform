"""独立客户端令牌管理（网页「账号管理 → 客户端令牌」）：当前登录用户只能管理自己的令牌。

令牌明文只在生成 / 重新生成的响应里返回一次；列表、撤销、重新生成都不会回传明文或哈希。
"""

from __future__ import annotations

import logging

from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Response, status
from sqlalchemy import select

from ..deps import CurrentUser, DbSession
from ..models import ClientToken, User, utcnow
from ..schemas import ClientTokenCreate, ClientTokenCreatedOut, ClientTokenOut, ConfirmationRequest
from ..security import (
    client_token_prefix,
    generate_client_token,
    hash_client_token,
)
from ..services.confirmation import ensure_confirmation
from ..utils import normalize_minecraft_uuid

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth/client-tokens", tags=["客户端令牌"])

DEFAULT_CLIENT_TOKEN_LABEL = "客户端令牌"


def _clean_label(raw: str | None) -> str:
    label = (raw or "").strip()
    if not label:
        return DEFAULT_CLIENT_TOKEN_LABEL
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in label):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="令牌名称不能包含控制字符"
        )
    return label


def _verified_uuid(user: User) -> str:
    """只有已完成正版验证且绑定 Minecraft UUID 的账号才能生成客户端令牌。"""

    if not user.minecraft_verified or not user.minecraft_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "minecraft_not_verified",
                "message": "只有完成 Microsoft 正版验证并绑定 Minecraft UUID 的账号才能生成客户端令牌",
            },
        )
    try:
        return normalize_minecraft_uuid(user.minecraft_uuid)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "minecraft_not_verified", "message": "账号的 Minecraft UUID 无效，无法生成客户端令牌"},
        ) from None


def _new_record(user: User, label: str) -> tuple[str, ClientToken]:
    plain = generate_client_token()
    record = ClientToken(
        user_id=user.id,
        minecraft_uuid=_verified_uuid(user),
        label=label,
        token_hash=hash_client_token(plain),
        prefix=client_token_prefix(plain),
        status="active",
        created_at=utcnow(),
    )
    return plain, record


def _created(record: ClientToken, plain: str) -> ClientTokenCreatedOut:
    return ClientTokenCreatedOut(
        id=record.id,
        label=record.label,
        prefix=record.prefix,
        minecraft_uuid=record.minecraft_uuid,
        status=record.status,
        is_active=record.is_active,
        created_at=record.created_at,
        last_used_at=record.last_used_at,
        revoked_at=record.revoked_at,
        token=plain,
    )


def _owned_or_404(db: DbSession, user: User, token_id: int) -> ClientToken:
    record = db.get(ClientToken, token_id)
    # 不属于当前用户时按不存在处理，不泄露其他用户令牌的存在
    if record is None or record.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="客户端令牌不存在")
    return record


@router.get("", response_model=list[ClientTokenOut])
def list_client_tokens(db: DbSession, user: CurrentUser) -> list[ClientToken]:
    """当前登录用户自己的客户端令牌（只含元数据：标签、前缀、时间、状态）。"""

    return list(
        db.scalars(
            select(ClientToken).where(ClientToken.user_id == user.id).order_by(ClientToken.id.desc())
        ).all()
    )


@router.post("", response_model=ClientTokenCreatedOut, status_code=status.HTTP_201_CREATED)
def create_client_token(
    payload: ClientTokenCreate, db: DbSession, user: CurrentUser
) -> ClientTokenCreatedOut:
    """生成独立客户端令牌：明文仅在本响应返回一次，数据库只保存 SHA-256 哈希。"""

    label = _clean_label(payload.label)
    plain, record = _new_record(user, label)
    db.add(record)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("创建客户端令牌失败 user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="创建客户端令牌失败"
        ) from None
    db.refresh(record)
    logger.info(
        "client token created id=%s user_id=%s prefix=%s minecraft_uuid=%s",
        record.id,
        user.id,
        record.prefix,
        record.minecraft_uuid,
    )
    return _created(record, plain)


@router.delete("/{token_id}", response_model=ClientTokenOut)
def revoke_client_token(token_id: int, db: DbSession, user: CurrentUser) -> ClientToken:
    """撤销自己的客户端令牌：立即失效，后续 /api/client/* 请求返回 401。"""

    record = _owned_or_404(db, user, token_id)
    if not record.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "client_token_revoked", "message": "客户端令牌已撤销"},
        )
    record.status = "revoked"
    record.revoked_at = utcnow()
    record.revoked_by_id = user.id
    db.commit()
    db.refresh(record)
    logger.info("client token revoked id=%s user_id=%s", record.id, user.id)
    return record


@router.delete("/{token_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
def permanently_delete_client_token(
    token_id: int,
    db: DbSession,
    user: CurrentUser,
    confirmation: Annotated[ConfirmationRequest | None, Body()] = None,
) -> Response:
    """永久删除自己的一条客户端令牌（有效或已撤销均可）：物理删除记录，立即失效且不可恢复。"""

    record = _owned_or_404(db, user, token_id)
    ensure_confirmation(
        confirmation,
        action="永久删除客户端令牌（不可恢复，对应客户端令牌立即失效）",
        object_names=(record.label, record.prefix, record.id),
        require_name=True,
        require_immediate=True,
        name_hint=f"令牌名称「{record.label}」或 ID「{record.id}」",
    )
    record_id = record.id
    record_label = record.label
    was_active = record.is_active
    db.delete(record)
    db.commit()
    logger.info(
        "client token permanently deleted id=%s user_id=%s was_active=%s",
        record_id,
        user.id,
        was_active,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{token_id}/regenerate",
    response_model=ClientTokenCreatedOut,
    status_code=status.HTTP_201_CREATED,
)
def regenerate_client_token(
    token_id: int, db: DbSession, user: CurrentUser
) -> ClientTokenCreatedOut:
    """重新生成自己的令牌：旧令牌立即撤销，新令牌沿用标签并绑定当前已验证 UUID。"""

    old = _owned_or_404(db, user, token_id)
    if not old.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "client_token_revoked", "message": "客户端令牌已撤销，不能重新生成"},
        )
    plain, record = _new_record(user, old.label)
    now = utcnow()
    old.status = "revoked"
    old.revoked_at = now
    old.revoked_by_id = user.id
    db.add(record)
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("重新生成客户端令牌失败 user_id=%s old_id=%s", user.id, token_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="重新生成客户端令牌失败"
        ) from None
    db.refresh(record)
    logger.info(
        "client token regenerated old_id=%s new_id=%s user_id=%s prefix=%s",
        old.id,
        record.id,
        user.id,
        record.prefix,
    )
    return _created(record, plain)
