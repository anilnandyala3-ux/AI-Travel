"""SQLite persistence with owner-scoped access and encrypted travel plans."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from config import Config
from security.crypto import decrypt_json, email_lookup_digest, encrypt_json


class DatabaseError(Exception):
    """Raised when a database operation fails safely."""


def get_db_path(db_path: Path | str | None = None) -> Path:
    """Resolve and ensure the parent directory exists for SQLite."""
    target = Path(db_path) if db_path else Config.DATABASE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Provide a managed SQLite connection with secure delete enabled."""
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(get_db_path(db_path)), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        if conn is not None:
            conn.rollback()
        raise DatabaseError("SQLite operation failed.") from exc
    except Exception:
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if conn is not None:
            conn.close()


def _create_plan_table(conn: sqlite3.Connection, table_name: str = "travel_plans") -> None:
    if table_name not in {"travel_plans", "travel_plans_secure"}:
        raise ValueError("Invalid internal table name.")
    conn.execute(
        f"""
        CREATE TABLE {table_name} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            encrypted_payload TEXT NOT NULL,
            consent_version TEXT,
            consent_at TEXT
        )
        """
    )


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    return {
        str(row["name"])
        for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def _migrate_legacy_plans(conn: sqlite3.Connection) -> bool:
    """Encrypt old plaintext plan rows while preserving their IDs and payloads."""
    columns = _table_columns(conn, "travel_plans")
    if "encrypted_payload" in columns:
        return False
    if "report_json" not in columns:
        raise DatabaseError("Unrecognized travel-plan schema; refusing unsafe migration.")

    rows = conn.execute(
        "SELECT id, created_at, report_json FROM travel_plans ORDER BY id"
    ).fetchall()
    _create_plan_table(conn, "travel_plans_secure")
    for row in rows:
        try:
            plan = json.loads(row["report_json"])
        except (json.JSONDecodeError, TypeError) as exc:
            raise DatabaseError(
                "A legacy plan could not be decoded; migration was rolled back."
            ) from exc
        if not isinstance(plan, dict):
            raise DatabaseError("A legacy plan has an invalid shape; migration was rolled back.")
        plan.setdefault("created_at", row["created_at"])
        conn.execute(
            """
            INSERT INTO travel_plans_secure (
                id, owner_user_id, created_at, encrypted_payload, consent_version, consent_at
            ) VALUES (?, NULL, ?, ?, NULL, NULL)
            """,
            (
                row["id"],
                row["created_at"],
                encrypt_json(plan),
            ),
        )

    conn.execute("DROP TABLE travel_plans")
    conn.execute("ALTER TABLE travel_plans_secure RENAME TO travel_plans")
    return True


def init_db(db_path: Path | str | None = None) -> None:
    """Create auth tables and migrate any prior plaintext plan table atomically."""
    migrated_legacy = False
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email_lookup TEXT NOT NULL UNIQUE,
                email_ciphertext TEXT NOT NULL,
                password_hash BLOB NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'user', 'agent')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_hash TEXT PRIMARY KEY,
                csrf_hash TEXT NOT NULL,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions (user_id)"
        )
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            ("travel_plans",),
        ).fetchone()
        if table_exists is None:
            _create_plan_table(conn)
        else:
            migrated_legacy = _migrate_legacy_plans(conn)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_travel_plans_owner_created "
            "ON travel_plans (owner_user_id, created_at DESC)"
        )

    if migrated_legacy:
        with get_connection(db_path) as conn:
            conn.execute("VACUUM")


def create_user(
    email: str,
    password_hash: bytes,
    role: str = "user",
    db_path: Path | str | None = None,
) -> int:
    """Create an account using validated, parameterized values."""
    if role not in {"admin", "user", "agent"}:
        raise ValueError("Invalid role.")
    init_db(db_path)
    created_at = datetime.now(timezone.utc).isoformat()
    normalized_email = email.strip().lower()
    email_lookup = email_lookup_digest(normalized_email)
    email_ciphertext = encrypt_json({"email": normalized_email})
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (
                email_lookup, email_ciphertext, password_hash, role, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (email_lookup, email_ciphertext, password_hash, role, created_at),
        )
        return int(cursor.lastrowid)


def _decode_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    user = dict(row)
    email_payload = decrypt_json(str(user.pop("email_ciphertext")))
    email = email_payload.get("email")
    if not isinstance(email, str):
        raise DatabaseError("Encrypted account data has an invalid shape.")
    user.pop("email_lookup", None)
    user["email"] = email
    return user


def get_user_by_email(email: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Fetch an account record for authentication, including its password hash."""
    init_db(db_path)
    email_lookup = email_lookup_digest(email)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, email_lookup, email_ciphertext, password_hash, role, is_active, created_at
            FROM users WHERE email_lookup = ?
            """,
            (email_lookup,),
        ).fetchone()
    return _decode_user(row) if row else None


def get_user_by_id(user_id: int, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Fetch an account by ID for session and authorization checks."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, email_lookup, email_ciphertext, password_hash, role, is_active, created_at
            FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    return _decode_user(row) if row else None


def list_users(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return non-secret user metadata for administrator-only views."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, email_lookup, email_ciphertext, role, is_active, created_at
            FROM users ORDER BY id
            """
        ).fetchall()
    return [
        {
            key: value
            for key, value in _decode_user(row).items()
            if key != "password_hash"
        }
        for row in rows
    ]


def create_session(
    session_hash: str,
    csrf_hash: str,
    user_id: int,
    expires_at: str,
    db_path: Path | str | None = None,
) -> None:
    """Persist only hashes of opaque session and CSRF bearer tokens."""
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        conn.execute(
            """
            INSERT INTO sessions (session_hash, csrf_hash, user_id, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_hash, csrf_hash, user_id, expires_at, now),
        )


def get_session(
    session_hash: str,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Return a live server-side session by its token digest."""
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        row = conn.execute(
            """
            SELECT session_hash, csrf_hash, user_id, expires_at
            FROM sessions WHERE session_hash = ? AND expires_at > ?
            """,
            (session_hash, now),
        ).fetchone()
    return dict(row) if row else None


def rotate_session_csrf(
    session_hash: str,
    csrf_hash: str,
    db_path: Path | str | None = None,
) -> bool:
    """Replace a session's stored CSRF token digest."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "UPDATE sessions SET csrf_hash = ? WHERE session_hash = ?",
            (csrf_hash, session_hash),
        )
        return cursor.rowcount == 1


def delete_session(session_hash: str, db_path: Path | str | None = None) -> bool:
    """Revoke one server-side session."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM sessions WHERE session_hash = ?", (session_hash,))
        return cursor.rowcount == 1


def save_travel_plan(
    final_plan: dict[str, Any],
    owner_user_id: int,
    consent_version: str,
    db_path: Path | str | None = None,
) -> int:
    """Encrypt and persist a plan only for its consenting authenticated owner."""
    init_db(db_path)
    plan = dict(final_plan)
    created_at = str(plan.get("created_at") or datetime.now(timezone.utc).isoformat())
    plan["created_at"] = created_at
    encrypted_payload = encrypt_json(plan)
    consent_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO travel_plans (
                owner_user_id, created_at, encrypted_payload, consent_version, consent_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (owner_user_id, created_at, encrypted_payload, consent_version, consent_at),
        )
        return int(cursor.lastrowid)


def _decrypt_plan_row(row: sqlite3.Row) -> dict[str, Any]:
    from security.crypto import decrypt_json

    plan = decrypt_json(str(row["encrypted_payload"]))
    plan["id"] = int(row["id"])
    plan["created_at"] = str(row["created_at"])
    return plan


def list_travel_plans(
    owner_user_id: int,
    limit: int = 50,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return summaries of only the authenticated user's saved plans."""
    init_db(db_path)
    bounded_limit = max(1, min(int(limit), 100))
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, created_at, encrypted_payload FROM travel_plans
            WHERE owner_user_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (owner_user_id, bounded_limit),
        ).fetchall()

    summaries: list[dict[str, Any]] = []
    for row in rows:
        plan = _decrypt_plan_row(row)
        request = plan.get("request", {})
        destination = plan.get("destination", {})
        budget = plan.get("budget", {})
        summaries.append(
            {
                "id": plan["id"],
                "created_at": plan["created_at"],
                "starting_location": request.get("starting_location", ""),
                "destination_preference": request.get("destination_preference", ""),
                "resolved_destination": destination.get(
                    "primary_destination",
                    request.get("destination_preference", ""),
                ),
                "budget_inr": request.get("budget_inr", 0),
                "total_estimated_cost_inr": budget.get("total_estimated_cost_inr", 0),
                "duration_days": request.get("duration_days", 1),
                "travelers": request.get("travelers", 1),
                "travel_type": request.get("travel_type", "Friends"),
                "preferred_transport": request.get("preferred_transport", "Any"),
                "accommodation_preference": request.get(
                    "accommodation_preference",
                    "Standard",
                ),
                "within_budget": bool(budget.get("within_budget", True)),
            }
        )
    return summaries


def get_travel_plan_by_id(
    plan_id: int,
    owner_user_id: int,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Fetch a plan only when both its ID and owner match."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, created_at, encrypted_payload FROM travel_plans
            WHERE id = ? AND owner_user_id = ?
            """,
            (plan_id, owner_user_id),
        ).fetchone()
    return _decrypt_plan_row(row) if row else None


def update_travel_plan_map(
    plan_id: int,
    owner_user_id: int,
    map_data: dict[str, Any],
    db_path: Path | str | None = None,
) -> bool:
    """Update an owner's encrypted plan with newly resolved map data."""
    plan = get_travel_plan_by_id(plan_id, owner_user_id, db_path)
    if plan is None:
        return False
    plan["map_data"] = map_data
    encrypted_payload = encrypt_json(plan)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE travel_plans SET encrypted_payload = ?
            WHERE id = ? AND owner_user_id = ?
            """,
            (encrypted_payload, plan_id, owner_user_id),
        )
        return cursor.rowcount == 1


def delete_user_history(
    owner_user_id: int,
    db_path: Path | str | None = None,
) -> int:
    """Permanently delete all saved plans owned by one account."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM travel_plans WHERE owner_user_id = ?",
            (owner_user_id,),
        )
        return int(cursor.rowcount)


def count_unassigned_legacy_plans(db_path: Path | str | None = None) -> int:
    """Count migrated legacy plans that have no authenticated owner."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS plan_count
            FROM travel_plans
            WHERE owner_user_id IS NULL AND consent_at IS NULL
            """
        ).fetchone()
    return int(row["plan_count"])


def claim_unassigned_legacy_plans(
    owner_user_id: int,
    db_path: Path | str | None = None,
) -> int:
    """Assign legacy records only after an administrator explicitly confirms."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE travel_plans
            SET owner_user_id = ?
            WHERE owner_user_id IS NULL AND consent_at IS NULL
            """,
            (owner_user_id,),
        )
        return int(cursor.rowcount)
