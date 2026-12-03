"""Seed the database with a handful of demo properties.

Usage:
    python scripts/seed_demo.py
    python scripts/seed_demo.py --force   # insert even if listings exist

The script is safe to run on a live database: without ``--force`` it does
nothing when at least one property already exists.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.database import Database  # noqa: E402
from app.seed import SAMPLES  # noqa: E402
from app.services import properties  # noqa: E402


async def main(force: bool) -> int:
    db = Database(settings.db_path)
    await db.connect()
    try:
        existing = await properties.count_all(db)
        if existing and not force:
            print(f"Database already has {existing} propertie(s); nothing to do.")
            print("Use --force to add the demo listings anyway.")
            return 0
        for sample in SAMPLES:
            property_id = await properties.create(db, sample, staff_id=0)
            print(f"  + {property_id:>3}  {sample['title']}")
        print(f"\nInserted {len(SAMPLES)} demo properties into {settings.db_path}")
        return 0
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="insert even if listings exist")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.force)))
