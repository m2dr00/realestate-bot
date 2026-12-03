"""Customer lead flows: visit request, consultation, and property request."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import ContextTypes, ConversationHandler

from .. import keyboards, texts, views
from ..config import settings
from ..constants import DEAL_TYPES, LEAD_TYPES
from ..security import rate_limited
from ..services import leads, notify, properties, users
from ..utils import clean, esc, format_price, parse_phone, parse_price, to_fa

log = logging.getLogger(__name__)

LEAD_STATE = 1


@dataclass
class FlowStep:
    key: str
    label: str
    question: str
    kind: str = "text"  # text | phone | price | choice
    optional: bool = False
    max_len: int = 300
    min_len: int = 2
    parse: Callable[[str, dict], Any] | None = None


def _name_step() -> FlowStep:
    return FlowStep("name", "نام", "👤 نام و نام خانوادگی خود را بنویسید:", max_len=60, min_len=2)


def _phone_step() -> FlowStep:
    return FlowStep(
        "phone",
        "تلفن",
        "📞 شمارهٔ موبایل خود را بنویسید تا کارشناس تماس بگیرد.\nمثال: ۰۹۱۲۳۴۵۶۷۸۹",
        kind="phone",
    )


def steps_for(kind: str) -> list[FlowStep]:
    if kind == "visit":
        return [
            _name_step(),
            _phone_step(),
            FlowStep(
                "message",
                "توضیحات",
                "🗒 اگر توضیح یا زمان دلخواهی برای بازدید دارید بنویسید.",
                optional=True,
                max_len=400,
                min_len=0,
            ),
        ]
    if kind == "consult":
        return [
            _name_step(),
            _phone_step(),
            FlowStep(
                "message",
                "موضوع مشاوره",
                "💬 دربارهٔ چه چیزی مشاوره می‌خواهید؟ (خرید، فروش، اجاره، سرمایه‌گذاری …)",
                max_len=400,
                min_len=3,
            ),
        ]
    return [
        FlowStep(
            "deal_type",
            "نوع معامله",
            "🏷 دنبال چه نوع معامله‌ای هستید؟",
            kind="choice",
        ),
        FlowStep(
            "city",
            "شهر و منطقه",
            "📍 شهر و منطقهٔ مورد نظر را بنویسید.\nمثلاً: تهران، منطقه ۵",
            max_len=80,
        ),
        FlowStep(
            "budget",
            "بودجه",
            "💰 بودجه یا ودیعهٔ مورد نظر را بنویسید.\nمثلاً «تا ۵ میلیارد» یا «۵۰۰ میلیون».",
            kind="price",
        ),
        FlowStep(
            "message",
            "توضیحات",
            "📝 توضیحات بیشتر (متراژ، تعداد اتاق، امکانات …).",
            optional=True,
            max_len=400,
            min_len=0,
        ),
        _phone_step(),
    ]


def _state(context: ContextTypes.DEFAULT_TYPE) -> dict | None:
    return context.user_data.get("lead_flow")


def _current(state: dict) -> FlowStep:
    return state["steps"][state["idx"]]


def _render(state: dict) -> str:
    step = _current(state)
    title = {
        "visit": "📅 <b>درخواست بازدید</b>",
        "consult": "📞 <b>درخواست مشاوره</b>",
        "request": "📝 <b>ثبت درخواست ملک</b>",
    }.get(state["kind"], "📩 <b>درخواست</b>")
    progress = f"مرحله {to_fa(state['idx'] + 1)} از {to_fa(len(state['steps']))}"
    lines = [title]
    if state.get("property"):
        prop = state["property"]
        lines.append(f"<code>{esc(prop.get('code'))}</code> — {esc(prop.get('title'))}")
    lines += ["", f"<b>{esc(step.label)}</b> · {progress}", "", step.question]
    if step.optional:
        lines += ["", "<i>این مرحله اختیاری است.</i>"]
    return "\n".join(lines)


def _markup(state: dict) -> keyboards.InlineKeyboardMarkup:
    step = _current(state)
    rows: list[list] = []
    if step.kind == "choice":
        return keyboards.lead_flow_deals()
    if step.kind == "phone":
        saved = state.get("saved_phone")
        if saved:
            rows.append([keyboards.btn(f"📱 استفاده از شمارهٔ {saved}", "lf:useprev")])
    if step.optional:
        rows.append([keyboards.btn("⏭ رد کردن", "lf:skip")])
    rows.append([keyboards.btn("✖️ انصراف", "lf:cancel")])
    return keyboards.kb(*rows)


async def _show(context: ContextTypes.DEFAULT_TYPE, state: dict) -> None:
    await context.bot.send_message(
        state["chat_id"],
        _render(state),
        parse_mode=ParseMode.HTML,
        reply_markup=_markup(state),
        link_preview_options=views.NO_PREVIEW,
    )


async def _begin(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    kind: str,
    *,
    prop: dict | None = None,
) -> int:
    db = context.application.bot_data["db"]
    user = update.effective_user
    row = await users.get_user(db, user.id) or {}
    state = {
        "kind": kind,
        "property": prop,
        "property_id": prop["id"] if prop else None,
        "steps": steps_for(kind),
        "idx": 0,
        "data": {},
        "chat_id": update.effective_chat.id,
        "saved_phone": row.get("phone"),
        "username": user.username,
        "first_name": user.first_name,
    }
    context.user_data["lead_flow"] = state
    await _show(context, state)
    return LEAD_STATE


@rate_limited
async def start_visit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        property_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer()
        return ConversationHandler.END
    prop = await properties.get(db, property_id)
    if prop is None:
        await query.answer("این ملک در دسترس نیست.", show_alert=True)
        return ConversationHandler.END
    await query.answer()
    return await _begin(update, context, "visit", prop=prop)


@rate_limited
async def start_consult(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query is not None:
        await update.callback_query.answer()
    return await _begin(update, context, "consult")


@rate_limited
async def start_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query is not None:
        await update.callback_query.answer()
    return await _begin(update, context, "request")


def _next(state: dict) -> None:
    state["idx"] += 1


async def _advance(update: Update, context: ContextTypes.DEFAULT_TYPE, state: dict) -> int:
    _next(state)
    if state["idx"] >= len(state["steps"]):
        return await _submit(update, context, state)
    await _show(context, state)
    return LEAD_STATE


async def lead_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    state = _state(context)
    if not state:
        return ConversationHandler.END
    step = _current(state)
    if step.kind == "choice":
        await update.message.reply_text("لطفاً از دکمه‌های بالا استفاده کنید.")
        return LEAD_STATE

    raw = (update.message.text or "").strip()
    try:
        if step.kind == "phone":
            value = parse_phone(raw)
        elif step.kind == "price":
            value = parse_price(raw, field="بودجه")
        else:
            value = clean(raw, step.max_len)
            if len(value) < step.min_len:
                raise ValueError(f"{step.label} باید حداقل {to_fa(step.min_len)} نویسه باشد.")
    except ValueError as exc:
        await update.message.reply_text(f"❌ {exc}")
        return LEAD_STATE

    state["data"][step.key] = value
    return await _advance(update, context, state)


async def lead_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    state = _state(context)
    if not state:
        await query.answer()
        return ConversationHandler.END

    data = query.data or ""
    if data == "lf:cancel":
        await query.answer()
        context.user_data.pop("lead_flow", None)
        await views.send_main_menu(update, context, "✖️ درخواست لغو شد.")
        return ConversationHandler.END

    if data == "lf:skip":
        step = _current(state)
        if not step.optional:
            await query.answer("این مرحله اجباری است.", show_alert=True)
            return LEAD_STATE
        await query.answer()
        state["data"][step.key] = ""
        return await _advance(update, context, state)

    if data == "lf:useprev":
        await query.answer()
        state["data"]["phone"] = state["saved_phone"]
        return await _advance(update, context, state)

    if data.startswith("lf:deal:"):
        await query.answer()
        value = data.split(":", 2)[2]
        if value not in DEAL_TYPES:
            return LEAD_STATE
        state["data"]["deal_type"] = value
        return await _advance(update, context, state)

    await query.answer()
    return LEAD_STATE


def _compose_message(state: dict) -> str:
    kind = state["kind"]
    data = state["data"]
    if kind == "request":
        budget = data.get("budget")
        parts = [
            f"نوع معامله: {DEAL_TYPES.get(data.get('deal_type'), '—')}",
            f"شهر/منطقه: {data.get('city', '—')}",
            f"بودجه: {format_price(budget, settings.currency) if budget else '—'}",
        ]
        if data.get("message"):
            parts.append(f"توضیحات: {data['message']}")
        return "\n".join(parts)
    return data.get("message") or ""


async def _submit(update: Update, context: ContextTypes.DEFAULT_TYPE, state: dict) -> int:
    db = context.application.bot_data["db"]
    user = update.effective_user
    data = state["data"]
    phone = data.get("phone")
    name = data.get("name")
    message = _compose_message(state)
    kind = state["kind"]

    lead_id = await leads.create(
        db,
        property_id=state.get("property_id"),
        customer_user_id=user.id,
        name=name,
        phone=phone,
        message=message,
        lead_type=kind,
    )
    if phone:
        await users.set_phone(db, user.id, phone)

    lead = await leads.get(db, lead_id) or {}
    lead["username"] = state.get("username")
    alert = texts.lead_card_text(lead)
    if state.get("property"):
        prop = state["property"]
        alert += f"\n🔗 لینک: {views.bot_link(context.bot.username, prop.get('code'))}"

    await notify.notify_staff(
        context.bot,
        db,
        alert,
        reply_markup=keyboards.lead_card(lead_id),
    )

    context.user_data.pop("lead_flow", None)
    type_label = LEAD_TYPES.get(kind, "درخواست")
    lines = [
        "✅ <b>درخواست شما ثبت شد</b>",
        "",
        f"نوع: {type_label}",
        f"شمارهٔ پیگیری: <code>#{to_fa(lead_id)}</code>",
    ]
    if state.get("property"):
        lines.append(f"ملک: <code>{esc(state['property'].get('code'))}</code>")
    lines += [
        "",
        "کارشناس ما در اولین فرصت با شما تماس می‌گیرد.",
        "ممنون که به ما اعتماد کردید 🌹",
    ]
    await context.bot.send_message(
        state["chat_id"],
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.back_home(),
    )
    return ConversationHandler.END


async def cancel_lead(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("lead_flow", None)
    await views.send_main_menu(update, context, "✖️ درخواست لغو شد.")
    return ConversationHandler.END


def build_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_visit, pattern=r"^lead:\d+$"),
            CallbackQueryHandler(start_consult, pattern=r"^menu:consult$"),
            CallbackQueryHandler(start_request, pattern=r"^menu:request$"),
            CommandHandler("contact", start_consult),
        ],
        states={
            LEAD_STATE: [
                CallbackQueryHandler(lead_callback, pattern=r"^lf:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, lead_text),
            ]
        },
        fallbacks=[
            CommandHandler("cancel", cancel_lead),
            CommandHandler("start", cancel_lead),
            CallbackQueryHandler(cancel_lead, pattern=r"^lf:cancel$"),
            CallbackQueryHandler(cancel_lead, pattern=r"^menu:home$"),
        ],
        allow_reentry=True,
        name="lead_flow",
    )
