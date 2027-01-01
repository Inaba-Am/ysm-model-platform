"""跨路由复用的输入规范化工具。"""

from __future__ import annotations

import re
import uuid

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,32}$")
_DISPLAY_NAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fff.\-· ]{2,32}$")
_DISPLAY_NAME_RESERVED = frozenset(
    {
        "admin",
        "administrator",
        "root",
        "system",
        "official",
        "moderator",
        "mod",
        "support",
        "staff",
        "gm",
        "yes",
        "客服",
        "管理员",
        "官方",
        "官方人员",
        "官方团队",
        "系统",
        "系统管理员",
    }
)
_DISPLAY_NAME_SENSITIVE_PARTS = (
    "管理员",
    "官方",
    "客服",
    "系统",
    "admin",
    "official",
    "moderator",
    "support",
)


def normalize_minecraft_uuid(value: str) -> str:
    """接受带/不带连字符、大小写任意的 UUID，统一为小写标准 36 位格式。"""

    if not isinstance(value, str) or not value.strip():
        raise ValueError("minecraft_uuid 不能为空")
    try:
        return str(uuid.UUID(value.strip()))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("minecraft_uuid 不是合法的 UUID") from exc


def clean_model_name(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("模型名称必须是字符串")
    name = value.strip()
    if not name:
        raise ValueError("模型名称不能为空")
    if len(name) > 128:
        raise ValueError("模型名称不能超过 128 个字符")
    if name in {".", ".."}:
        raise ValueError("模型名称不合法")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        raise ValueError("模型名称不能包含控制字符")
    if "/" in name or "\\" in name:
        raise ValueError("模型名称不能包含路径分隔符")
    return name


def clean_model_version(value: str | None) -> str:
    """模型版本标签：可填；空 / 全空白保存为“未标注”，最长 64 字符且无控制字符。"""

    if value is None:
        return "未标注"
    if not isinstance(value, str):
        raise ValueError("版本必须是字符串")
    text = value.strip()
    if not text:
        return "未标注"
    if len(text) > 64:
        raise ValueError("版本不能超过 64 个字符")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError("版本不能包含控制字符")
    return text


def clean_model_description(value: str | None) -> str:
    """模型简介：允许换行 / 制表符，最长 5000 字符。"""

    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("简介必须是字符串")
    text = value.strip()
    if len(text) > 5000:
        raise ValueError("简介不能超过 5000 个字符")
    if any((ord(ch) < 32 and ch not in "\n\r\t") or ord(ch) == 127 for ch in text):
        raise ValueError("简介不能包含控制字符")
    return text


def _clean_optional_model_label(value: str | None, *, label: str) -> str | None:
    """模型作者 / 出处等可选短标签：trim、空值归一为 None、拒绝控制字符，最长 100 字符。"""

    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{label}必须是字符串")
    text = value.strip()
    if not text:
        return None
    if len(text) > 100:
        raise ValueError(f"{label}不能超过 100 个字符")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError(f"{label}不能包含控制字符")
    return text


def clean_model_creator(value: str | None) -> str | None:
    """模型作者（原作者）可选标签；空值保存为 None。"""

    return _clean_optional_model_label(value, label="模型作者")


def clean_model_source(value: str | None) -> str | None:
    """模型出处可选标签；空值保存为 None。"""

    return _clean_optional_model_label(value, label="模型出处")


def normalize_username(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("用户名必须是字符串")
    username = value.strip().lower()
    if not _USERNAME_RE.fullmatch(username):
        raise ValueError("用户名需为 3-32 位小写字母、数字、下划线、点或连字符")
    return username


def normalize_sha256(value: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value.strip()):
        raise ValueError("sha256_hash 必须是 64 位十六进制字符串")
    return value.strip().lower()


def clean_display_name(value: str) -> str:
    """平台别名：2-32 字符，仅字母 / 数字 / 中文 / `_ . - ·` / 空格；拒绝保留词与敏感冒用词。"""

    if not isinstance(value, str):
        raise ValueError("显示名称必须是字符串")
    raw = value.strip()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError("显示名称不能包含换行、制表符等控制字符")
    name = re.sub(r" +", " ", raw)
    if not (2 <= len(name) <= 32):
        raise ValueError("显示名称长度需为 2-32 个字符")
    if not _DISPLAY_NAME_RE.fullmatch(name):
        raise ValueError("显示名称只能包含中英文、数字、空格以及 _ . - ·，不能包含特殊符号或控制字符")
    folded = name.casefold()
    if folded in _DISPLAY_NAME_RESERVED or any(part in folded for part in _DISPLAY_NAME_SENSITIVE_PARTS):
        raise ValueError("显示名称包含保留词或敏感冒用词，请换一个")
    return name


def clean_bio(value: str | None) -> str | None:
    """作者简介：可空，最多 1000 字符，允许换行 / 制表符。"""

    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("简介必须是字符串")
    text = value.strip()
    if not text:
        return None
    if len(text) > 1000:
        raise ValueError("作者简介不能超过 1000 个字符")
    if any((ord(ch) < 32 and ch not in "\n\r\t") or ord(ch) == 127 for ch in text):
        raise ValueError("作者简介不能包含控制字符")
    return text


def is_valid_http_url(value: str) -> bool:
    from urllib.parse import urlparse

    if not isinstance(value, str) or len(value) > 2048:
        return False
    if any(ch.isspace() or ord(ch) < 32 for ch in value):
        return False
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)
