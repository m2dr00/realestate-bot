from __future__ import annotations

import pytest

from app.database import Database
from app.security import RateLimiter
from app.services import config_store


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "settings.db")
    await database.connect()
    yield database
    await database.close()


async def test_settings_defaults_are_merged(db):
    values = await config_store.all_values(db)
    assert values["agency_name"]
    assert values["maintenance"] == "0"


async def test_settings_round_trip_and_cache(db):
    await config_store.set(db, "agency_name", "املاک نمونه")
    assert await config_store.get(db, "agency_name") == "املاک نمونه"
    assert (await config_store.all_values(db))["agency_name"] == "املاک نمونه"

    await config_store.set(db, "deposit_to_rent_rate", 0.025)
    assert await config_store.get_float(db, "deposit_to_rent_rate", 0.03) == 0.025


async def test_rate_limiter_burst_then_deny():
    limiter = RateLimiter(window_seconds=60, burst=3)
    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is False
    # A different user has an independent bucket.
    assert await limiter.allow(2) is True
