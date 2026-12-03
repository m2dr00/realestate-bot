from __future__ import annotations

from ..database import Database
from . import leads, properties, users


async def overview(db: Database) -> dict:
    statuses = await properties.status_counts(db)
    lead_counts = await leads.counts(db)
    return {
        "properties_total": sum(statuses.values()),
        "active": statuses.get("active", 0),
        "reserved": statuses.get("reserved", 0),
        "sold": statuses.get("sold", 0),
        "rented": statuses.get("rented", 0),
        "archived": statuses.get("archived", 0),
        "views": await properties.total_views(db),
        "leads_total": lead_counts.get("total", 0),
        "leads_new": lead_counts.get("new", 0),
        "users_total": await users.count_users(db),
        "deals": await properties.deal_counts(db),
        "categories": await properties.category_counts(db),
        "new_week": await properties.new_since(db, 7),
        "top_viewed": await properties.top_viewed(db, 5),
    }
