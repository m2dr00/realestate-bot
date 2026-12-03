from __future__ import annotations

import logging
import uuid
from pathlib import Path

from telegram import Bot
from telegram.error import TelegramError

from ..config import BASE_DIR, settings
from ..database import Database
from ..utils import iso_now

log = logging.getLogger(__name__)


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(BASE_DIR))
    except ValueError:
        return str(path)


def absolute(local_path: str | None) -> Path | None:
    if not local_path:
        return None
    path = Path(local_path)
    if not path.is_absolute():
        path = BASE_DIR / path
    return path if path.exists() else None


async def add_photos(bot: Bot, db: Database, property_id: int, file_ids: list[str]) -> int:
    """Persist file_ids immediately and best-effort mirror them to disk."""
    if not file_ids:
        return 0
    existing = int(
        await db.fetchval(
            "SELECT COALESCE(MAX(sort_order), 0) FROM property_images WHERE property_id = ?",
            (property_id,),
            default=0,
        )
    )
    seen = {
        row["file_id"]
        for row in await db.fetchall(
            "SELECT file_id FROM property_images WHERE property_id = ?", (property_id,)
        )
    }
    added = 0
    for offset, file_id in enumerate(file_ids, start=1):
        if file_id in seen:
            continue
        seen.add(file_id)
        local_path: str | None = None
        if settings.download_media:
            try:
                tg_file = await bot.get_file(file_id)
                folder = settings.media_dir / str(property_id)
                folder.mkdir(parents=True, exist_ok=True)
                destination = folder / f"{existing + offset:02d}-{uuid.uuid4().hex[:6]}.jpg"
                await tg_file.download_to_drive(destination)
                local_path = _relative(destination)
            except TelegramError:
                log.warning("Could not download photo %s for property %s", file_id, property_id)
            except OSError:
                log.warning("Disk error while saving photo for property %s", property_id)
        await db.execute(
            """INSERT INTO property_images (property_id, file_id, local_path, sort_order, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (property_id, file_id, local_path, existing + offset, iso_now()),
        )
        added += 1
    return added


async def get_images(db: Database, property_id: int) -> list[dict]:
    return await db.fetchall(
        "SELECT * FROM property_images WHERE property_id = ? ORDER BY sort_order, id",
        (property_id,),
    )


async def count_images(db: Database, property_id: int) -> int:
    return int(
        await db.fetchval(
            "SELECT COUNT(*) FROM property_images WHERE property_id = ?", (property_id,), default=0
        )
    )


async def delete_image(db: Database, image_id: int) -> None:
    row = await db.fetchone("SELECT * FROM property_images WHERE id = ?", (image_id,))
    if row is None:
        return
    await db.execute("DELETE FROM property_images WHERE id = ?", (image_id,))
    path = absolute(row.get("local_path"))
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning("Could not delete local image %s", path)


async def delete_all_for_property(db: Database, property_id: int) -> None:
    rows = await db.fetchall(
        "SELECT local_path FROM property_images WHERE property_id = ?", (property_id,)
    )
    for row in rows:
        path = absolute(row.get("local_path"))
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
    await db.execute("DELETE FROM property_images WHERE property_id = ?", (property_id,))
