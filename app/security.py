"""Authorisation helpers and a small anti-spam rate limiter.

Two independent layers protect sensitive data:

1. Role checks are enforced on every staff handler (defence in depth — the
   keyboards alone are never trusted).
2. Customer-facing queries never SELECT sensitive columns at all (see
   ``services.properties.PUBLIC_COLUMNS``), so even a bug in the UI cannot leak
   an exact address or an owner phone number.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from functools import wraps
from typing import Awaitable, Callable

from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from .config import settings
from .services import config_store, users

Handler = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[object]]


class RateLimiter:
    """Token-bucket-ish limiter: N actions per rolling window per user."""

    def __init__(self, window_seconds: float, burst: int):
        self.window = max(0.0, window_seconds)
        self.burst = max(1, burst)
        self._hits: dict[int, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, user_id: int) -> bool:
        if self.window <= 0:
            return True
        now = time.monotonic()
        async with self._lock:
            bucket = self._hits.setdefault(user_id, deque())
            while bucket and now - bucket[0] > self.window:
                bucket.popleft()
            if len(bucket) >= self.burst:
                return False
            bucket.append(now)
            if len(self._hits) > 5000:  # crude memory guard
                self._hits.clear()
            return True


async def _deny(update: Update, message: str) -> None:
    if update.callback_query is not None:
        await update.callback_query.answer(message, show_alert=True)
    elif update.effective_message is not None:
        await update.effective_message.reply_text(message)


def staff_required(func: Handler) -> Handler:
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        db = context.application.bot_data["db"]
        user = update.effective_user
        if user is None or not await users.is_staff(db, user.id):
            await _deny(update, "⛔ این بخش فقط برای مدیران است.")
            return ConversationHandler.END
        return await func(update, context)

    return wrapper


def owner_required(func: Handler) -> Handler:
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        db = context.application.bot_data["db"]
        user = update.effective_user
        if user is None or not await users.is_owner(db, user.id):
            await _deny(update, "⛔ این بخش فقط برای سازندهٔ ربات است.")
            return ConversationHandler.END
        return await func(update, context)

    return wrapper


def rate_limited(func: Handler) -> Handler:
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        db = context.application.bot_data.get("db")
        user = update.effective_user

        # Cheap global gates: blocked accounts and maintenance mode.  Staff are
        # never locked out, so the owner can always turn maintenance back off.
        if db is not None and user is not None:
            row = await users.get_user(db, user.id)
            if row is not None and row.get("is_blocked"):
                await _deny(update, "⛔ دسترسی شما به ربات مسدود شده است.")
                return None
            if (row or {}).get("role") not in ("owner", "admin"):
                if (await config_store.get(db, "maintenance", "0")) == "1":
                    await _deny(update, "🛠 ربات موقتاً در حال به‌روزرسانی است. کمی بعد تلاش کنید.")
                    return None

        limiter: RateLimiter | None = context.application.bot_data.get("limiter")
        if limiter is not None and user is not None:
            if not await limiter.allow(user.id):
                if update.callback_query is not None:
                    await update.callback_query.answer("⏳ کمی آرام‌تر! چند لحظه صبر کنید.")
                return None
        return await func(update, context)

    return wrapper


def build_limiter() -> RateLimiter:
    return RateLimiter(settings.rate_limit_seconds, settings.rate_limit_burst)
