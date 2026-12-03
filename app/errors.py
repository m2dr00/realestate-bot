from __future__ import annotations

import logging
import time

from telegram import Update
from telegram.error import NetworkError, TelegramError, TimedOut
from telegram.ext import ContextTypes

from .config import settings
from .services import notify

log = logging.getLogger(__name__)

_last_notice = 0.0


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    global _last_notice
    error = context.error
    log.exception("Unhandled error while processing update", exc_info=error)

    if isinstance(error, (NetworkError, TimedOut)):
        return

    if isinstance(update, Update) and update.effective_message is not None:
        try:
            await update.effective_message.reply_text(
                "❌ خطایی رخ داد. لطفاً دوباره تلاش کنید یا بعداً سر بزنید."
            )
        except TelegramError:
            pass

    if not settings.notify_owner_on_error:
        return
    now = time.monotonic()
    if now - _last_notice < 120:
        return
    _last_notice = now

    db = context.application.bot_data.get("db")
    if db is None:
        return
    try:
        await notify.notify_owner(
            context.bot,
            db,
            "⚠️ <b>خطای مدیریت‌نشده</b>\n\n"
            f"<code>{type(error).__name__}: {str(error)[:400]}</code>",
        )
    except TelegramError:
        pass
