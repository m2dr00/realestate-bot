from __future__ import annotations

import logging

from telegram import Bot, InlineKeyboardMarkup, LinkPreviewOptions
from telegram.constants import ParseMode
from telegram.error import TelegramError

from ..config import settings
from ..database import Database
from ..utils import esc
from . import users

log = logging.getLogger(__name__)


async def safe_send(
    bot: Bot,
    chat_id: int,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    disable_preview: bool = True,
) -> bool:
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
            link_preview_options=LinkPreviewOptions(is_disabled=disable_preview),
        )
        return True
    except TelegramError as exc:
        log.info("Could not deliver message to %s: %s", chat_id, exc)
        return False


async def notify_staff(
    bot: Bot,
    db: Database,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    exclude: int | None = None,
) -> int:
    delivered = 0
    for user_id in await users.staff_ids(db):
        if exclude is not None and user_id == exclude:
            continue
        if await safe_send(bot, user_id, text, reply_markup=reply_markup):
            delivered += 1
    return delivered


async def notify_owner(bot: Bot, db: Database, text: str) -> None:
    for user_id in await users.staff_ids(db):
        row = await users.get_user(db, user_id)
        if row and row["role"] == "owner":
            await safe_send(bot, user_id, text)


def lead_alert(lead: dict, property_row: dict | None = None) -> str:
    from ..constants import LEAD_TYPES

    lines = ["🔔 <b>درخواست جدید</b>", ""]
    lines.append(f"نوع: {LEAD_TYPES.get(lead.get('lead_type'), lead.get('lead_type'))}")
    if lead.get("name"):
        lines.append(f"نام: {esc(lead['name'])}")
    if lead.get("phone"):
        lines.append(f"تلفن: <code>{esc(lead['phone'])}</code>")
    if lead.get("username"):
        lines.append(f"یوزرنیم: @{esc(lead['username'])}")
    if property_row:
        lines.append(f"ملک: {esc(property_row.get('code'))} — {esc(property_row.get('title'))}")
    elif lead.get("property_code"):
        lines.append(f"ملک: {esc(lead['property_code'])}")
    if lead.get("message"):
        lines.append(f"پیام: {esc(lead['message'])}")
    lines.append(f"شناسه: <code>{lead.get('id')}</code>")
    return "\n".join(lines)
