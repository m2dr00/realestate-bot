"""Shared rendering helpers used by several handlers and the wizard."""

from __future__ import annotations

import logging
from pathlib import Path

from telegram import InputMediaPhoto, LinkPreviewOptions, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from . import keyboards, texts
from .config import settings
from .constants import CATEGORIES, CITIES, DEAL_TYPES, SORTS
from .services import config_store, media, properties, users
from .utils import esc, fa_number, format_price, to_fa, truncate

log = logging.getLogger(__name__)

NO_PREVIEW = LinkPreviewOptions(is_disabled=True)


async def safe_answer(query, text: str | None = None, show_alert: bool = False) -> None:
    """Answer a callback query without ever raising on a stale query."""
    if query is None:
        return
    try:
        await query.answer(text, show_alert=show_alert)
    except TelegramError:
        pass


def _chat_id(update: Update) -> int | None:
    if update.effective_chat is not None:
        return update.effective_chat.id
    return None


async def send_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str | None = None) -> None:
    db = context.application.bot_data["db"]
    user = update.effective_user
    is_staff = await users.is_staff(db, user.id)
    is_owner = await users.is_owner(db, user.id)
    markup = keyboards.main_menu(is_staff, is_owner)
    if text is None:
        agency = await config_store.get(db, "agency_name", settings.agency_name)
        text = texts.welcome(user.first_name or "", agency, is_staff)
        note = (await config_store.get(db, "welcome_note", "") or "").strip()
        if note:
            text += f"\n\n{note}"

    if update.callback_query is not None and update.callback_query.message is not None:
        try:
            await update.callback_query.message.edit_text(
                text,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
                link_preview_options=NO_PREVIEW,
            )
            return
        except TelegramError as exc:
            if "not modified" in str(exc).lower():
                return
    chat_id = _chat_id(update)
    if chat_id is not None:
        await context.bot.send_message(
            chat_id,
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
            link_preview_options=NO_PREVIEW,
        )


async def send_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    markup=None,
    *,
    edit: bool = False,
) -> None:
    chat_id = _chat_id(update)
    if chat_id is None:
        return
    if edit and update.callback_query is not None and update.callback_query.message is not None:
        try:
            await update.callback_query.message.edit_text(
                text,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
                link_preview_options=NO_PREVIEW,
            )
            return
        except TelegramError as exc:
            if "not modified" in str(exc).lower():
                return
    await context.bot.send_message(
        chat_id,
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
        link_preview_options=NO_PREVIEW,
    )


async def _send_photo(bot, chat_id: int, image: dict) -> bool:
    file_id = image.get("file_id")
    if file_id:
        try:
            await bot.send_photo(chat_id, photo=file_id)
            return True
        except TelegramError:
            log.info("file_id failed for image %s, trying local copy", image.get("id"))
    path = media.absolute(image.get("local_path"))
    if path is not None:
        try:
            await bot.send_photo(chat_id, photo=path)
            return True
        except TelegramError:
            log.warning("Could not send local image %s", path)
    return False


async def send_album(bot, chat_id: int, images: list[dict], limit: int = 10) -> None:
    if not images:
        return
    items = images[:limit]
    if len(items) == 1:
        await _send_photo(bot, chat_id, items[0])
        return
    group = [InputMediaPhoto(media=image["file_id"]) for image in items]
    try:
        await bot.send_media_group(chat_id, media=group)
        return
    except TelegramError:
        log.info("Media group via file_id failed; falling back to individual photos")

    for image in items:
        path = media.absolute(image.get("local_path"))
        if path is not None:
            try:
                await bot.send_photo(chat_id, photo=path)
            except TelegramError:
                continue


async def _delete_origin(update: Update) -> None:
    if update.callback_query is not None and update.callback_query.message is not None:
        try:
            await update.callback_query.message.delete()
        except TelegramError:
            pass


async def send_public_property(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    prop: dict,
    *,
    delete_origin: bool = True,
) -> None:
    db = context.application.bot_data["db"]
    chat_id = _chat_id(update)
    if chat_id is None:
        return
    if delete_origin:
        await _delete_origin(update)

    images = await media.get_images(db, prop["id"])
    await send_album(context.bot, chat_id, images)

    is_fav = await properties.is_favorite(db, update.effective_user.id, prop["id"])
    markup = keyboards.property_public(prop["id"], is_fav, has_similar=True)
    await context.bot.send_message(
        chat_id,
        texts.property_public_card(prop, settings.currency),
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
        link_preview_options=NO_PREVIEW,
    )


async def send_staff_property(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    prop: dict,
    *,
    delete_origin: bool = True,
) -> None:
    db = context.application.bot_data["db"]
    chat_id = _chat_id(update)
    if chat_id is None:
        return
    if delete_origin:
        await _delete_origin(update)
    images_count = await media.count_images(db, prop["id"])
    await context.bot.send_message(
        chat_id,
        texts.property_staff_card(prop, images_count, settings.currency),
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.property_staff(prop["id"], bool(prop.get("is_featured"))),
        link_preview_options=NO_PREVIEW,
    )


async def send_lead_card(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    lead: dict,
    *,
    edit: bool = False,
) -> None:
    await send_text(
        update,
        context,
        texts.lead_card_text(lead),
        keyboards.lead_card(lead["id"]),
        edit=edit,
    )


def bot_link(username: str | None, code: str) -> str:
    if not username:
        return code
    return f"https://t.me/{username}?start=prop_{code}"


def filter_summary(filters: dict) -> str:
    parts: list[str] = []
    if filters.get("deal_type"):
        parts.append(DEAL_TYPES.get(filters["deal_type"], ""))
    if filters.get("category"):
        parts.append(CATEGORIES.get(filters["category"], ""))
    if filters.get("city"):
        parts.append(str(filters["city"]))
    if filters.get("q"):
        parts.append(f"«{filters['q']}»")
    if filters.get("max_price"):
        parts.append(f"تا {format_price(filters['max_price'], settings.currency)}")
    if filters.get("rooms"):
        parts.append(f"{to_fa(filters['rooms'])} اتاق")
    return " · ".join(part for part in parts if part) or "همهٔ املاک"


async def send_results(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    page: int = 0,
    *,
    edit: bool = True,
) -> None:
    db = context.application.bot_data["db"]
    user_id = update.effective_user.id
    state = context.user_data.get("results") or {}
    kind = state.get("kind", "search")
    filters = state.get("filters") or {}

    if kind == "fav":
        data = await properties.list_favorites(db, user_id, page=page, per_page=settings.page_size)
        header = "❤️ <b>علاقه‌مندی‌های شما</b>"
    elif kind == "similar":
        items = state.get("items") or []
        data = {"items": items, "total": len(items), "page": 0, "pages": 1}
        header = "🏡 <b>ملک‌های مشابه</b>"
    else:
        data = await properties.search(
            db, filters, page=page, per_page=settings.page_size, staff=False
        )
        header = (
            "🔎 <b>نتایج جستجو</b>"
            if filters
            else "🏠 <b>همهٔ املاک</b>"
        )

    state["page"] = data["page"]
    context.user_data["results"] = state

    items = data["items"]
    if not items:
        text = (
            f"{header}\n\n"
            "😕 ملکی با این مشخصات پیدا نشد.\n"
            "فیلترها را تغییر دهید یا بعداً دوباره سر بزنید."
        )
        markup = keyboards.kb(
            [keyboards.btn("🔎 تغییر فیلترها", "menu:search"), keyboards.btn("🏠 منوی اصلی", "menu:home")]
        )
        await send_text(update, context, text, markup, edit=edit)
        return

    lines = [header, ""]
    if kind == "search":
        lines.append(f"<i>{esc(filter_summary(filters))}</i>")
        lines.append("")
    for prop in items:
        lines.append(texts.property_row(prop, settings.currency))
        lines.append("")

    rows: list[list] = []
    for prop in items:
        rows.append(
            [
                keyboards.btn(
                    f"{prop['code']} · {truncate(prop['title'], 28)}",
                    f"pv:{prop['id']}",
                )
            ]
        )
    if data["pages"] > 1:
        rows.append(keyboards.pagination("pg", data["page"], data["pages"]))
    if kind == "search":
        rows.append([keyboards.btn("🔎 تغییر فیلترها", "menu:search")])
    rows.append([keyboards.btn("🏠 منوی اصلی", "menu:home")])

    text = "\n".join(lines).rstrip()
    text += f"\n\n📦 {fa_number(data['total'])} ملک"
    await send_text(update, context, text, keyboards.kb(*rows), edit=edit)
