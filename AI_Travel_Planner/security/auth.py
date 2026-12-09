"""Password hashing, opaque server-side sessions, and role-based dependencies."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from fastapi import Depends, HTTPException, Request, Response, status

from config import Config
from database.db import (
    create_session,
    delete_session,
    get_session,
    get_user_by_email,
    get_user_by_id,
    rotate_session_csrf,
)

SESSION_COOKIE = "voyageai_session"
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset({"users:read", "plans:read:own", "plans:write:own", "plans:delete:own"}),
    "user": frozenset({"plans:read:own", "plans:write:own", "plans:delete:own"}),
    "agent": frozenset({"agent:assigned-task"}),
}
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(
    b"invalid-login-timing-value",
    bcrypt.gensalt(rounds=12),
)


@dataclass(frozen=True)
class Principal:
    """Authenticated user identity and server-side session reference."""

    user_id: int
    email: str
    role: str
    session_hash: str


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> bytes:
    """Hash a password with bcrypt after enforcing its byte-length limit."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must be at most 72 UTF-8 bytes.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12))


def verify_password(password: str, password_hash: bytes | str | None) -> bool:
    """Constant-work bcrypt verification, including unknown email addresses."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        bcrypt.checkpw(b"invalid-login-timing-value", _DUMMY_PASSWORD_HASH)
        return False
    candidate = password_bytes
    stored = (
        password_hash.encode("ascii")
        if isinstance(password_hash, str)
        else password_hash
    )
    if stored is None:
        stored = _DUMMY_PASSWORD_HASH
    try:
        return bcrypt.checkpw(candidate, stored)
    except ValueError:
        bcrypt.checkpw(candidate, _DUMMY_PASSWORD_HASH)
        return False


def issue_session(response: Response, user_id: int) -> dict[str, Any]:
    """Create a hashed server-side session and return safe user/CSRF metadata."""
    session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=Config.SESSION_TTL_SECONDS
    )
    session_hash = _digest(session_token)
    create_session(
        session_hash=session_hash,
        csrf_hash=_digest(csrf_token),
        user_id=user_id,
        expires_at=expires_at.isoformat(),
    )
    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=500, detail="Unable to create a session.")
    response.set_cookie(
        key=SESSION_COOKIE,
        value=session_token,
        max_age=Config.SESSION_TTL_SECONDS,
        httponly=True,
        secure=Config.SECURE_COOKIES,
        samesite="lax",
        path="/",
    )
    return {
        "user": {"id": user["id"], "email": user["email"], "role": user["role"]},
        "csrf_token": csrf_token,
    }


def get_current_principal(request: Request) -> Principal:
    """Resolve the cookie to an active user and enforce CSRF on mutations."""
    session_token = request.cookies.get(SESSION_COOKIE)
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
        )
    session_hash = _digest(session_token)
    session = get_session(session_hash)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired; sign in again.",
        )

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf_token = request.headers.get("X-CSRF-Token", "")
        if not csrf_token or not hmac.compare_digest(
            _digest(csrf_token),
            str(session["csrf_hash"]),
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed.",
            )

    user = get_user_by_id(int(session["user_id"]))
    if user is None or not user["is_active"]:
        delete_session(session_hash)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable.",
        )
    if user["role"] not in {"user", "admin"}:
        delete_session(session_hash)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent identities cannot use interactive user routes.",
        )
    return Principal(
        user_id=int(user["id"]),
        email=str(user["email"]),
        role=str(user["role"]),
        session_hash=session_hash,
    )


def current_principal(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    """Dependency alias for authenticated routes."""
    return principal


def require_admin(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    """Require the administrator role."""
    if principal.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return principal


def refresh_csrf_token(principal: Principal) -> str:
    """Rotate a session's CSRF token without exposing the session bearer token."""
    csrf_token = secrets.token_urlsafe(32)
    rotate_session_csrf(principal.session_hash, _digest(csrf_token))
    return csrf_token


def revoke_session(principal: Principal, response: Response) -> None:
    """Revoke the current server-side session and clear its browser cookie."""
    delete_session(principal.session_hash)
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        secure=Config.SECURE_COOKIES,
        httponly=True,
        samesite="lax",
    )


def authenticate(email: str, password: str) -> dict[str, Any] | None:
    """Return a safe account record after normalized email/password verification."""
    user = get_user_by_email(email.strip().lower())
    password_hash = user["password_hash"] if user is not None else None
    if not verify_password(password, password_hash):
        return None
    if user is None or not user["is_active"] or user["role"] not in {"user", "admin"}:
        return None
    return user
