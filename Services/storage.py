"""SQLite persistence for active sessions and completed consultations."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from typing import Any

from config import DATABASE_FILE


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    DATABASE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE_FILE, timeout=30)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        with connection:
            yield connection


def init_db() -> None:
    """Create the database tables if they do not already exist."""
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                state_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS consultations (
                session_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                category TEXT,
                initial_query TEXT,
                record_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_consultations_user_id ON consultations(user_id)"
        )


def save_session(state: dict[str, Any], status: str = "active") -> None:
    """Insert or update the complete state after each API turn."""
    session_id = state["session_id"]
    user_id = state["user_id"]
    state_json = json.dumps(state, ensure_ascii=False, default=str)

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                session_id, user_id, status, state_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(session_id) DO UPDATE SET
                user_id = excluded.user_id,
                status = excluded.status,
                state_json = excluded.state_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                session_id,
                user_id,
                status,
                state_json,
                state.get("created_at", ""),
            ),
        )
        if status == "closed":
            record = {
                **state,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "category": state.get("identified_category"),
            }
            _save_consultation(connection, record)


def load_session(session_id: str) -> tuple[dict[str, Any] | None, str | None]:
    """Load a session state and its persisted lifecycle status."""
    with _connect() as connection:
        row = connection.execute(
            "SELECT state_json, status FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

    if row is None:
        return None, None

    return json.loads(row["state_json"]), row["status"]


def _save_consultation(connection: sqlite3.Connection, record: dict[str, Any]) -> None:
    """Write the final consultation in the same transaction as session closure."""
    connection.execute(
        """
        INSERT INTO consultations (
            session_id, user_id, created_at, completed_at,
            category, initial_query, record_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            user_id = excluded.user_id,
            completed_at = excluded.completed_at,
            category = excluded.category,
            initial_query = excluded.initial_query,
            record_json = excluded.record_json
        """,
        (
            record["session_id"],
            record["user_id"],
            record.get("created_at", ""),
            record.get("completed_at", ""),
            record.get("category"),
            record.get("initial_query"),
            json.dumps(record, ensure_ascii=False, default=str),
        ),
    )


def get_consultation(session_id: str, user_id: str) -> dict[str, Any] | None:
    """Optional helper for retrieving one completed consultation safely."""
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT record_json FROM consultations
            WHERE session_id = ? AND user_id = ?
            """,
            (session_id, user_id),
        ).fetchone()

    return json.loads(row["record_json"]) if row else None
