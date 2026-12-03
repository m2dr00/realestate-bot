from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from ..constants import CATEGORIES, DEAL_TYPES, PUBLIC_STATUSES, STATUSES
from ..database import Database
from ..utils import (
    TEHRAN_TZ,
    clamp_page,
    iso_now,
    page_count,
)

log = logging.getLogger(__name__)

# Columns safe to expose to anonymous customers.  Note the deliberate absence of
# exact_address, owner_name, owner_phone and created_by.
PUBLIC_COLUMNS = (
    "id, code, deal_type, category, title, description, price, rent, area, land_area, "
    "rooms, floor, total_floors, year_built, has_parking, has_elevator, has_storage, "
    "has_balcony, has_furnished, city, region, neighborhood, approx_address, status, "
    "is_featured, views, created_at, updated_at"
)

SORT_SQL = {
    "new": "is_featured DESC, created_at DESC, id DESC",
    "price_asc": "CASE WHEN price IS NULL OR price = 0 THEN 1 ELSE 0 END, price ASC, id DESC",
    "price_desc": "price DESC, id DESC",
    "area_desc": "area DESC, id DESC",
    "views": "views DESC, id DESC",
}

WRITABLE_FIELDS = {
    "deal_type",
    "category",
    "title",
    "description",
    "price",
    "rent",
    "area",
    "land_area",
    "rooms",
    "floor",
    "total_floors",
    "year_built",
    "has_parking",
    "has_elevator",
    "has_storage",
    "has_balcony",
    "has_furnished",
    "city",
    "region",
    "neighborhood",
    "approx_address",
    "exact_address",
    "owner_name",
    "owner_phone",
    "status",
    "is_featured",
}


def _select_columns(staff: bool) -> str:
    return "*" if staff else PUBLIC_COLUMNS


def _build_filters(filters: dict[str, Any], staff: bool) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if staff:
        status = filters.get("status")
        if status and status in STATUSES:
            clauses.append("status = ?")
            params.append(status)
        elif status == "all":
            pass
        else:
            clauses.append("status != 'archived'")
    else:
        placeholders = ",".join("?" for _ in PUBLIC_STATUSES)
        clauses.append(f"status IN ({placeholders})")
        params.extend(PUBLIC_STATUSES)

    if filters.get("deal_type") in DEAL_TYPES:
        clauses.append("deal_type = ?")
        params.append(filters["deal_type"])

    if filters.get("category") in CATEGORIES:
        clauses.append("category = ?")
        params.append(filters["category"])

    if filters.get("city"):
        clauses.append("city = ?")
        params.append(filters["city"])

    if filters.get("region"):
        clauses.append("region LIKE ?")
        params.append(f"%{filters['region']}%")

    if filters.get("min_price"):
        clauses.append("price >= ?")
        params.append(int(filters["min_price"]))
    if filters.get("max_price"):
        clauses.append("price <= ?")
        params.append(int(filters["max_price"]))

    if filters.get("min_area"):
        clauses.append("area >= ?")
        params.append(int(filters["min_area"]))
    if filters.get("max_area"):
        clauses.append("area <= ?")
        params.append(int(filters["max_area"]))

    rooms = filters.get("rooms")
    if rooms == "4+":
        clauses.append("rooms >= 4")
    elif isinstance(rooms, int):
        clauses.append("rooms = ?")
        params.append(rooms)

    if filters.get("featured_only"):
        clauses.append("is_featured = 1")

    if filters.get("q"):
        needle = f"%{filters['q']}%"
        clauses.append(
            "(title LIKE ? OR description LIKE ? OR neighborhood LIKE ? OR region LIKE ? OR code LIKE ?)"
        )
        params.extend([needle] * 5)

    where = " AND ".join(clauses) if clauses else "1=1"
    return where, params


async def search(
    db: Database,
    filters: dict[str, Any] | None = None,
    *,
    page: int = 0,
    per_page: int = 5,
    staff: bool = False,
) -> dict:
    filters = filters or {}
    where, params = _build_filters(filters, staff)
    total = int(
        await db.fetchval(f"SELECT COUNT(*) FROM properties WHERE {where}", params, default=0)
    )
    page = clamp_page(int(page), total, per_page)
    order = SORT_SQL.get(str(filters.get("sort", "new")), SORT_SQL["new"])
    rows = await db.fetchall(
        f"SELECT {_select_columns(staff)} FROM properties WHERE {where} "
        f"ORDER BY {order} LIMIT ? OFFSET ?",
        [*params, per_page, page * per_page],
    )
    return {
        "items": rows,
        "total": total,
        "page": page,
        "pages": page_count(total, per_page),
        "per_page": per_page,
    }


async def get(db: Database, property_id: int, *, staff: bool = False) -> dict | None:
    row = await db.fetchone(
        f"SELECT {_select_columns(staff)} FROM properties WHERE id = ?", (property_id,)
    )
    if row is None:
        return None
    if not staff and row["status"] not in PUBLIC_STATUSES:
        return None
    return row


async def get_by_code(db: Database, code: str, *, staff: bool = False) -> dict | None:
    row = await db.fetchone(
        f"SELECT {_select_columns(staff)} FROM properties WHERE UPPER(code) = ?",
        (code.strip().upper(),),
    )
    if row is None:
        return None
    if not staff and row["status"] not in PUBLIC_STATUSES:
        return None
    return row


REQUIRED_FIELDS = ("deal_type", "category", "title", "city", "region")


async def create(db: Database, data: dict[str, Any], staff_id: int) -> int:
    missing = [key for key in REQUIRED_FIELDS if not data.get(key)]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")
    now = iso_now()
    temp_code = f"TMP-{uuid.uuid4().hex[:10].upper()}"
    payload: dict[str, Any] = {}
    for key in WRITABLE_FIELDS:
        value = data.get(key)
        if key.startswith("has_") and value is None:
            value = 0
        elif key == "description" and value is None:
            value = ""
        payload[key] = value
    payload["status"] = payload.get("status") or "active"
    payload["is_featured"] = int(payload.get("is_featured") or 0)

    columns = ["code", *payload.keys(), "created_by", "created_at", "updated_at"]
    values = [temp_code, *payload.values(), staff_id, now, now]
    placeholders = ",".join("?" for _ in columns)
    property_id = await db.execute(
        f"INSERT INTO properties ({','.join(columns)}) VALUES ({placeholders})", values
    )
    code = f"RE-{property_id:04d}"
    await db.execute("UPDATE properties SET code = ? WHERE id = ?", (code, property_id))
    return property_id


async def update(db: Database, property_id: int, fields: dict[str, Any]) -> None:
    updates = {key: value for key, value in fields.items() if key in WRITABLE_FIELDS}
    if not updates:
        return
    updates["updated_at"] = iso_now()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    await db.execute(
        f"UPDATE properties SET {assignments} WHERE id = ?",
        [*updates.values(), property_id],
    )


async def delete(db: Database, property_id: int) -> None:
    await db.execute("DELETE FROM properties WHERE id = ?", (property_id,))


async def set_status(db: Database, property_id: int, status: str) -> None:
    if status not in STATUSES:
        raise ValueError("invalid status")
    await db.execute(
        "UPDATE properties SET status = ?, updated_at = ? WHERE id = ?",
        (status, iso_now(), property_id),
    )


async def toggle_featured(db: Database, property_id: int) -> int:
    await db.execute(
        "UPDATE properties SET is_featured = 1 - is_featured, updated_at = ? WHERE id = ?",
        (iso_now(), property_id),
    )
    return int(await db.fetchval("SELECT is_featured FROM properties WHERE id = ?", (property_id,), default=0))


async def increment_views(db: Database, property_id: int) -> None:
    await db.execute("UPDATE properties SET views = views + 1 WHERE id = ?", (property_id,))


async def similar(db: Database, prop: dict, limit: int = 3) -> list[dict]:
    rows = await db.fetchall(
        f"""SELECT {PUBLIC_COLUMNS} FROM properties
            WHERE id != ? AND status IN ('active','reserved')
              AND deal_type = ? AND category = ?
              AND (city = ? OR region = ?)
            ORDER BY is_featured DESC, views DESC, id DESC LIMIT ?""",
        (
            prop["id"],
            prop["deal_type"],
            prop["category"],
            prop.get("city"),
            prop.get("region"),
            limit,
        ),
    )
    if not rows:
        rows = await db.fetchall(
            f"""SELECT {PUBLIC_COLUMNS} FROM properties
                WHERE id != ? AND status IN ('active','reserved') AND deal_type = ?
                ORDER BY is_featured DESC, views DESC, id DESC LIMIT ?""",
            (prop["id"], prop["deal_type"], limit),
        )
    return rows


# --------------------------------------------------------------------------- #
# Favorites
# --------------------------------------------------------------------------- #
async def add_favorite(db: Database, user_id: int, property_id: int) -> None:
    await db.execute(
        "INSERT OR IGNORE INTO favorites (user_id, property_id, created_at) VALUES (?, ?, ?)",
        (user_id, property_id, iso_now()),
    )


async def remove_favorite(db: Database, user_id: int, property_id: int) -> None:
    await db.execute(
        "DELETE FROM favorites WHERE user_id = ? AND property_id = ?", (user_id, property_id)
    )


async def is_favorite(db: Database, user_id: int, property_id: int) -> bool:
    value = await db.fetchval(
        "SELECT 1 FROM favorites WHERE user_id = ? AND property_id = ?",
        (user_id, property_id),
        default=0,
    )
    return bool(value)


async def list_favorites(db: Database, user_id: int, *, page: int = 0, per_page: int = 5) -> dict:
    # Only count favourites the customer is still allowed to see, so the page
    # counter matches the rows actually rendered.
    total = int(
        await db.fetchval(
            """SELECT COUNT(*) FROM favorites f
               JOIN properties p ON p.id = f.property_id
               WHERE f.user_id = ? AND p.status IN ('active','reserved')""",
            (user_id,),
            default=0,
        )
    )
    page = clamp_page(page, total, per_page)
    prefixed = ", ".join(f"p.{column.strip()}" for column in PUBLIC_COLUMNS.split(","))
    rows = await db.fetchall(
        f"""SELECT {prefixed} FROM favorites f
            JOIN properties p ON p.id = f.property_id
            WHERE f.user_id = ? AND p.status IN ('active','reserved')
            ORDER BY f.created_at DESC LIMIT ? OFFSET ?""",
        (user_id, per_page, page * per_page),
    )
    return {"items": rows, "total": total, "page": page, "pages": page_count(total, per_page)}


# --------------------------------------------------------------------------- #
# Stats & export
# --------------------------------------------------------------------------- #
async def status_counts(db: Database) -> dict[str, int]:
    rows = await db.fetchall("SELECT status, COUNT(*) AS c FROM properties GROUP BY status")
    return {row["status"]: int(row["c"]) for row in rows}


async def deal_counts(db: Database) -> dict[str, int]:
    rows = await db.fetchall(
        "SELECT deal_type, COUNT(*) AS c FROM properties WHERE status != 'archived' GROUP BY deal_type"
    )
    return {row["deal_type"]: int(row["c"]) for row in rows}


async def category_counts(db: Database) -> dict[str, int]:
    rows = await db.fetchall(
        "SELECT category, COUNT(*) AS c FROM properties WHERE status != 'archived' GROUP BY category"
    )
    return {row["category"]: int(row["c"]) for row in rows}


async def total_views(db: Database) -> int:
    return int(await db.fetchval("SELECT COALESCE(SUM(views), 0) FROM properties", default=0))


async def top_viewed(db: Database, limit: int = 5) -> list[dict]:
    return await db.fetchall(
        "SELECT id, code, title, views FROM properties ORDER BY views DESC LIMIT ?", (limit,)
    )


async def new_since(db: Database, days: int = 7) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return int(
        await db.fetchval(
            "SELECT COUNT(*) FROM properties WHERE created_at >= ?",
            (cutoff.replace(microsecond=0).isoformat(),),
            default=0,
        )
    )


async def export_rows(db: Database) -> list[dict]:
    return await db.fetchall("SELECT * FROM properties ORDER BY id")


async def count_all(db: Database) -> int:
    return int(await db.fetchval("SELECT COUNT(*) FROM properties", default=0))
