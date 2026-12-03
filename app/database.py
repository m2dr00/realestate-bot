"""Async SQLite access layer.

A single connection is shared by the process and guarded by a lock for writes.
That is more than enough for a single-bot workload and keeps transactions
predictable.  WAL mode lets reads proceed while a write is in flight.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Iterable, Sequence

import aiosqlite

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id      INTEGER PRIMARY KEY,
    username     TEXT,
    first_name   TEXT,
    last_name    TEXT,
    role         TEXT NOT NULL DEFAULT 'customer',
    phone        TEXT,
    is_blocked   INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    last_seen    TEXT
);

CREATE TABLE IF NOT EXISTS properties (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT NOT NULL UNIQUE,
    deal_type       TEXT NOT NULL,
    category        TEXT NOT NULL,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    price           INTEGER,
    rent            INTEGER,
    area            INTEGER,
    land_area       INTEGER,
    rooms           INTEGER,
    floor           INTEGER,
    total_floors    INTEGER,
    year_built      INTEGER,
    has_parking     INTEGER NOT NULL DEFAULT 0,
    has_elevator    INTEGER NOT NULL DEFAULT 0,
    has_storage     INTEGER NOT NULL DEFAULT 0,
    has_balcony     INTEGER NOT NULL DEFAULT 0,
    has_furnished   INTEGER NOT NULL DEFAULT 0,
    city            TEXT NOT NULL,
    region          TEXT NOT NULL,
    neighborhood    TEXT,
    approx_address  TEXT,
    exact_address   TEXT,
    owner_name      TEXT,
    owner_phone     TEXT,
    status          TEXT NOT NULL DEFAULT 'active',
    is_featured     INTEGER NOT NULL DEFAULT 0,
    views           INTEGER NOT NULL DEFAULT 0,
    created_by      INTEGER,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_props_status      ON properties(status);
CREATE INDEX IF NOT EXISTS idx_props_deal        ON properties(deal_type, status);
CREATE INDEX IF NOT EXISTS idx_props_city        ON properties(city, region);
CREATE INDEX IF NOT EXISTS idx_props_price       ON properties(price);
CREATE INDEX IF NOT EXISTS idx_props_created     ON properties(created_at DESC);

CREATE TABLE IF NOT EXISTS property_images (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id  INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    file_id      TEXT NOT NULL,
    local_path   TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_images_prop ON property_images(property_id, sort_order);

CREATE TABLE IF NOT EXISTS leads (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id      INTEGER REFERENCES properties(id) ON DELETE SET NULL,
    customer_user_id INTEGER,
    name             TEXT,
    phone            TEXT,
    message          TEXT,
    lead_type        TEXT NOT NULL DEFAULT 'inquiry',
    status           TEXT NOT NULL DEFAULT 'new',
    note             TEXT,
    created_at       TEXT NOT NULL,
    handled_by       INTEGER,
    handled_at       TEXT
);

CREATE INDEX IF NOT EXISTS idx_leads_status  ON leads(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_leads_prop    ON leads(property_id);

CREATE TABLE IF NOT EXISTS favorites (
    user_id     INTEGER NOT NULL,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, property_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id   INTEGER,
    action     TEXT NOT NULL,
    target     TEXT,
    details    TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at DESC);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    # -- lifecycle -------------------------------------------------------- #
    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA foreign_keys=ON")
        await self._conn.execute("PRAGMA synchronous=NORMAL")
        await self._conn.execute("PRAGMA busy_timeout=5000")
        await self._conn.commit()
        await self._create_schema()
        log.info("Database ready at %s", self.path)

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected. Call connect() first.")
        return self._conn

    async def _create_schema(self) -> None:
        await self.conn.executescript(SCHEMA_SQL)
        await self.conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        await self.conn.commit()

    # -- queries ---------------------------------------------------------- #
    async def fetchone(self, sql: str, params: Sequence[Any] = ()) -> dict | None:
        async with self.conn.execute(sql, params) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def fetchall(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        async with self.conn.execute(sql, params) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def fetchval(self, sql: str, params: Sequence[Any] = (), default: Any = None) -> Any:
        row = await self.fetchone(sql, params)
        if not row:
            return default
        return next(iter(row.values()), default)

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a write statement and return lastrowid."""
        async with self._lock:
            cursor = await self.conn.execute(sql, params)
            await self.conn.commit()
            last_id = cursor.lastrowid or 0
            await cursor.close()
            return last_id

    async def executemany(self, sql: str, params: Iterable[Sequence[Any]]) -> None:
        async with self._lock:
            await self.conn.executemany(sql, params)
            await self.conn.commit()

    async def execute_script(self, sql: str) -> None:
        async with self._lock:
            await self.conn.executescript(sql)
            await self.conn.commit()

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Exclusive write transaction.  Use ``conn`` directly inside the block."""
        async with self._lock:
            try:
                yield self.conn
                await self.conn.commit()
            except Exception:
                await self.conn.rollback()
                raise

    # -- maintenance ------------------------------------------------------ #
    async def backup_to(self, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        target = await aiosqlite.connect(str(destination))
        try:
            await self.conn.backup(target)
            await target.commit()
        finally:
            await target.close()

    async def table_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for table in ("users", "properties", "leads", "favorites", "property_images"):
            counts[table] = int(await self.fetchval(f"SELECT COUNT(*) FROM {table}", default=0))
        return counts
