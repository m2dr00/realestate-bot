from __future__ import annotations

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import ContextTypes, ConversationHandler

from .. import keyboards, texts, views
from ..config import settings
from ..security import rate_limited
from ..services import config_store, leads, properties, users
from ..utils import esc, fa_number, format_price, parse_price, to_fa


async def _blocked(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    db = context.application.bot_data["db"]
    user = update.effective_user
    if user is not None and await users.is_blocked(db, user.id):
        if update.effective_message is not None:
            await update.effective_message.reply_text("⛔ دسترسی شما به ربات مسدود شده است.")
        return True
    return False


async def _maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    db = context.application.bot_data["db"]
    user = update.effective_user
    if user is None:
        return False
    if await users.is_staff(db, user.id):
        return False
    if (await config_store.get(db, "maintenance", "0")) == "1":
        if update.effective_message is not None:
            await update.effective_message.reply_text(texts.maintenance())
        return True
    return False


@rate_limited
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    user = update.effective_user
    if user is None or await _blocked(update, context):
        return
    await users.touch_user(
        db,
        user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        is_owner=user.id in settings.owner_ids,
    )

    args = context.args or []
    if args:
        payload = args[0].strip()
        if payload.startswith("prop_"):
            code = payload[5:]
            prop = await properties.get_by_code(db, code)
            if prop is None and code.isdigit():
                prop = await properties.get(db, int(code))
            if prop is not None:
                await views.send_public_property(update, context, prop, delete_origin=False)
                return
            await update.effective_message.reply_text("😕 این ملک پیدا نشد یا حذف شده است.")
        elif payload.isdigit():
            prop = await properties.get(db, int(payload))
            if prop is not None:
                await views.send_public_property(update, context, prop, delete_origin=False)
                return

    if await _maintenance(update, context):
        return
    await views.send_main_menu(update, context)


@rate_limited
async def menu_home(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _blocked(update, context):
        return
    if update.callback_query is not None:
        await update.callback_query.answer()
    if await _maintenance(update, context):
        return
    await views.send_main_menu(update, context)


@rate_limited
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    is_staff = await users.is_staff(db, update.effective_user.id)
    await views.send_text(update, context, texts.help_text(is_staff), keyboards.back_home())


@rate_limited
async def menu_about(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    if update.callback_query is not None:
        await update.callback_query.answer()
    agency = await config_store.get(db, "agency_name", settings.agency_name)
    support = await config_store.get(db, "support_username", settings.support_username)
    bot_name = await config_store.get(db, "bot_name", settings.bot_name)
    await views.send_text(update, context, texts.about(agency, support, bot_name), keyboards.back_home(), edit=True)


@rate_limited
async def menu_my(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    if update.callback_query is not None:
        await update.callback_query.answer()
    user = update.effective_user
    row = await users.get_user(db, user.id) or {}
    my_leads = await leads.user_leads(db, user.id, limit=5)
    favs = await properties.list_favorites(db, user.id, page=0, per_page=1)

    role_label = {"owner": "سازنده", "admin": "مدیر", "customer": "مشتری"}.get(
        row.get("role", "customer"), "مشتری"
    )
    lines = [
        "👤 <b>حساب من</b>",
        "",
        f"نام: {esc(user.first_name or '—')}",
        f"آیدی: <code>{user.id}</code>",
        f"نقش: {role_label}",
        f"تلفن ثبت‌شده: <code>{esc(row.get('phone') or '—')}</code>",
        f"❤️ علاقه‌مندی: {fa_number(favs['total'])} ملک",
        f"📩 درخواست‌ها: {fa_number(len(my_leads))} مورد",
    ]
    if my_leads:
        lines += ["", "<b>آخرین درخواست‌ها</b>"]
        for lead in my_leads:
            from ..constants import LEAD_STATUSES, LEAD_TYPES

            lines.append(
                f"• #{to_fa(lead['id'])} — {LEAD_TYPES.get(lead['lead_type'], '')} — "
                f"{LEAD_STATUSES.get(lead['status'], lead['status'])}"
            )
    await views.send_text(update, context, "\n".join(lines), keyboards.back_home(), edit=True)


@rate_limited
async def share_property(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        property_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await views.safe_answer(query)
        return
    prop = await properties.get(db, property_id)
    if prop is None:
        await views.safe_answer(query, "این ملک در دسترس نیست.", show_alert=True)
        return
    await views.safe_answer(query)
    link = views.bot_link(context.bot.username, prop["code"])
    text = (
        f"🔗 <b>لینک اشتراک‌گذاری ملک {esc(prop['code'])}</b>\n\n"
        f"<code>{esc(link)}</code>\n\n"
        "این لینک را برای مشتری بفرستید؛ با باز کردن آن، آگهی به‌صورت عمومی "
        "(بدون آدرس دقیق و شمارهٔ مالک) نمایش داده می‌شود."
    )
    await views.send_text(update, context, text, keyboards.back_list(), edit=False)


async def noop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.callback_query is not None:
        await update.callback_query.answer()


# --------------------------------------------------------------------------- #
# Mortgage / deposit calculator
# --------------------------------------------------------------------------- #
CALC_STATE = 1


async def calc_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.callback_query is not None:
        await update.callback_query.answer()
    await views.send_text(
        update,
        context,
        "🧮 <b>ماشین‌حساب ودیعه و اجاره</b>\n\n"
        "یکی از گزینه‌ها را انتخاب کنید تا معادل آن را حساب کنم.",
        keyboards.calculator(),
        edit=True,
    )


async def calc_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    mode = "deposit" if query.data.endswith("deposit") else "rent"
    context.user_data["calc_mode"] = mode
    label = "ودیعه" if mode == "deposit" else "اجارهٔ ماهیانه"
    await context.bot.send_message(
        query.message.chat_id,
        f"💰 مبلغ <b>{label}</b> را وارد کنید.\n"
        "مثلاً «۵۰۰ میلیون» یا «۱.۵ میلیارد».\n\n"
        "برای لغو /cancel را بزنید.",
        parse_mode=ParseMode.HTML,
    )
    return CALC_STATE


async def calc_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    mode = context.user_data.get("calc_mode", "deposit")
    db = context.application.bot_data["db"]
    rate = await config_store.get_float(db, "deposit_to_rent_rate", settings.deposit_to_rent_rate)
    try:
        amount = parse_price(update.message.text or "", field="مبلغ")
    except ValueError as exc:
        await update.message.reply_text(f"❌ {exc}")
        return CALC_STATE

    if rate <= 0:
        await update.message.reply_text("نرخ تبدیل تنظیم نشده است. با پشتیبانی تماس بگیرید.")
        context.user_data.pop("calc_mode", None)
        return ConversationHandler.END

    if mode == "deposit":
        monthly = int(amount * rate)
        text = (
            "🧮 <b>نتیجهٔ محاسبه</b>\n\n"
            f"ودیعه: <b>{format_price(amount, settings.currency)}</b>\n"
            f"اجارهٔ ماهیانهٔ معادل: <b>{format_price(monthly, settings.currency)}</b>\n\n"
            f"<i>بر اساس نرخ {to_fa(round(rate * 100, 2))}٪ ماهانه.</i>\n"
            "این عدد تقریبی است و در معاملهٔ واقعی قابل مذاکره است."
        )
    else:
        deposit = int(amount / rate)
        text = (
            "🧮 <b>نتیجهٔ محاسبه</b>\n\n"
            f"اجارهٔ ماهیانه: <b>{format_price(amount, settings.currency)}</b>\n"
            f"ودیعهٔ معادل: <b>{format_price(deposit, settings.currency)}</b>\n\n"
            f"<i>بر اساس نرخ {to_fa(round(rate * 100, 2))}٪ ماهانه.</i>"
        )
    context.user_data.pop("calc_mode", None)
    await update.message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=keyboards.calculator()
    )
    return ConversationHandler.END


async def calc_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("calc_mode", None)
    await views.send_main_menu(update, context, "✖️ محاسبه لغو شد.")
    return ConversationHandler.END


@rate_limited
async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("wizard", None)
    context.user_data.pop("lead_flow", None)
    context.user_data.pop("calc_mode", None)
    context.user_data.pop("photo_add", None)
    context.user_data.pop("broadcast", None)
    context.user_data.pop("setting_key", None)
    context.user_data.pop("lead_note_id", None)
    await views.send_main_menu(update, context, "✖️ عملیات لغو شد.")


@rate_limited
async def unknown_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "متوجه نشدم 🤔\nاز منوی زیر انتخاب کنید:",
        reply_markup=keyboards.main_menu(
            await users.is_staff(context.application.bot_data["db"], update.effective_user.id),
            await users.is_owner(context.application.bot_data["db"], update.effective_user.id),
        ),
    )


async def my_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await update.message.reply_text(
        f"🆔 آیدی عددی شما: <code>{user.id}</code>",
        parse_mode=ParseMode.HTML,
    )
