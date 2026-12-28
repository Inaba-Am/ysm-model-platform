"""用应用 SECRET_KEY 派生密钥，对可选的 Microsoft Client Secret 做认证加密（Fernet）。"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

_CONTEXT = b"yes-platform:microsoft-oauth-client-secret:v1:"


class SecretBoxError(Exception):
    """密文无法解密（通常因为 SECRET_KEY 已更换或数据损坏）。不包含任何密文/明文。"""


def _fernet(secret_key: str) -> Fernet:
    derived = hashlib.sha256(_CONTEXT + secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret(secret_key: str, plaintext: str) -> str:
    return _fernet(secret_key).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(secret_key: str, ciphertext: str) -> str:
    try:
        return _fernet(secret_key).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeError) as exc:
        raise SecretBoxError("无法解密已保存的 Microsoft Client Secret，请管理员在后台重新填写") from exc
