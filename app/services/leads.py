from __future__ import annotations

from typing import Any

from ..constants import LEAD_STATUSES, LEAD_TYPES
from ..database import Database
from ..utils import clamp_page, iso_now, page_count


async def create(
    db: Database,
    *,
    property_id: int | None,
    customer_user_id: int | None,
    name: str | None,
    phone: str | None,
    message: str | None,
    lead_type: str = "inquiry",
) -> int:
    if lead_type not in LEAD_TYPES:
        lead_type = "inquiry"
    return await db.execute(
        """INSERT INTO leads (property_id, customer_user_id, name, phone, message, lead_type, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, 'new', ?)""",
        (property_id, customer_user_id, name, phone, message, lead_type, iso_now()),
    )


async def get(db: Database, lead_id: int) -> dict | None:
    return await db.fetchone(
        """SELECT l.*, p.code AS property_code, p.title AS property_title
           FROM leads l LEFT JOIN properties p ON p.id = l.property_id
           WHERE l.id = ?""",
        (lead_id,),
    )


async def list_leads(
    db: Database,
    *,
    status: str | None = None,
    page: int = 0,
    per_page: int = 6,
) -> dict:
    where = "1=1"
    params: list[Any] = []
    if status and status in LEAD_STATUSES:
        where = "l.status = ?"
        params.append(status)
    total = int(
        await db.fetchval(f"SELECT COUNT(*) FROM leads l WHERE {where}", params, default=0)
    )
    page = clamp_page(page, total, per_page)
    rows = await db.fetchall(
        f"""SELECT l.*, p.code AS property_code, p.title AS property_title
            FROM leads l LEFT JOIN properties p ON p.id = l.property_id
            WHERE {where}
            ORDER BY CASE l.status WHEN 'new' THEN 0 ELSE 1 END, l.created_at DESC
            LIMIT ? OFFSET ?""",
        [*params, per_page, page * per_page],
    )
    return {"items": rows, "total": total, "page": page, "pages": page_count(total, per_page)}


async def set_status(db: Database, lead_id: int, status: str, staff_id: int) -> None:
    if status not in LEAD_STATUSES:
        raise ValueError("invalid lead status")
    await db.execute(
        "UPDATE leads SET status = ?, handled_by = ?, handled_at = ? WHERE id = ?",
        (status, staff_id, iso_now(), lead_id),
    )


async def set_note(db: Database, lead_id: int, note: str) -> None:
    await db.execute("UPDATE leads SET note = ? WHERE id = ?", (note, lead_id))


async def counts(db: Database) -> dict[str, int]:
    rows = await db.fetchall("SELECT status, COUNT(*) AS c FROM leads GROUP BY status")
    result = {status: 0 for status in LEAD_STATUSES}
    for row in rows:
        result[row["status"]] = int(row["c"])
    result["total"] = sum(result[status] for status in LEAD_STATUSES)
    return result


async def user_leads(db: Database, user_id: int, limit: int = 10) -> list[dict]:
    return await db.fetchall(
        """SELECT l.*, p.code AS property_code, p.title AS property_title
           FROM leads l LEFT JOIN properties p ON p.id = l.property_id
           WHERE l.customer_user_id = ?
           ORDER BY l.created_at DESC LIMIT ?""",
        (user_id, limit),
    )


async def recent(db: Database, limit: int = 5) -> list[dict]:
    return await db.fetchall(
        """SELECT l.*, p.code AS property_code
           FROM leads l LEFT JOIN properties p ON p.id = l.property_id
           ORDER BY l.created_at DESC LIMIT ?""",
        (limit,),
    )
