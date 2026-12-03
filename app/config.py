"""Environment-driven configuration.

Every secret lives in ``.env``; nothing sensitive is hard-coded.  The module is
import-safe (it does not raise when the token is missing) so that unit tests and
the seed script can import the rest of the package freely.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _str(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return default if value is None else value.strip()


def _int(name: str, default: int) -> int:
    raw = _str(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    raw = _str(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = _str(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _id_list(*names: str) -> tuple[int, ...]:
    """Read one or more comma/space separated Telegram user-id variables."""
    found: list[int] = []
    for name in names:
        raw = _str(name)
        for chunk in raw.replace(";", ",").replace(" ", ",").split(","):
            chunk = chunk.strip()
            if chunk.lstrip("-").isdigit():
                value = int(chunk)
                if value and value not in found:
                    found.append(value)
    return tuple(found)


def _path(name: str, default: str) -> Path:
    raw = _str(name)
    path = Path(raw).expanduser() if raw else BASE_DIR / default
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


@dataclass(frozen=True)
class Settings:
    token: str
    owner_ids: tuple[int, ...]

    db_path: Path
    media_dir: Path
    download_media: bool
    max_photos: int

    agency_name: str
    bot_name: str
    support_username: str
    default_city: str
    currency: str

    page_size: int
    max_lead_note: int
    deposit_to_rent_rate: float

    rate_limit_seconds: float
    rate_limit_burst: int

    log_level: str
    log_file: Path | None
    notify_owner_on_error: bool

    webhook_url: str
    webhook_path: str
    webhook_port: int
    webhook_secret: str
    drop_pending_updates: bool

    seed_demo: bool = False

    @property
    def is_webhook(self) -> bool:
        return bool(self.webhook_url)

    @property
    def primary_owner(self) -> int | None:
        return self.owner_ids[0] if self.owner_ids else None

    @classmethod
    def load(cls) -> "Settings":
        return cls(
            token=_str("BOT_TOKEN"),
            owner_ids=_id_list("OWNER_IDS", "OWNER_ID"),
            db_path=_path("DB_PATH", "data/amlak.db"),
            media_dir=_path("MEDIA_DIR", "media"),
            download_media=_bool("DOWNLOAD_MEDIA", True),
            max_photos=max(1, _int("MAX_PHOTOS", 12)),
            agency_name=_str("AGENCY_NAME", "املاک"),
            bot_name=_str("BOT_NAME", "مشاور املاک"),
            support_username=_str("SUPPORT_USERNAME").lstrip("@"),
            default_city=_str("DEFAULT_CITY", "تهران"),
            currency=_str("CURRENCY", "تومان"),
            page_size=max(3, min(10, _int("PAGE_SIZE", 5))),
            max_lead_note=max(50, _int("MAX_LEAD_NOTE", 500)),
            deposit_to_rent_rate=max(0.0, _float("DEPOSIT_TO_RENT_RATE", 0.03)),
            rate_limit_seconds=max(0.0, _float("RATE_LIMIT_SECONDS", 1.2)),
            rate_limit_burst=max(1, _int("RATE_LIMIT_BURST", 6)),
            log_level=_str("LOG_LEVEL", "INFO").upper(),
            log_file=_path("LOG_FILE", "data/bot.log") if _str("LOG_FILE", "data/bot.log") else None,
            notify_owner_on_error=_bool("NOTIFY_OWNER_ON_ERROR", True),
            webhook_url=_str("WEBHOOK_URL"),
            webhook_path=_str("WEBHOOK_PATH", "telegram"),
            webhook_port=_int("WEBHOOK_PORT", 8080),
            webhook_secret=_str("WEBHOOK_SECRET"),
            drop_pending_updates=_bool("DROP_PENDING_UPDATES", False),
            seed_demo=_bool("SEED_DEMO", False),
        )

    def require_token(self) -> str:
        if not self.token or ":" not in self.token:
            raise SystemExit(
                "BOT_TOKEN is missing or malformed.\n"
                "Copy .env.example to .env and paste the token from @BotFather."
            )
        return self.token


settings = Settings.load()
