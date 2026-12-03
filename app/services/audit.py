from __future__ import annotations

import logging

from ..database import Database
from ..utils import iso_now

log = logging.getLogger(__name__)


async def record(
    db: Database,
    actor_id: int | None,
    action: str,
    *,
    target: str | None = None,
    details: str | None = None,
) -> None:
    try:
        await db.execute(
            "INSERT INTO audit_log (actor_id, action, target, details, created_at) VALUES (?, ?, ?, ?, ?)",
            (actor_id, action, target, details, iso_now()),
        )
    except Exception:  # auditing must never break the user flow
        log.exception("Failed to write audit entry %s", action)


async def recent(db: Database, limit: int = 20) -> list[dict]:
    return await db.fetchall(
        "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
    )
