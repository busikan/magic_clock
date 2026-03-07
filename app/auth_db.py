"""SQLite-backed storage for users and sessions."""
import sqlite3
from pathlib import Path
from typing import Optional


def init_db(db_path: str) -> None:
    """Create database file and tables if they do not exist."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()


def create_user(
    username: str,
    display_name: str,
    salt: str,
    password_hash: str,
    created_at: str,
    db_path: str,
) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users (username, display_name, salt, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, display_name, salt, password_hash, created_at),
        )
        conn.commit()


def get_user_by_username(username: str, db_path: str) -> Optional[dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT username, display_name, salt, password_hash, created_at FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    if row is None:
        return None
    return {
        "username": row["username"],
        "display_name": row["display_name"],
        "salt": row["salt"],
        "password_hash": row["password_hash"],
        "created_at": row["created_at"],
    }


def create_session(token: str, username: str, created_at: str, db_path: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO sessions (token, username, created_at) VALUES (?, ?, ?)",
            (token, username, created_at),
        )
        conn.commit()


def get_session(token: str, db_path: str) -> Optional[str]:
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT username FROM sessions WHERE token = ?",
            (token,),
        ).fetchone()
    return row[0] if row else None


def delete_session(token: str, db_path: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
