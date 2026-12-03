from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from .. import keyboards, texts, views
from ..constants import LEAD_STATUSES
from ..security import staff_required
from ..services import audit, leads
from ..utils import esc, to_fa

log = logging.getLogger(__name__)

LEAD_NOTE_STATE = 1


@staff_required
async def leads_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await views.safe_answer(query)
    db = context.application.bot_data["db"]
    counts = await leads.counts(db)
    await views.send_text(
        update,
        context,
        "📩 <b>درخواست‌ها</b>\n\n"
        f"🆕 جدید: {to_fa(counts.get('new', 0))}\n"
        f"📞 پیگیری: {to_fa(counts.get('contacted', 0))}\n"
        f"✅ انجام‌شده: {to_fa(counts.get('done', 0))}\n"
        f"📋 مجموع: {to_fa(counts.get('total', 0))}\n\n"
        "یکی از فیلترها را انتخاب کنید:",
        keyboards.leads_filter(),
        edit=query is not None,
    )


@staff_required
async def leads_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    parts = (query.data or "").split(":")
    if len(parts) == 3:
        _, status, raw_page = parts
    else:
        status, raw_page = "all", "0"
    try:
        page = int(raw_page)
    except ValueError:
        page = 0

    data = await leads.list_leads(
        db,
        status=None if status == "all" else status,
        page=page,
        per_page=6,
    )
    title = "همه" if status == "all" else LEAD_STATUSES.get(status, status)
    header = f"📩 <b>درخواست‌ها</b> — {title}\n<i>{to_fa(data['total'])} مورد</i>"
    if not data["items"]:
        await views.send_text(
            update,
            context,
            header + "\n\nدرخواستی در این وضعیت نیست.",
            keyboards.leads_filter(),
            edit=True,
        )
        return

    rows: list[list] = []
    for lead in data["items"]:
        name = lead.get("name") or lead.get("username") or "مشتری"
        label = f"#{to_fa(lead['id'])} · {name} · {lead.get('phone') or '—'}"
        rows.append([keyboards.btn(label[:60], f"ld:{lead['id']}")])
    if data["pages"] > 1:
        rows.append(keyboards.pagination(f"ldp:{status}", data["page"], data["pages"]))
    rows.append([keyboards.btn("🔙 بازگشت", "ad:leads")])

    body = "\n\n".join(texts.lead_short(lead) for lead in data["items"])
    await views.send_text(
        update,
        context,
        f"{header}\n\n{body}",
        keyboards.kb(*rows),
        edit=True,
    )


@staff_required
async def lead_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        lead_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer()
        return
    lead = await leads.get(db, lead_id)
    if lead is None:
        await query.answer("درخواست پیدا نشد.", show_alert=True)
        return
    await query.answer()
    await views.send_lead_card(update, context, lead, edit=True)


@staff_required
async def lead_set_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    parts = (query.data or "").split(":")
    if len(parts) != 3:
        await query.answer()
        return
    _, raw_id, status = parts
    try:
        lead_id = int(raw_id)
    except ValueError:
        await query.answer()
        return
    if status not in LEAD_STATUSES:
        await query.answer("وضعیت نامعتبر است.", show_alert=True)
        return
    await leads.set_status(db, lead_id, status, update.effective_user.id)
    await audit.record(
        db, update.effective_user.id, "lead.status", target=str(lead_id), details=status
    )
    await query.answer(f"وضعیت: {LEAD_STATUSES[status]}")
    lead = await leads.get(db, lead_id)
    if lead:
        await views.send_lead_card(update, context, lead, edit=True)


@staff_required
async def lead_note_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    try:
        lead_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer()
        return ConversationHandler.END
    await query.answer()
    context.user_data["lead_note_id"] = lead_id
    await context.bot.send_message(
        query.message.chat_id,
        "🗒 یادداشت خود را دربارهٔ این درخواست بنویسید.\nبرای لغو /cancel را بزنید.",
    )
    return LEAD_NOTE_STATE


@staff_required
async def lead_note_save(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    lead_id = context.user_data.pop("lead_note_id", None)
    if not lead_id:
        return ConversationHandler.END
    db = context.application.bot_data["db"]
    note = (update.message.text or "").strip()[:1000]
    await leads.set_note(db, lead_id, note)
    await audit.record(db, update.effective_user.id, "lead.note", target=str(lead_id))
    lead = await leads.get(db, lead_id)
    await update.message.reply_text("✅ یادداشت ذخیره شد.")
    if lead:
        await views.send_lead_card(update, context, lead)
    return ConversationHandler.END


async def lead_note_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("lead_note_id", None)
    await views.send_main_menu(update, context, "✖️ ثبت یادداشت لغو شد.")
    return ConversationHandler.END


def build_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    return ConversationHandler(
        entry_points=[CallbackQueryHandler(lead_note_start, pattern=r"^ldnote:\d+$")],
        states={
            LEAD_NOTE_STATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, lead_note_save)
            ]
        },
        fallbacks=[
            CommandHandler("cancel", lead_note_cancel),
            CommandHandler("start", lead_note_cancel),
            CallbackQueryHandler(lead_note_cancel, pattern=r"^menu:home$"),
        ],
        allow_reentry=True,
        name="lead_note",
    )
