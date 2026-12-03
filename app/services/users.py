from __future__ import annotations

from typing import Any

from ..database import Database
from ..utils import iso_now


async def touch_user(
    db: Database,
    user_id: int,
    *,
    username: str | None = None,
    first_name: str | None = None,
    last_name: str | None = None,
    is_owner: bool = False,
) -> dict:
    """Create the user row on first contact and refresh profile fields."""
    now = iso_now()
    existing = await db.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if existing is None:
        role = "owner" if is_owner else "customer"
        await db.execute(
            """INSERT INTO users (user_id, username, first_name, last_name, role, created_at, last_seen)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, username, first_name, last_name, role, now, now),
        )
    else:
        await db.execute(
            """UPDATE users SET username = COALESCE(?, username),
                                first_name = COALESCE(?, first_name),
                                last_name = COALESCE(?, last_name),
                                last_seen = ?
               WHERE user_id = ?""",
            (username, first_name, last_name, now, user_id),
        )
        if is_owner and existing["role"] != "owner":
            await db.execute("UPDATE users SET role = 'owner' WHERE user_id = ?", (user_id,))
    return await get_user(db, user_id) or {}


async def get_user(db: Database, user_id: int) -> dict | None:
    return await db.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))


async def ensure_owner(db: Database, user_id: int) -> None:
    now = iso_now()
    await db.execute(
        """INSERT INTO users (user_id, role, created_at, last_seen) VALUES (?, 'owner', ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET role = 'owner'""",
        (user_id, now, now),
    )


async def set_role(db: Database, user_id: int, role: str) -> None:
    await db.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, user_id))


async def set_phone(db: Database, user_id: int, phone: str) -> None:
    await db.execute("UPDATE users SET phone = ? WHERE user_id = ?", (phone, user_id))


async def set_blocked(db: Database, user_id: int, blocked: bool) -> None:
    await db.execute("UPDATE users SET is_blocked = ? WHERE user_id = ?", (1 if blocked else 0, user_id))


async def is_blocked(db: Database, user_id: int) -> bool:
    value = await db.fetchval("SELECT is_blocked FROM users WHERE user_id = ?", (user_id,), default=0)
    return bool(value)


async def is_staff(db: Database, user_id: int) -> bool:
    row = await db.fetchone(
        "SELECT role, is_blocked FROM users WHERE user_id = ?", (user_id,)
    )
    if not row:
        return False
    return row["role"] in ("owner", "admin") and not row["is_blocked"]


async def is_owner(db: Database, user_id: int) -> bool:
    row = await db.fetchone("SELECT role, is_blocked FROM users WHERE user_id = ?", (user_id,))
    if not row:
        return False
    return row["role"] == "owner" and not row["is_blocked"]


async def staff_ids(db: Database) -> list[int]:
    rows = await db.fetchall(
        "SELECT user_id FROM users WHERE role IN ('owner','admin') AND is_blocked = 0"
    )
    return [int(row["user_id"]) for row in rows]


async def admin_ids(db: Database) -> list[int]:
    rows = await db.fetchall(
        "SELECT user_id FROM users WHERE role = 'admin' AND is_blocked = 0 ORDER BY created_at"
    )
    return [int(row["user_id"]) for row in rows]


async def list_users(
    db: Database, *, search: str | None = None, limit: int = 10, offset: int = 0
) -> tuple[list[dict], int]:
    where = "1=1"
    params: list[Any] = []
    if search:
        where = "(CAST(user_id AS TEXT) LIKE ? OR username LIKE ? OR first_name LIKE ? OR phone LIKE ?)"
        needle = f"%{search}%"
        params = [needle, needle, needle, needle]
    total = int(await db.fetchval(f"SELECT COUNT(*) FROM users WHERE {where}", params, default=0))
    rows = await db.fetchall(
        f"SELECT * FROM users WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    )
    return rows, total


async def count_users(db: Database) -> int:
    return int(await db.fetchval("SELECT COUNT(*) FROM users", default=0))


async def broadcast_targets(db: Database) -> list[int]:
    rows = await db.fetchall("SELECT user_id FROM users WHERE is_blocked = 0")
    return [int(row["user_id"]) for row in rows]
