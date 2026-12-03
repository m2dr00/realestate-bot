"""Runtime-editable settings (agency name, support handle, ...).

Values live in the ``settings`` table so the owner can change them from Telegram
without a redeploy.  A tiny in-process cache avoids a query per render.
"""

from __future__ import annotations

from typing import Any

from ..config import settings
from ..database import Database

DEFAULTS: dict[str, str] = {
    "agency_name": settings.agency_name,
    "bot_name": settings.bot_name,
    "support_username": settings.support_username,
    "default_city": settings.default_city,
    "deposit_to_rent_rate": str(settings.deposit_to_rent_rate),
    "welcome_note": "",
    "maintenance": "0",
}

_cache: dict[str, str] = {}


async def load_all(db: Database) -> dict[str, str]:
    _cache.clear()
    rows = await db.fetchall("SELECT key, value FROM settings")
    for row in rows:
        _cache[row["key"]] = row["value"]
    return dict(_cache)


async def get(db: Database, key: str, default: Any = None) -> str:
    if key in _cache:
        return _cache[key]
    row = await db.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
    if row is None:
        value = str(DEFAULTS.get(key, default if default is not None else ""))
        _cache[key] = value
        return value
    _cache[key] = row["value"]
    return row["value"]


async def get_float(db: Database, key: str, default: float) -> float:
    try:
        return float(await get(db, key, default))
    except (TypeError, ValueError):
        return default


async def set(db: Database, key: str, value: Any) -> None:
    await db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    _cache[key] = str(value)


async def all_values(db: Database) -> dict[str, str]:
    """Return every known key, falling back to the environment defaults."""
    await load_all(db)
    return {**DEFAULTS, **_cache}
