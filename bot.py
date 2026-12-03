"""Entry point: ``python bot.py``.

Polling is the default; set ``WEBHOOK_URL`` in .env to switch to webhooks.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from telegram import BotCommand, BotCommandScopeChat, BotCommandScopeDefault, Update
from telegram.error import TelegramError
from telegram.ext import Application, ApplicationBuilder

from app import handlers
from app.config import settings
from app.database import Database
from app.errors import error_handler
from app.security import build_limiter
from app.seed import seed_demo
from app.services import config_store, users

log = logging.getLogger("amlakbot")


def setup_logging() -> None:
    level = getattr(logging, settings.log_level, logging.INFO)
    formatter = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(console)

    if settings.log_file is not None:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            settings.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram.ext").setLevel(logging.INFO)


async def _set_commands(app: Application, db: Database) -> None:
    customer = [
        BotCommand("start", "شروع و منوی اصلی"),
        BotCommand("search", "جستجوی پیشرفته"),
        BotCommand("favorites", "علاقه‌مندی‌ها"),
        BotCommand("contact", "درخواست مشاوره"),
        BotCommand("help", "راهنما"),
    ]
    staff = customer + [
        BotCommand("admin", "پنل مدیریت"),
        BotCommand("add", "ثبت ملک جدید"),
        BotCommand("leads", "درخواست‌های مشتریان"),
        BotCommand("stats", "آمار"),
    ]
    try:
        await app.bot.set_my_commands(customer, scope=BotCommandScopeDefault())
    except TelegramError:
        log.warning("Could not set default bot commands")

    for staff_id in await users.staff_ids(db):
        try:
            await app.bot.set_my_commands(staff, scope=BotCommandScopeChat(chat_id=staff_id))
        except TelegramError:
            log.warning("Could not set commands for staff %s", staff_id)


async def post_init(app: Application) -> None:
    db = Database(settings.db_path)
    await db.connect()
    app.bot_data["db"] = db
    app.bot_data["limiter"] = build_limiter()

    for owner_id in settings.owner_ids:
        await users.ensure_owner(db, owner_id)
    await config_store.load_all(db)

    if settings.seed_demo:
        created = await seed_demo(db)
        if created:
            log.info("Inserted %s demo properties", created)

    await _set_commands(app, db)
    log.info(
        "Bot @%s is ready · db=%s · owners=%s",
        app.bot.username,
        settings.db_path,
        list(settings.owner_ids),
    )


async def post_shutdown(app: Application) -> None:
    db = app.bot_data.get("db")
    if db is not None:
        await db.close()
    log.info("Bot stopped")


def build_application() -> Application:
    token = settings.require_token()
    app = (
        ApplicationBuilder()
        .token(token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .read_timeout(30)
        .write_timeout(30)
        .connect_timeout(15)
        .build()
    )
    handlers.register(app)
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    setup_logging()
    app = build_application()

    if settings.is_webhook:
        path = settings.webhook_path.strip("/")
        webhook_url = f"{settings.webhook_url.rstrip('/')}/{path}"
        log.info("Starting webhook mode on %s", webhook_url)
        app.run_webhook(
            listen="0.0.0.0",
            port=settings.webhook_port,
            url_path=path,
            webhook_url=webhook_url,
            secret_token=settings.webhook_secret or None,
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=settings.drop_pending_updates,
        )
    else:
        log.info("Starting polling mode")
        app.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=settings.drop_pending_updates,
        )


if __name__ == "__main__":
    main()
