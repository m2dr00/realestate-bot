from __future__ import annotations

from telegram import Update
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from .. import keyboards, views
from ..constants import CATEGORIES, DEAL_TYPES
from ..security import rate_limited
from ..services import properties
from ..utils import esc


@rate_limited
async def menu_browse(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    await views.send_text(
        update,
        context,
        "🏠 <b>جستجوی ملک</b>\n\nنوع معامله را انتخاب کنید:",
        keyboards.deal_types("browse"),
        edit=True,
    )


@rate_limited
async def browse_deal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    try:
        deal = query.data.split(":", 1)[1]
    except IndexError:
        return
    if deal not in DEAL_TYPES:
        return
    await views.send_text(
        update,
        context,
        f"🏠 <b>املاک {DEAL_TYPES[deal]}</b>\n\nدستهٔ ملک را انتخاب کنید:",
        keyboards.categories(deal),
        edit=True,
    )


@rate_limited
async def browse_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    parts = (query.data or "").split(":")
    if len(parts) != 3:
        return
    _, deal, category = parts
    if deal not in DEAL_TYPES or category not in CATEGORIES:
        return
    context.user_data["results"] = {
        "kind": "search",
        "filters": {"deal_type": deal, "category": category, "sort": "new"},
        "page": 0,
    }
    await views.send_results(update, context, 0, edit=True)


@rate_limited
async def page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    try:
        number = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        return
    await views.send_results(update, context, number, edit=True)


@rate_limited
async def back_to_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    state = context.user_data.get("results")
    if not state:
        await views.send_main_menu(update, context)
        return
    await views.send_results(update, context, state.get("page", 0), edit=False)


@rate_limited
async def favorites(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    context.user_data["results"] = {"kind": "fav", "filters": {}, "page": 0}
    await views.send_results(update, context, 0, edit=True)


@rate_limited
async def favorites_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data["results"] = {"kind": "fav", "filters": {}, "page": 0}
    await views.send_results(update, context, 0, edit=False)


@rate_limited
async def view_property(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        property_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("شناسه نامعتبر است.", show_alert=True)
        return

    prop = await properties.get(db, property_id)
    if prop is None:
        await query.answer("این ملک دیگر در دسترس نیست.", show_alert=True)
        return

    await query.answer()
    viewed = context.user_data.setdefault("viewed", set())
    if property_id not in viewed:
        viewed.add(property_id)
        await properties.increment_views(db, property_id)
        prop["views"] = int(prop.get("views") or 0) + 1

    await views.send_public_property(update, context, prop, delete_origin=True)


@rate_limited
async def similar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        property_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        return
    prop = await properties.get(db, property_id)
    if prop is None:
        await query.answer("این ملک در دسترس نیست.", show_alert=True)
        return
    await query.answer()
    items = await properties.similar(db, prop, limit=5)
    context.user_data["results"] = {"kind": "similar", "filters": {}, "items": items, "page": 0}
    if not items:
        await views.send_text(
            update,
            context,
            "🏡 ملک مشابهی پیدا نشد.",
            keyboards.back_list(),
            edit=True,
        )
        return
    await views.send_results(update, context, 0, edit=True)


@rate_limited
async def toggle_favorite(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        action, raw_id = (query.data or "").split(":", 1)
        property_id = int(raw_id)
    except (ValueError, IndexError):
        await query.answer()
        return

    prop = await properties.get(db, property_id)
    if prop is None:
        await query.answer("این ملک در دسترس نیست.", show_alert=True)
        return

    user_id = update.effective_user.id
    if action == "fav":
        await properties.add_favorite(db, user_id, property_id)
        is_fav = True
        message = "❤️ به علاقه‌مندی‌ها اضافه شد."
    else:
        await properties.remove_favorite(db, user_id, property_id)
        is_fav = False
        message = "💔 از علاقه‌مندی‌ها حذف شد."

    await query.answer(message)
    if query.message is not None:
        try:
            await query.message.edit_reply_markup(
                reply_markup=keyboards.property_public(property_id, is_fav)
            )
        except (BadRequest, TelegramError):
            pass
