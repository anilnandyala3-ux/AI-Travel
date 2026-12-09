"""Authenticated encryption for persisted travel-plan payloads."""

from __future__ import annotations

import json
import base64
import hashlib
import hmac
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from config import Config


class EncryptionConfigurationError(RuntimeError):
    """Raised when secure plan storage is unavailable or misconfigured."""


class EncryptedDataError(RuntimeError):
    """Raised when encrypted plan data cannot be safely decoded."""


def _fernet() -> Fernet:
    key = Config.DATA_ENCRYPTION_KEY
    if not key:
        raise EncryptionConfigurationError(
            "Encrypted storage is not configured. Set DATA_ENCRYPTION_KEY."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise EncryptionConfigurationError(
            "DATA_ENCRYPTION_KEY must be a valid Fernet key."
        ) from exc


def validate_encryption_key() -> None:
    """Fail closed if encryption at rest is not configured correctly."""
    _fernet()


def email_lookup_digest(email: str) -> str:
    """Create a keyed lookup digest so account emails need not be stored in plaintext."""
    key = Config.DATA_ENCRYPTION_KEY.encode("ascii") if Config.DATA_ENCRYPTION_KEY else b""
    try:
        key_bytes = base64.urlsafe_b64decode(key)
        _fernet()
    except (ValueError, UnicodeEncodeError) as exc:
        raise EncryptionConfigurationError(
            "DATA_ENCRYPTION_KEY must be a valid Fernet key."
        ) from exc
    normalized = email.strip().lower().encode("utf-8")
    return hmac.new(key_bytes, b"voyageai-email-lookup:" + normalized, hashlib.sha256).hexdigest()


def encrypt_json(value: dict[str, Any]) -> str:
    """Serialize and encrypt a plan without retaining plaintext in SQLite."""
    try:
        payload = json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise EncryptedDataError("Plan data is not valid JSON.") from exc
    return _fernet().encrypt(payload.encode("utf-8")).decode("ascii")


def decrypt_json(token: str) -> dict[str, Any]:
    """Authenticate and decode an encrypted plan payload."""
    try:
        payload = _fernet().decrypt(token.encode("ascii"))
        value = json.loads(payload)
    except (InvalidToken, UnicodeEncodeError, json.JSONDecodeError) as exc:
        raise EncryptedDataError("Stored plan data could not be authenticated.") from exc
    if not isinstance(value, dict):
        raise EncryptedDataError("Stored plan data has an invalid shape.")
    return value
