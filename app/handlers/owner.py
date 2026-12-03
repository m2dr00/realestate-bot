from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from pathlib import Path

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import ContextTypes, ConversationHandler

from .. import keyboards, texts, views
from ..config import settings
from ..security import owner_required
from ..services import audit, config_store, stats, users
from ..utils import TEHRAN_TZ, esc, fa_number, jalali_datetime, to_fa

log = logging.getLogger(__name__)

ADD_ADMIN_STATE = 1
BROADCAST_STATE = 2
SETTING_STATE = 3

SETTING_LABELS = {
    "agency_name": "نام آژانس",
    "support_username": "یوزرنیم پشتیبانی (بدون @)",
    "default_city": "شهر پیش‌فرض",
    "deposit_to_rent_rate": "نرخ ماهانهٔ تبدیل ودیعه به اجاره (مثلاً 0.03)",
    "welcome_note": "یادداشت خوش‌آمدگویی",
}


@owner_required
async def panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await views.safe_answer(query)
    await views.send_text(
        update,
        context,
        "👑 <b>پنل سازنده</b>\n\n"
        "مدیریت ادمین‌ها، کاربران، تنظیمات و بکاپ در این بخش است.",
        keyboards.owner_panel(),
        edit=query is not None,
    )


@owner_required
async def stats_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await views.safe_answer(query)
    db = context.application.bot_data["db"]
    data = await stats.overview(db)
    await views.send_text(
        update,
        context,
        texts.stats_text(data, settings.currency),
        keyboards.kb(
            [
                keyboards.btn("🔄 به‌روزرسانی", "ow:stats"),
                keyboards.btn("🔙 پنل سازنده", "ow:panel"),
            ]
        ),
        edit=query is not None,
    )


# --------------------------------------------------------------------------- #
# Admins
# --------------------------------------------------------------------------- #
@owner_required
async def admins_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    await views.safe_answer(query)
    admins = await db.fetchall(
        "SELECT * FROM users WHERE role = 'admin' AND is_blocked = 0 ORDER BY created_at"
    )
    owner_ids = list(settings.owner_ids)
    lines = ["👥 <b>مدیران ربات</b>", ""]
    lines.append("<b>سازنده:</b>")
    for owner_id in owner_ids:
        row = await users.get_user(db, owner_id)
        name = (row or {}).get("first_name") or "—"
        lines.append(f"• {esc(name)} — <code>{owner_id}</code>")
    if not owner_ids:
        lines.append("• (OWNER_IDS در .env تنظیم نشده)")
    lines += ["", f"<b>ادمین‌ها ({to_fa(len(admins))}):</b>"]
    if admins:
        for admin in admins:
            name = admin.get("first_name") or admin.get("username") or "—"
            lines.append(f"• {esc(name)} — <code>{admin['user_id']}</code>")
    else:
        lines.append("• هنوز ادمینی اضافه نشده است.")
    await views.send_text(update, context, "\n".join(lines), keyboards.admins_list(admins), edit=True)


@owner_required
async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        target = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer()
        return
    if target in settings.owner_ids:
        await query.answer("سازنده را نمی‌توان حذف کرد.", show_alert=True)
        return
    row = await users.get_user(db, target)
    if row is None or row["role"] != "admin":
        await query.answer("این کاربر ادمین نیست.", show_alert=True)
        return
    await users.set_role(db, target, "customer")
    await audit.record(db, update.effective_user.id, "admin.remove", target=str(target))
    await query.answer("ادمین حذف شد.")
    await admins_panel(update, context)


@owner_required
async def add_admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await context.bot.send_message(
        query.message.chat_id,
        "➕ <b>افزودن ادمین</b>\n\n"
        "آیدی عددی کاربر را بفرستید، یا پیامی از او را برای ربات فوروارد کنید.\n"
        "⚠️ کاربر باید یک‌بار ربات را /start کرده باشد.\n\n"
        "برای لغو /cancel را بزنید.",
        parse_mode=ParseMode.HTML,
    )
    return ADD_ADMIN_STATE


@owner_required
async def add_admin_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    db = context.application.bot_data["db"]
    message = update.message
    target: int | None = None

    origin = getattr(message, "forward_origin", None)
    sender = getattr(origin, "sender_user", None) if origin is not None else None
    if sender is not None:
        target = sender.id
    else:
        digits = "".join(ch for ch in (message.text or "") if ch.isdigit() or ch == "-")
        if digits.lstrip("-").isdigit():
            target = int(digits)

    if target is None:
        await message.reply_text(
            "❌ آیدی معتبر نبود. یک عدد بفرستید یا پیام کاربر را فوروارد کنید."
        )
        return ADD_ADMIN_STATE
    if target in settings.owner_ids:
        await message.reply_text("این کاربر خودِ سازنده است.")
        return ConversationHandler.END

    await users.touch_user(db, target)
    await users.set_role(db, target, "admin")
    await audit.record(db, update.effective_user.id, "admin.add", target=str(target))
    await message.reply_text(f"✅ کاربر <code>{target}</code> ادمین شد.", parse_mode=ParseMode.HTML)

    from ..services import notify

    await notify.safe_send(
        context.bot,
        target,
        "🎉 شما به‌عنوان <b>ادمین</b> این ربات انتخاب شدید.\n"
        "برای دیدن پنل مدیریت /admin را بزنید.",
    )
    return ConversationHandler.END


# --------------------------------------------------------------------------- #
# Users
# --------------------------------------------------------------------------- #
async def _render_users(update: Update, context: ContextTypes.DEFAULT_TYPE, page: int) -> None:
    db = context.application.bot_data["db"]
    total = await users.count_users(db)
    pages = max(1, (total + 7) // 8)
    page = max(0, min(page, pages - 1))
    rows, total = await users.list_users(db, limit=8, offset=page * 8)
    lines = [f"👤 <b>کاربران</b> — {fa_number(total)} نفر", ""]
    for row in rows:
        name = row.get("first_name") or row.get("username") or "—"
        flag = "🚫" if row.get("is_blocked") else "✅"
        lines.append(f"{flag} {esc(name)} — <code>{row['user_id']}</code> — {row.get('role')}")
    await views.send_text(
        update,
        context,
        "\n".join(lines) or "کاربری نیست.",
        keyboards.users_list(rows, page, pages),
        edit=True,
    )


@owner_required
async def users_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.callback_query is not None:
        await update.callback_query.answer()
    await _render_users(update, context, 0)


@owner_required
async def users_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    try:
        page = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        page = 0
    await _render_users(update, context, page)


@owner_required
async def user_card(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        user_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await views.safe_answer(query)
        return
    row = await users.get_user(db, user_id)
    if row is None:
        await views.safe_answer(query, "کاربر پیدا نشد.", show_alert=True)
        return
    await views.safe_answer(query)
    blocked = bool(row.get("is_blocked"))
    text = (
        f"👤 <b>کاربر</b> <code>{user_id}</code>\n\n"
        f"نام: {esc(row.get('first_name') or '—')}\n"
        f"یوزرنیم: @{esc(row.get('username') or '—')}\n"
        f"نقش: {row.get('role')}\n"
        f"تلفن: <code>{esc(row.get('phone') or '—')}</code>\n"
        f"وضعیت: {'🚫 مسدود' if blocked else '✅ فعال'}\n"
        f"عضویت: {jalali_datetime(row.get('created_at'))}"
    )
    await views.send_text(
        update,
        context,
        text,
        keyboards.kb(
            [keyboards.btn("✅ رفع مسدودی" if blocked else "🚫 مسدود کردن", f"owblk:{user_id}")],
            [keyboards.btn("🔙 کاربران", "ow:users")],
        ),
        edit=True,
    )


@owner_required
async def toggle_block(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        user_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer()
        return
    if user_id in settings.owner_ids:
        await query.answer("سازنده را نمی‌توان مسدود کرد.", show_alert=True)
        return
    row = await users.get_user(db, user_id)
    if row is None:
        await query.answer("کاربر پیدا نشد.", show_alert=True)
        return
    new_state = not bool(row.get("is_blocked"))
    await users.set_blocked(db, user_id, new_state)
    await audit.record(
        db, update.effective_user.id, "user.block", target=str(user_id), details=str(new_state)
    )
    await query.answer("مسدود شد." if new_state else "رفع مسدودی شد.")
    await user_card(update, context)


# --------------------------------------------------------------------------- #
# Broadcast
# --------------------------------------------------------------------------- #
@owner_required
async def broadcast_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    total = await users.count_users(context.application.bot_data["db"])
    await context.bot.send_message(
        query.message.chat_id,
        f"📢 <b>پیام همگانی</b>\n\n"
        f"پیامی که می‌خواهید برای {fa_number(total)} کاربر ارسال شود را بفرستید.\n"
        "می‌تواند متن، عکس، ویدیو یا فوروارد باشد.\n\n"
        "برای لغو /cancel را بزنید.",
        parse_mode=ParseMode.HTML,
    )
    return BROADCAST_STATE


@owner_required
async def broadcast_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    message = update.message
    context.user_data["broadcast"] = {
        "chat_id": message.chat_id,
        "message_id": message.message_id,
    }
    await message.reply_text(
        "✅ پیام دریافت شد. ارسال به همهٔ کاربران؟",
        reply_markup=keyboards.broadcast_confirm(),
    )
    return ConversationHandler.END


@owner_required
async def broadcast_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    payload = context.user_data.pop("broadcast", None)
    if (query.data or "").endswith("cancel") or not payload:
        await query.answer("لغو شد.")
        await views.send_text(update, context, "✖️ ارسال همگانی لغو شد.", keyboards.owner_panel(), edit=True)
        return

    await query.answer("در حال ارسال…")
    db = context.application.bot_data["db"]
    targets = await users.broadcast_targets(db)
    sent = failed = 0
    for index, user_id in enumerate(targets, start=1):
        try:
            await context.bot.copy_message(
                chat_id=user_id,
                from_chat_id=payload["chat_id"],
                message_id=payload["message_id"],
            )
            sent += 1
        except TelegramError:
            failed += 1
        if index % 20 == 0:
            await asyncio.sleep(0.8)
        else:
            await asyncio.sleep(0.04)

    await audit.record(
        db, update.effective_user.id, "broadcast", details=f"sent={sent} failed={failed}"
    )
    await views.send_text(
        update,
        context,
        "📢 <b>ارسال همگانی تمام شد</b>\n\n"
        f"✅ موفق: {fa_number(sent)}\n"
        f"❌ ناموفق: {fa_number(failed)}",
        keyboards.owner_panel(),
        edit=True,
    )


# --------------------------------------------------------------------------- #
# Backup / audit / settings
# --------------------------------------------------------------------------- #
@owner_required
async def backup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    await query.answer("در حال ساخت بکاپ…")
    stamp = datetime.now(TEHRAN_TZ).strftime("%Y%m%d-%H%M%S")
    target = Path(settings.db_path).parent / f"backup-{stamp}.db"
    try:
        await db.backup_to(target)
        with target.open("rb") as handle:
            await context.bot.send_document(
                query.message.chat_id,
                document=handle,
                filename=target.name,
                caption="💾 بکاپ دیتابیس\nاین فایل شامل اطلاعات محرمانه است.",
            )
    finally:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass


@owner_required
async def audit_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    await query.answer()
    rows = await audit.recent(db, limit=20)
    lines = ["🧾 <b>آخرین عملیات</b>", ""]
    if not rows:
        lines.append("هنوز عملیاتی ثبت نشده است.")
    for row in rows:
        lines.append(
            f"• {esc(row['action'])} — {esc(str(row.get('target') or ''))} "
            f"— <code>{esc(str(row.get('actor_id') or ''))}</code> "
            f"— {jalali_datetime(row['created_at'])}"
        )
    await views.send_text(update, context, "\n".join(lines), keyboards.owner_panel(), edit=True)


@owner_required
async def settings_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    await views.safe_answer(query)
    maintenance = (await config_store.get(db, "maintenance", "0")) == "1"
    values = await config_store.all_values(db)
    lines = [
        "⚙️ <b>تنظیمات ربات</b>",
        "",
        f"🏷 نام آژانس: {esc(values.get('agency_name', '—'))}",
        f"📞 پشتیبانی: @{esc(values.get('support_username') or '—')}",
        f"🏙 شهر پیش‌فرض: {esc(values.get('default_city', '—'))}",
        f"📈 نرخ تبدیل: {esc(values.get('deposit_to_rent_rate', '—'))}",
        f"🛠 حالت تعمیر: {'روشن' if maintenance else 'خاموش'}",
    ]
    await views.send_text(
        update, context, "\n".join(lines), keyboards.settings_panel(maintenance), edit=True
    )


@owner_required
async def setting_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    key = (query.data or "").split(":", 1)[1]
    if key not in SETTING_LABELS:
        return ConversationHandler.END
    context.user_data["setting_key"] = key
    await context.bot.send_message(
        query.message.chat_id,
        f"⚙️ مقدار جدید برای <b>{SETTING_LABELS[key]}</b> را بفرستید.\n"
        "برای لغو /cancel را بزنید.",
        parse_mode=ParseMode.HTML,
    )
    return SETTING_STATE


@owner_required
async def setting_save(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    key = context.user_data.pop("setting_key", None)
    if not key:
        return ConversationHandler.END
    db = context.application.bot_data["db"]
    raw = (update.message.text or "").strip()
    if key == "deposit_to_rent_rate":
        try:
            value = float(raw.replace("٪", "").replace("%", "").strip())
            if value > 1:
                value = value / 100
            if not (0 < value <= 1):
                raise ValueError
        except ValueError:
            await update.message.reply_text("❌ عددی بین ۰ و ۱ بفرستید (مثلاً 0.03).")
            return SETTING_STATE
        await config_store.set(db, key, value)
    else:
        if not raw:
            await update.message.reply_text("❌ مقدار خالی مجاز نیست.")
            return SETTING_STATE
        if key == "support_username":
            raw = raw.lstrip("@")
        await config_store.set(db, key, raw[:200])

    await audit.record(db, update.effective_user.id, "settings.update", target=key)
    await update.message.reply_text("✅ ذخیره شد.")
    await settings_panel(update, context)
    return ConversationHandler.END


@owner_required
async def toggle_maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    current = (await config_store.get(db, "maintenance", "0")) == "1"
    await config_store.set(db, "maintenance", "0" if current else "1")
    await audit.record(
        db, update.effective_user.id, "settings.maintenance", details=str(not current)
    )
    await query.answer("حالت تعمیر روشن شد." if not current else "حالت تعمیر خاموش شد.")
    await settings_panel(update, context)


def build_add_admin_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    return ConversationHandler(
        entry_points=[CallbackQueryHandler(add_admin_start, pattern=r"^ow:addadmin$")],
        states={
            ADD_ADMIN_STATE: [
                MessageHandler(filters.FORWARDED, add_admin_receive),
                MessageHandler(filters.TEXT & ~filters.COMMAND, add_admin_receive),
            ]
        },
        fallbacks=[
            CommandHandler("cancel", _cancel_add_admin),
            CommandHandler("start", _cancel_add_admin),
        ],
        allow_reentry=True,
        name="add_admin",
    )


def build_broadcast_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    return ConversationHandler(
        entry_points=[CallbackQueryHandler(broadcast_start, pattern=r"^ow:broadcast$")],
        states={
            BROADCAST_STATE: [
                MessageHandler(filters.ALL & ~filters.COMMAND, broadcast_receive)
            ]
        },
        fallbacks=[
            CommandHandler("cancel", _cancel_broadcast),
            CommandHandler("start", _cancel_broadcast),
        ],
        allow_reentry=True,
        name="broadcast",
    )


def build_settings_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    return ConversationHandler(
        entry_points=[CallbackQueryHandler(setting_start, pattern=r"^owset:[a-z_]+$")],
        states={
            SETTING_STATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, setting_save)
            ]
        },
        fallbacks=[
            CommandHandler("cancel", _cancel_setting),
            CommandHandler("start", _cancel_setting),
        ],
        allow_reentry=True,
        name="settings",
    )


async def _cancel_add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await views.send_main_menu(update, context, "✖️ افزودن ادمین لغو شد.")
    return ConversationHandler.END


async def _cancel_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("broadcast", None)
    await views.send_main_menu(update, context, "✖️ ارسال همگانی لغو شد.")
    return ConversationHandler.END


async def _cancel_setting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("setting_key", None)
    await views.send_main_menu(update, context, "✖️ تنظیمات لغو شد.")
    return ConversationHandler.END
