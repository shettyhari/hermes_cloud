"""Symmetric encryption for secrets stored in PostgreSQL (provider API keys, agent server keys)."""
import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.CREDENTIALS_ENCRYPTION_KEY.strip()
    if not key:
        # Stable fallback so existing installs work without a new env var; set
        # CREDENTIALS_ENCRYPTION_KEY to decouple it from the JWT secret.
        digest = hashlib.sha256(("hermes-cloud-credentials:" + settings.JWT_SECRET_KEY).encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Stored secret cannot be decrypted (encryption key changed?)") from exc


def mask_secret(value: str) -> str:
    return f"••••{value[-4:]}" if len(value) >= 8 else "••••"
