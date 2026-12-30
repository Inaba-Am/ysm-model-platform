"""删除 / 撤销 / 物理清理的后端二次确认校验。

前端统一确认弹窗收集 ConfirmationRequest；后端每个破坏性接口都重新校验，
不能只靠隐藏按钮或前端校验。
"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import HTTPException, status

from ..schemas import ConfirmationRequest


def _invalid(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={"code": code, "message": message},
    )


def ensure_confirmation(
    confirmation: ConfirmationRequest | None,
    *,
    action: str = "删除",
    object_names: Iterable[str | int | None] = (),
    require_name: bool = False,
    require_immediate: bool = False,
    name_hint: str | None = None,
    allowed_phrases: Iterable[str] | None = None,
) -> ConfirmationRequest:
    """校验统一确认载荷；失败抛 422 且 detail.code 稳定。"""

    if confirmation is None or not confirmation.confirm:
        raise _invalid(
            "confirmation_required",
            f"{action}需要二次确认：请先在确认弹窗中勾选确认，后端不会执行未确认的请求",
        )
    if require_immediate and not confirmation.acknowledge_immediate:
        raise _invalid(
            "confirmation_immediate_required",
            f"{action}是立即执行 / 立即失效操作：请勾选“我确认立即删除”",
        )
    if require_name:
        text = (confirmation.confirm_text or "").strip()
        candidates = {
            str(name).strip().casefold()
            for name in object_names
            if name is not None and str(name).strip()
        }
        if not text or text.casefold() not in candidates:
            hint = name_hint or "对象名称或 ID"
            raise _invalid(
                "confirmation_text_mismatch",
                f"{action}需要输入确认：请在确认框中输入 {hint}",
            )
    if allowed_phrases is not None:
        text = (confirmation.confirm_text or "").strip().casefold()
        phrases = {str(phrase).strip().casefold() for phrase in allowed_phrases}
        if text not in phrases:
            raise _invalid(
                "confirmation_text_mismatch",
                f"{action}需要输入确认口令：请按确认弹窗提示输入",
            )
    return confirmation
