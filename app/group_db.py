"""SQLite-backed storage for groups and group membership. Uses same DB file as auth (auth_db_path)."""
import random
import sqlite3
from pathlib import Path
from typing import Optional


def init_db(db_path: str) -> None:
    """Create group tables if they do not exist."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS groups (
                invite_code TEXT PRIMARY KEY,
                scenario TEXT NOT NULL,
                member_count INTEGER NOT NULL,
                leader_name TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS group_members (
                invite_code TEXT NOT NULL,
                username TEXT NOT NULL,
                role TEXT NOT NULL,
                PRIMARY KEY (invite_code, username),
                FOREIGN KEY (invite_code) REFERENCES groups(invite_code) ON DELETE CASCADE
            )
        """)
        conn.commit()


def _invite_code_exists(db_path: str, code: str) -> bool:
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM groups WHERE invite_code = ?",
            (code,),
        ).fetchone()
    return row is not None


def generate_invite_code(db_path: str) -> str:
    """Return a 6-digit code that does not yet exist in the database."""
    for _ in range(1000):
        code = str(random.randint(100000, 999999))
        if not _invite_code_exists(db_path, code):
            return code
    raise RuntimeError("Could not generate unique invite code")


def create_group(
    db_path: str,
    invite_code: str,
    scenario: str,
    member_count: int,
    leader_name: str,
) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO groups (invite_code, scenario, member_count, leader_name)
            VALUES (?, ?, ?, ?)
            """,
            (invite_code, scenario, member_count, leader_name),
        )
        conn.execute(
            "INSERT INTO group_members (invite_code, username, role) VALUES (?, ?, ?)",
            (invite_code, leader_name, "leader"),
        )
        conn.commit()


def get_group(db_path: str, invite_code: str) -> Optional[dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT invite_code, scenario, member_count, leader_name FROM groups WHERE invite_code = ?",
            (invite_code,),
        ).fetchone()
    if row is None:
        return None

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT username, role FROM group_members WHERE invite_code = ? ORDER BY role DESC, username",
            (invite_code,),
        ).fetchall()

    members = [{"name": r["username"], "role": r["role"]} for r in rows]
    return {
        "invite_code": row["invite_code"],
        "scenario": row["scenario"],
        "member_count": row["member_count"],
        "leader_name": row["leader_name"],
        "members": members,
    }


def add_member(db_path: str, invite_code: str, username: str, role: str = "member") -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO group_members (invite_code, username, role) VALUES (?, ?, ?)",
            (invite_code, username, role),
        )
        conn.commit()


def remove_member(db_path: str, invite_code: str, username: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "DELETE FROM group_members WHERE invite_code = ? AND username = ?",
            (invite_code, username),
        )
        conn.commit()


def update_leader(db_path: str, invite_code: str, new_leader_name: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE group_members SET role = 'member' WHERE invite_code = ?",
            (invite_code,),
        )
        conn.execute(
            "UPDATE group_members SET role = 'leader' WHERE invite_code = ? AND username = ?",
            (invite_code, new_leader_name),
        )
        conn.execute(
            "UPDATE groups SET leader_name = ? WHERE invite_code = ?",
            (new_leader_name, invite_code),
        )
        conn.commit()


def delete_group(db_path: str, invite_code: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM group_members WHERE invite_code = ?", (invite_code,))
        conn.execute("DELETE FROM groups WHERE invite_code = ?", (invite_code,))
        conn.commit()


def get_member_names(db_path: str, invite_code: str) -> list[str]:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT username FROM group_members WHERE invite_code = ? ORDER BY role DESC, username",
            (invite_code,),
        ).fetchall()
    return [r[0] for r in rows]


def list_invite_codes(db_path: str) -> list[str]:
    """Return all invite codes (for startup restore of runtime)."""
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT invite_code FROM groups").fetchall()
    return [r[0] for r in rows]
