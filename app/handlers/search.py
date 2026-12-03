from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from .. import keyboards, views
from ..constants import CATEGORIES, CITIES, DEAL_TYPES, SORTS
from ..security import rate_limited
from ..utils import clean, esc

SEARCH_TEXT_STATE = 1


def default_filters() -> dict:
    return {"sort": "new"}


def _panel_text(filters: dict) -> str:
    return (
        "🔎 <b>جستجوی پیشرفته</b>\n\n"
        f"<i>فیلتر فعلی: {esc(views.filter_summary(filters))}</i>\n\n"
        "گزینه‌ها را انتخاب کنید و در پایان «نمایش نتایج» را بزنید."
    )


async def _render_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    filters = context.user_data.setdefault("search_filters", default_filters())
    await views.send_text(
        update, context, _panel_text(filters), keyboards.search_panel(filters), edit=True
    )


@rate_limited
async def menu_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await views.safe_answer(query)
    context.user_data.setdefault("search_filters", default_filters())
    await _render_panel(update, context)


@rate_limited
async def filter_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer()
        return

    action, field, value = parts[0], parts[1], parts[2]
    filters = context.user_data.setdefault("search_filters", default_filters())

    if action == "sf":
        if field == "deal":
            if value == "any":
                filters.pop("deal_type", None)
            elif value in DEAL_TYPES:
                filters["deal_type"] = value
        elif field == "cat":
            if value == "any":
                filters.pop("category", None)
            elif value in CATEGORIES:
                filters["category"] = value
        elif field == "city":
            if value == "any":
                filters.pop("city", None)
                filters.pop("city_key", None)
            elif value in CITIES:
                filters["city"] = CITIES[value]
                filters["city_key"] = value
        elif field == "max":
            try:
                amount = int(value)
            except ValueError:
                amount = 0
            if amount > 0:
                filters["max_price"] = amount
            else:
                filters.pop("max_price", None)
        elif field == "rooms":
            if value == "any":
                filters.pop("rooms", None)
            elif value == "4+":
                filters["rooms"] = "4+"
            else:
                try:
                    filters["rooms"] = int(value)
                except ValueError:
                    filters.pop("rooms", None)
        elif field == "sort":
            if value in SORTS:
                filters["sort"] = value
        context.user_data["search_filters"] = filters
        await query.answer()
        await _render_panel(update, context)
        return

    await query.answer()


@rate_limited
async def apply_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    filters = dict(context.user_data.get("search_filters") or default_filters())
    context.user_data["results"] = {"kind": "search", "filters": filters, "page": 0}
    await views.send_results(update, context, 0, edit=True)


@rate_limited
async def reset_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer("فیلترها پاک شد.")
    context.user_data["search_filters"] = default_filters()
    await _render_panel(update, context)


@rate_limited
async def ask_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await context.bot.send_message(
        query.message.chat_id,
        "🔤 عبارت جستجو را بنویسید.\n"
        "می‌توانید کد ملک، عنوان، محله یا منطقه را وارد کنید.\n\n"
        "برای لغو /cancel را بزنید.",
    )
    return SEARCH_TEXT_STATE


async def receive_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = clean(update.message.text or "", 60)
    if len(text) < 2:
        await update.message.reply_text("عبارت خیلی کوتاه است. دوباره بنویسید.")
        return SEARCH_TEXT_STATE
    filters = context.user_data.setdefault("search_filters", default_filters())
    filters["q"] = text
    context.user_data["search_filters"] = filters
    context.user_data["results"] = {"kind": "search", "filters": dict(filters), "page": 0}
    await views.send_results(update, context, 0, edit=False)
    return ConversationHandler.END


async def cancel_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await views.send_main_menu(update, context, "✖️ جستجو لغو شد.")
    return ConversationHandler.END


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.setdefault("search_filters", default_filters())
    await _render_panel(update, context)


def build_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    return ConversationHandler(
        entry_points=[CallbackQueryHandler(ask_text, pattern=r"^sf:text$")],
        states={
            SEARCH_TEXT_STATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)
            ]
        },
        fallbacks=[
            CommandHandler("cancel", cancel_search),
            CommandHandler("start", cancel_search),
            CallbackQueryHandler(cancel_search, pattern=r"^menu:home$"),
        ],
        allow_reentry=True,
        name="search_text",
    )
