"""Conversational listing wizard (create + per-field edit + photo upload).

The wizard is data-driven: every question is a :class:`Step`, so adding a field
means adding one entry instead of a new state machine branch.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from . import keyboards, texts, views
from .config import settings
from .constants import AMENITIES, CATEGORIES, DEAL_TYPES, MAX_ADDRESS, MAX_DESCRIPTION, MAX_TITLE
from .security import staff_required
from .services import audit, media, notify, properties
from .utils import (
    clean,
    esc,
    normalize_digits,
    parse_int,
    parse_phone,
    parse_price,
    parse_year,
    to_fa,
)

log = logging.getLogger(__name__)

WIZARD_STATE, PHOTO_STATE = 1, 2

ParseFn = Callable[[str, dict], Any]
PromptFn = Callable[[dict], str]


@dataclass
class Step:
    key: str
    kind: str  # text | int | price | year | phone | choice | multi | photos
    prompt: PromptFn
    label: str = ""
    skippable: bool = False
    options: list[tuple[str, str]] | None = None
    parse: ParseFn | None = None
    should_ask: Callable[[dict], bool] | None = None
    hint: str = ""


def _static(text: str) -> PromptFn:
    def render(_data: dict) -> str:
        return text
    return render


def _text_parser(*, field_name: str, max_len: int, min_len: int = 2) -> ParseFn:
    def parse(raw: str, _data: dict) -> str:
        value = clean(raw, max_len)
        if len(value) < min_len:
            raise ValueError(f"{field_name} باید حداقل {to_fa(min_len)} نویسه باشد.")
        return value
    return parse


def _price_prompt(data: dict) -> str:
    if data.get("deal_type") == "rent":
        return (
            "💰 <b>ودیعه</b> را وارد کنید.\n"
            "می‌توانید «۵۰۰ میلیون»، «۱.۵ میلیارد» یا عدد کامل بنویسید."
        )
    return (
        "💰 <b>قیمت کل</b> را وارد کنید.\n"
        "می‌توانید «۲.۵ میلیارد»، «۸۵۰ میلیون» یا عدد کامل بنویسید."
    )


def _rent_prompt(data: dict) -> str:
    return (
        "🔑 <b>اجارهٔ ماهیانه</b> را وارد کنید.\n"
        "مثلاً «۱۵ میلیون» یا «۲۵ میلیون»."
    )


def _area_prompt(data: dict) -> str:
    if data.get("category") == "land":
        return "📐 <b>متراژ زمین</b> را به متر مربع وارد کنید (مثلاً ۵۰۰)."
    return "📐 <b>متراژ</b> را به متر مربع وارد کنید (مثلاً ۱۲۰)."


STEPS: dict[str, Step] = {
    "deal_type": Step(
        key="deal_type",
        kind="choice",
        label="نوع معامله",
        prompt=_static("🏷 نوع معامله را انتخاب کنید:"),
        options=list(DEAL_TYPES.items()),
    ),
    "category": Step(
        key="category",
        kind="choice",
        label="دستهٔ ملک",
        prompt=_static("🏢 دستهٔ ملک را انتخاب کنید:"),
        options=list(CATEGORIES.items()),
    ),
    "title": Step(
        key="title",
        kind="text",
        label="عنوان آگهی",
        prompt=_static(
            "📝 <b>عنوان آگهی</b> را بنویسید.\n"
            "<i>مثلاً: آپارتمان ۱۲۰ متری نوساز، سعادت‌آباد</i>"
        ),
        parse=_text_parser(field_name="عنوان", max_len=MAX_TITLE, min_len=5),
        hint="عنوان کوتاه و گویا بنویسید؛ همین متن به مشتری نشان داده می‌شود.",
    ),
    "description": Step(
        key="description",
        kind="text",
        label="توضیحات",
        prompt=_static(
            "📄 <b>توضیحات ملک</b> را بنویسید.\n"
            "<i>امکانات، موقعیت، بازسازی، شرایط پرداخت و …</i>"
        ),
        parse=_text_parser(field_name="توضیحات", max_len=MAX_DESCRIPTION, min_len=3),
        skippable=True,
    ),
    "city": Step(
        key="city",
        kind="text",
        label="شهر",
        prompt=_static("🏙 <b>شهر</b> را وارد کنید (مثلاً تهران)."),
        parse=_text_parser(field_name="شهر", max_len=40, min_len=2),
    ),
    "region": Step(
        key="region",
        kind="text",
        label="منطقه",
        prompt=_static(
            "📍 <b>منطقه</b> را وارد کنید.\n"
            "<i>مثلاً «منطقه ۳» یا «سعادت‌آباد». همین مورد به‌عنوان موقعیت حدودی "
            "به مشتری نشان داده می‌شود.</i>"
        ),
        parse=_text_parser(field_name="منطقه", max_len=60, min_len=2),
        hint="آدرس دقیق هرگز به مشتری نمایش داده نمی‌شود.",
    ),
    "neighborhood": Step(
        key="neighborhood",
        kind="text",
        label="محله",
        prompt=_static("🏘 نام <b>محله</b> را وارد کنید (اختیاری)."),
        parse=_text_parser(field_name="محله", max_len=60, min_len=2),
        skippable=True,
    ),
    "approx_address": Step(
        key="approx_address",
        kind="text",
        label="آدرس حدودی",
        prompt=_static(
            "🗺 <b>آدرس حدودی</b> را بنویسید؛ همان چیزی که مشتری می‌بیند.\n"
            "<i>مثلاً: تهران، منطقه ۳، نزدیک پارک ملت</i>"
        ),
        parse=_text_parser(field_name="آدرس حدودی", max_len=MAX_ADDRESS, min_len=5),
        skippable=True,
        hint="اگر خالی بماند، «شهر، منطقه» نمایش داده می‌شود.",
    ),
    "exact_address": Step(
        key="exact_address",
        kind="text",
        label="آدرس دقیق 🔒",
        prompt=_static(
            "🔒 <b>آدرس دقیق</b> را وارد کنید.\n"
            "<i>این آدرس فقط برای مدیران قابل مشاهده است و هرگز به مشتری نشان داده نمی‌شود.</i>"
        ),
        parse=_text_parser(field_name="آدرس دقیق", max_len=MAX_ADDRESS, min_len=5),
        skippable=True,
    ),
    "area": Step(
        key="area",
        kind="int",
        label="متراژ",
        prompt=_area_prompt,
        parse=lambda raw, _d: parse_int(raw, field="متراژ", minimum=1, maximum=100_000),
    ),
    "land_area": Step(
        key="land_area",
        kind="int",
        label="متراژ زمین",
        prompt=_static("🌱 <b>متراژ زمین</b> را وارد کنید (متر مربع)."),
        parse=lambda raw, _d: parse_int(raw, field="متراژ زمین", minimum=1, maximum=1_000_000),
        skippable=True,
        should_ask=lambda d: d.get("category") in ("villa", "garden"),
    ),
    "rooms": Step(
        key="rooms",
        kind="int",
        label="تعداد اتاق",
        prompt=_static("🛏 <b>تعداد اتاق</b> را وارد کنید (۰ برای بدون اتاق)."),
        parse=lambda raw, _d: parse_int(raw, field="تعداد اتاق", minimum=0, maximum=20),
        should_ask=lambda d: d.get("category") not in ("land", "garden"),
    ),
    "floor": Step(
        key="floor",
        kind="int",
        label="طبقه",
        prompt=_static("🏢 <b>طبقه</b> را وارد کنید (همکف = ۰، زیرزمین = ۱-)."),
        parse=lambda raw, _d: parse_int(raw, field="طبقه", minimum=-3, maximum=200),
        should_ask=lambda d: d.get("category") not in ("land", "garden"),
    ),
    "total_floors": Step(
        key="total_floors",
        kind="int",
        label="تعداد طبقات",
        prompt=_static("🏬 <b>تعداد کل طبقات</b> ساختمان را وارد کنید."),
        parse=lambda raw, _d: parse_int(raw, field="تعداد طبقات", minimum=1, maximum=200),
        skippable=True,
        should_ask=lambda d: d.get("category") not in ("land", "garden"),
    ),
    "year_built": Step(
        key="year_built",
        kind="year",
        label="سال ساخت",
        prompt=_static("🗓 <b>سال ساخت</b> را شمسی وارد کنید (مثلاً ۱۴۰۲)."),
        parse=lambda raw, _d: parse_year(raw),
        skippable=True,
        should_ask=lambda d: d.get("category") not in ("land", "garden"),
    ),
    "price": Step(
        key="price",
        kind="price",
        label="قیمت",
        prompt=_price_prompt,
        parse=lambda raw, d: parse_price(raw, field="ودیعه" if d.get("deal_type") == "rent" else "قیمت"),
    ),
    "rent": Step(
        key="rent",
        kind="price",
        label="اجارهٔ ماهیانه",
        prompt=_rent_prompt,
        parse=lambda raw, _d: parse_price(raw, field="اجاره"),
        should_ask=lambda d: d.get("deal_type") == "rent",
    ),
    "amenities": Step(
        key="amenities",
        kind="multi",
        label="امکانات",
        prompt=_static("✨ امکانات ملک را انتخاب کنید (می‌توانید چند مورد بزنید):"),
    ),
    "owner_name": Step(
        key="owner_name",
        kind="text",
        label="نام مالک 🔒",
        prompt=_static("👤 <b>نام مالک</b> را وارد کنید (محرمانه)."),
        parse=_text_parser(field_name="نام مالک", max_len=80, min_len=2),
        skippable=True,
    ),
    "owner_phone": Step(
        key="owner_phone",
        kind="phone",
        label="تلفن مالک 🔒",
        prompt=_static("📞 <b>شمارهٔ تماس مالک</b> را وارد کنید (محرمانه)."),
        parse=lambda raw, _d: parse_phone(raw),
        skippable=True,
    ),
    "photos": Step(
        key="photos",
        kind="photos",
        label="عکس‌ها",
        prompt=_static(
            "🖼 <b>عکس‌های ملک</b> را ارسال کنید.\n"
            f"می‌توانید تا {to_fa(settings.max_photos)} عکس بفرستید؛ "
            "بعد از پایان، دکمهٔ «پایان عکس‌ها» را بزنید."
        ),
        skippable=True,
    ),
}

CREATE_ORDER: tuple[str, ...] = (
    "deal_type",
    "category",
    "title",
    "description",
    "city",
    "region",
    "neighborhood",
    "approx_address",
    "exact_address",
    "area",
    "land_area",
    "rooms",
    "floor",
    "total_floors",
    "year_built",
    "price",
    "rent",
    "amenities",
    "owner_name",
    "owner_phone",
    "photos",
)

REQUIRED_FIELDS = ("deal_type", "category", "title", "city", "region", "area")


# --------------------------------------------------------------------------- #
# Wizard state helpers
# --------------------------------------------------------------------------- #
def _current(wiz: dict) -> Step:
    return wiz["steps"][wiz["idx"]]


def _applicable(steps: list[Step], data: dict) -> list[Step]:
    return [step for step in steps if step.should_ask is None or step.should_ask(data)]


def _next_index(steps: list[Step], index: int, data: dict, direction: int = 1) -> int:
    i = index + direction
    while 0 <= i < len(steps):
        step = steps[i]
        if step.should_ask is None or step.should_ask(data):
            return i
        i += direction
    return i


def _progress(wiz: dict) -> str:
    applicable = _applicable(wiz["steps"], wiz["data"])
    current = _current(wiz)
    try:
        position = applicable.index(current) + 1
    except ValueError:
        position = 1
    return f"مرحله {to_fa(position)} از {to_fa(len(applicable))}"


def _render_prompt(wiz: dict) -> str:
    step = _current(wiz)
    parts = [f"<b>{esc(step.label)}</b> · {_progress(wiz)}", "", step.prompt(wiz["data"])]
    if step.hint:
        parts += ["", f"<i>{step.hint}</i>"]
    if step.skippable and step.kind != "photos":
        parts += ["", "<i>برای رد کردن این مرحله دکمهٔ «رد کردن» را بزنید.</i>"]
    if step.kind == "photos" and wiz["photos"]:
        parts += ["", f"📸 {to_fa(len(wiz['photos']))} عکس ثبت شده است."]
    return "\n".join(parts)


def _markup(step: Step, wiz: dict):
    if step.kind == "choice":
        return keyboards.choice(
            step.options or [],
            per_row=2,
            extra=[[keyboards.btn("🔙 مرحله قبل", "wz:back"), keyboards.btn("✖️ انصراف", "wz:cancel")]],
        )
    if step.kind == "multi":
        return keyboards.amenities({key for key in AMENITIES if wiz["data"].get(f"has_{key}")})
    if step.kind == "photos":
        return keyboards.photos_nav()
    return keyboards.wizard_nav(skippable=step.skippable)


async def _delete_prompt(context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> None:
    prompt_id = wiz.get("prompt_id")
    if not prompt_id:
        return
    try:
        await context.bot.delete_message(wiz["chat_id"], prompt_id)
    except TelegramError:
        pass
    wiz["prompt_id"] = None


async def _show(context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> None:
    step = _current(wiz)
    await _delete_prompt(context, wiz)
    message = await context.bot.send_message(
        wiz["chat_id"],
        _render_prompt(wiz),
        parse_mode=ParseMode.HTML,
        reply_markup=_markup(step, wiz),
        link_preview_options=views.NO_PREVIEW,
    )
    wiz["prompt_id"] = message.message_id
    wiz["stage"] = "steps"


async def _show_confirm(context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> None:
    await _delete_prompt(context, wiz)
    wiz["stage"] = "confirm"
    currency = settings.currency
    message = await context.bot.send_message(
        wiz["chat_id"],
        texts.confirm_summary(wiz["data"], currency),
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.confirm_save(),
        link_preview_options=views.NO_PREVIEW,
    )
    wiz["prompt_id"] = message.message_id


def _new_wizard(
    chat_id: int,
    *,
    mode: str,
    data: dict,
    steps: list[Step],
    edit_id: int | None = None,
    single_field: str | None = None,
) -> dict:
    return {
        "chat_id": chat_id,
        "mode": mode,
        "data": data,
        "steps": steps,
        "idx": 0,
        "edit_id": edit_id,
        "single_field": single_field,
        "photos": [],
        "photo_unique": set(),
        "return_to_confirm": False,
        "prompt_id": None,
        "stage": "steps",
    }


async def _advance(context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> int:
    nxt = _next_index(wiz["steps"], wiz["idx"], wiz["data"], 1)
    if nxt >= len(wiz["steps"]) or nxt < 0:
        await _show_confirm(context, wiz)
    else:
        wiz["idx"] = nxt
        await _show(context, wiz)
    return WIZARD_STATE


# --------------------------------------------------------------------------- #
# Entry points
# --------------------------------------------------------------------------- #
@staff_required
async def begin_create(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query is not None:
        await update.callback_query.answer()
    chat_id = update.effective_chat.id
    steps = [STEPS[key] for key in CREATE_ORDER]
    context.user_data["wizard"] = _new_wizard(
        chat_id,
        mode="create",
        data={
            "has_parking": 0,
            "has_elevator": 0,
            "has_storage": 0,
            "has_balcony": 0,
            "has_furnished": 0,
            "status": "active",
        },
        steps=steps,
    )
    await _show(context, context.user_data["wizard"])
    return WIZARD_STATE


@staff_required
async def begin_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    try:
        _, raw_id, field_key = query.data.split(":", 2)
        property_id = int(raw_id)
    except (ValueError, AttributeError):
        await views.safe_answer(query)
        return ConversationHandler.END

    db = context.application.bot_data["db"]
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await views.safe_answer(query, "ملک پیدا نشد.", show_alert=True)
        return ConversationHandler.END

    if field_key == "amenities":
        step = STEPS["amenities"]
    else:
        step = STEPS.get(field_key)
    if step is None:
        await views.safe_answer(query, "این فیلد قابل ویرایش نیست.", show_alert=True)
        return ConversationHandler.END
    await views.safe_answer(query)

    data = dict(prop)
    for key in AMENITIES:
        data[f"has_{key}"] = int(bool(prop.get(f"has_{key}")))

    context.user_data["wizard"] = _new_wizard(
        query.message.chat_id,
        mode="edit",
        data=data,
        steps=[step],
        edit_id=property_id,
        single_field=field_key,
    )
    await _show(context, context.user_data["wizard"])
    return WIZARD_STATE


@staff_required
async def begin_photo_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    try:
        property_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await views.safe_answer(query)
        return ConversationHandler.END

    db = context.application.bot_data["db"]
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await views.safe_answer(query, "ملک پیدا نشد.", show_alert=True)
        return ConversationHandler.END
    await views.safe_answer(query)

    context.user_data["photo_add"] = {"property_id": property_id, "count": 0}
    await context.bot.send_message(
        query.message.chat_id,
        "🖼 عکس‌های جدید را ارسال کنید.\n"
        "هر عکس بلافاصله ذخیره می‌شود؛ در پایان دکمهٔ «پایان» را بزنید.",
        reply_markup=keyboards.kb(
            [keyboards.btn("✅ پایان", "ph:done"), keyboards.btn("✖️ انصراف", "ph:cancel")]
        ),
    )
    return PHOTO_STATE


# --------------------------------------------------------------------------- #
# Input handling
# --------------------------------------------------------------------------- #
async def _parse_step(step: Step, raw: str, data: dict) -> Any:
    if step.kind == "choice":
        value = normalize_digits(raw).strip().lower()
        keys = [key for key, _ in (step.options or [])]
        if value not in keys:
            raise ValueError("لطفاً یکی از گزینه‌های دکمه‌ها را انتخاب کنید.")
        return value
    if step.parse is None:
        raise ValueError("این مرحله را با دکمه‌ها تکمیل کنید.")
    return step.parse(raw, data)


async def _after_value(update: Update, context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> int:
    if wiz["mode"] == "edit" and wiz.get("single_field"):
        return await _commit_single(update, context, wiz)
    if wiz.get("return_to_confirm"):
        wiz["return_to_confirm"] = False
        await _show_confirm(context, wiz)
        return WIZARD_STATE
    return await _advance(context, wiz)


async def wizard_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    wiz = context.user_data.get("wizard")
    if not wiz:
        return ConversationHandler.END
    step = _current(wiz)
    if step.kind in ("choice", "multi", "photos"):
        await update.message.reply_text("لطفاً از دکمه‌های بالای همین پیام استفاده کنید.")
        return WIZARD_STATE

    raw = (update.message.text or "").strip()
    try:
        value = await _parse_step(step, raw, wiz["data"])
    except ValueError as exc:
        await update.message.reply_text(f"❌ {exc}")
        return WIZARD_STATE

    wiz["data"][step.key] = value
    return await _after_value(update, context, wiz)


async def wizard_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    wiz = context.user_data.get("wizard")
    if not wiz:
        return ConversationHandler.END
    step = _current(wiz)
    if step.kind != "photos":
        await update.message.reply_text("در این مرحله عکس لازم نیست. لطفاً پاسخ متنی بفرستید.")
        return WIZARD_STATE

    photo = update.message.photo[-1] if update.message.photo else None
    if photo is None:
        return WIZARD_STATE

    if len(wiz["photos"]) >= settings.max_photos:
        await update.message.reply_text(
            f"حداکثر {to_fa(settings.max_photos)} عکس مجاز است. دکمهٔ «پایان عکس‌ها» را بزنید."
        )
        return WIZARD_STATE

    if photo.file_unique_id in wiz["photo_unique"]:
        return WIZARD_STATE

    wiz["photo_unique"].add(photo.file_unique_id)
    wiz["photos"].append(photo.file_id)

    try:
        await update.message.set_reaction("✅")
    except TelegramError:
        pass

    if wiz.get("prompt_id"):
        try:
            await context.bot.edit_message_text(
                _render_prompt(wiz),
                chat_id=wiz["chat_id"],
                message_id=wiz["prompt_id"],
                parse_mode=ParseMode.HTML,
                reply_markup=keyboards.photos_nav(),
                link_preview_options=views.NO_PREVIEW,
            )
        except BadRequest:
            pass
    return WIZARD_STATE


async def _skip(update: Update, context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> int:
    step = _current(wiz)
    if not step.skippable:
        await update.callback_query.answer("این مرحله اجباری است.", show_alert=True)
        return WIZARD_STATE
    empty = "" if step.key == "description" else None
    wiz["data"][step.key] = empty
    return await _after_value(update, context, wiz)


async def wizard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    wiz = context.user_data.get("wizard")
    if not wiz:
        await query.answer()
        return ConversationHandler.END

    data = query.data or ""

    if data == "wz:cancel":
        await query.answer()
        context.user_data.pop("wizard", None)
        await views.send_main_menu(update, context, "✖️ ثبت ملک لغو شد.")
        return ConversationHandler.END

    if data == "wz:back":
        prev = _next_index(wiz["steps"], wiz["idx"], wiz["data"], -1)
        if prev < 0:
            await views.safe_answer(query, "این اولین مرحله است.", show_alert=True)
            return WIZARD_STATE
        await views.safe_answer(query)
        wiz["idx"] = prev
        wiz["return_to_confirm"] = False
        await _show(context, wiz)
        return WIZARD_STATE

    if data == "wz:skip":
        await query.answer()
        return await _skip(update, context, wiz)

    if data.startswith("wz:pick:"):
        await query.answer()
        step = _current(wiz)
        if step.kind != "choice":
            return WIZARD_STATE
        value = data.split(":", 2)[2]
        keys = [key for key, _ in (step.options or [])]
        if value not in keys:
            return WIZARD_STATE
        wiz["data"][step.key] = value
        return await _after_value(update, context, wiz)

    if data.startswith("wz:am:"):
        await query.answer()
        step = _current(wiz)
        if step.kind != "multi":
            return WIZARD_STATE
        key = data.split(":", 2)[2]
        if key not in AMENITIES:
            return WIZARD_STATE
        flag = f"has_{key}"
        wiz["data"][flag] = 0 if wiz["data"].get(flag) else 1
        try:
            await query.message.edit_reply_markup(
                reply_markup=keyboards.amenities(
                    {k for k in AMENITIES if wiz["data"].get(f"has_{k}")}
                )
            )
        except BadRequest:
            pass
        return WIZARD_STATE

    if data == "wz:done":
        await query.answer()
        step = _current(wiz)
        if step.kind != "photos":
            return WIZARD_STATE
        return await _advance(context, wiz)

    if data == "wz:editmenu":
        await query.answer()
        markup = keyboards.kb(
            *[
                [
                    keyboards.btn(label, f"wz:edit:{key}")
                    for key, label in keyboards.EDIT_FIELDS[index : index + 2]
                ]
                for index in range(0, len(keyboards.EDIT_FIELDS), 2)
            ],
            [keyboards.btn("🔙 بازگشت به پیش‌نمایش", "wz:preview")],
        )
        await context.bot.send_message(
            wiz["chat_id"], "کدام فیلد را ویرایش می‌کنید؟", reply_markup=markup
        )
        return WIZARD_STATE

    if data == "wz:preview":
        await query.answer()
        await _show_confirm(context, wiz)
        return WIZARD_STATE

    if data.startswith("wz:edit:"):
        key = data.split(":", 2)[2]
        index = next((i for i, step in enumerate(wiz["steps"]) if step.key == key), -1)
        if index < 0:
            await views.safe_answer(query, "این فیلد در این ثبت وجود ندارد.", show_alert=True)
            return WIZARD_STATE
        await views.safe_answer(query)
        wiz["idx"] = index
        wiz["return_to_confirm"] = True
        await _show(context, wiz)
        return WIZARD_STATE

    if data == "wz:save":
        await query.answer()
        step = _current(wiz)
        if wiz["stage"] == "confirm":
            return await _commit_create(update, context, wiz)
        if step.kind == "multi":
            if wiz["mode"] == "edit" and wiz.get("single_field"):
                return await _commit_single(update, context, wiz)
            if wiz.get("return_to_confirm"):
                wiz["return_to_confirm"] = False
                await _show_confirm(context, wiz)
                return WIZARD_STATE
            return await _advance(context, wiz)
        if wiz["mode"] == "edit" and wiz.get("single_field"):
            return await _commit_single(update, context, wiz)
        return WIZARD_STATE

    await query.answer()
    return WIZARD_STATE


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def _missing_required(data: dict) -> list[str]:
    missing: list[str] = []
    for key in REQUIRED_FIELDS:
        value = data.get(key)
        if value is None or value == "":
            missing.append(key)
    return missing


async def _commit_create(update: Update, context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> int:
    db = context.application.bot_data["db"]
    data = wiz["data"]
    missing = _missing_required(data)
    if missing:
        await context.bot.send_message(
            wiz["chat_id"],
            "❌ این فیلدها تکمیل نشده‌اند: "
            + "، ".join(texts.FIELD_LABELS.get(key, key) for key in missing),
        )
        return WIZARD_STATE

    approx = (data.get("approx_address") or "").strip()
    exact = (data.get("exact_address") or "").strip()
    if approx and exact and approx == exact:
        await context.bot.send_message(
            wiz["chat_id"],
            "❌ «آدرس حدودی» نباید با «آدرس دقیق» یکسان باشد؛ چون آدرس حدودی به مشتری "
            "نمایش داده می‌شود. دکمهٔ «ویرایش فیلد» را بزنید و آن را اصلاح کنید.",
        )
        return WIZARD_STATE

    property_id = await properties.create(db, data, update.effective_user.id)
    if wiz["photos"]:
        await media.add_photos(context.bot, db, property_id, wiz["photos"])

    prop = await properties.get(db, property_id, staff=True)
    await audit.record(
        db,
        update.effective_user.id,
        "property.create",
        target=str(property_id),
        details=prop.get("code") if prop else None,
    )

    code = prop.get("code") if prop else property_id
    await _delete_prompt(context, wiz)
    context.user_data.pop("wizard", None)

    await context.bot.send_message(
        wiz["chat_id"],
        f"✅ ملک با کد <code>{esc(code)}</code> ثبت شد.",
        parse_mode=ParseMode.HTML,
    )
    if prop:
        await views.send_staff_property(update, context, prop, delete_origin=False)

    await notify.notify_staff(
        context.bot,
        db,
        f"🏠 <b>ملک جدید ثبت شد</b>\nکد: <code>{esc(code)}</code>\n"
        f"توسط: {esc(update.effective_user.first_name or update.effective_user.id)}",
        exclude=update.effective_user.id,
    )
    return ConversationHandler.END


async def _commit_single(update: Update, context: ContextTypes.DEFAULT_TYPE, wiz: dict) -> int:
    db = context.application.bot_data["db"]
    property_id = wiz["edit_id"]
    field_key = wiz["single_field"]
    data = wiz["data"]

    if field_key == "amenities":
        fields = {f"has_{key}": int(bool(data.get(f"has_{key}"))) for key in AMENITIES}
    else:
        fields = {field_key: data.get(field_key)}

    await properties.update(db, property_id, fields)
    await audit.record(
        db,
        update.effective_user.id,
        "property.update",
        target=str(property_id),
        details=field_key,
    )

    await _delete_prompt(context, wiz)
    context.user_data.pop("wizard", None)

    prop = await properties.get(db, property_id, staff=True)
    if prop:
        await views.send_staff_property(update, context, prop, delete_origin=False)
    return ConversationHandler.END


async def photo_add_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    state = context.user_data.get("photo_add")
    if not state:
        return ConversationHandler.END
    db = context.application.bot_data["db"]
    photo = update.message.photo[-1] if update.message.photo else None
    if photo is None:
        return PHOTO_STATE

    added = await media.add_photos(context.bot, db, state["property_id"], [photo.file_id])
    if added:
        state["count"] += added
        try:
            await update.message.set_reaction("✅")
        except TelegramError:
            pass
    return PHOTO_STATE


async def photo_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    state = context.user_data.pop("photo_add", None)
    if not state:
        return ConversationHandler.END

    if query.data == "ph:cancel":
        await views.send_main_menu(update, context, "✖️ افزودن عکس لغو شد.")
        return ConversationHandler.END

    db = context.application.bot_data["db"]
    prop = await properties.get(db, state["property_id"], staff=True)
    await context.bot.send_message(
        query.message.chat_id,
        f"✅ {to_fa(state['count'])} عکس ذخیره شد.",
    )
    if prop:
        await views.send_staff_property(update, context, prop, delete_origin=False)
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("wizard", None)
    context.user_data.pop("photo_add", None)
    await views.send_main_menu(update, context, "✖️ عملیات لغو شد.")
    return ConversationHandler.END


def build_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("add", begin_create),
            CallbackQueryHandler(begin_create, pattern=r"^ad:add$"),
            CallbackQueryHandler(begin_edit, pattern=r"^ed:\d+:[a-z_]+$"),
            CallbackQueryHandler(begin_photo_add, pattern=r"^imgadd:\d+$"),
        ],
        states={
            WIZARD_STATE: [
                CallbackQueryHandler(wizard_callback, pattern=r"^wz:"),
                MessageHandler(filters.PHOTO, wizard_photo),
                MessageHandler(filters.TEXT & ~filters.COMMAND, wizard_text),
            ],
            PHOTO_STATE: [
                CallbackQueryHandler(photo_callback, pattern=r"^ph:"),
                MessageHandler(filters.PHOTO, photo_add_message),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
            CommandHandler("start", cancel),
            CallbackQueryHandler(cancel, pattern=r"^wz:cancel$"),
            CallbackQueryHandler(cancel, pattern=r"^menu:home$"),
        ],
        allow_reentry=True,
        name="property_wizard",
    )
