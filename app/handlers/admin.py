from __future__ import annotations

import csv
import io
import logging
from datetime import datetime

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from .. import keyboards, texts, views
from ..config import settings
from ..constants import (
    AMENITIES,
    CATEGORIES,
    CATEGORY_ICONS,
    DEAL_TYPES,
    STATUS_ICONS,
    STATUSES,
)
from ..security import staff_required
from ..services import audit, media, properties, stats
from ..utils import TEHRAN_TZ, esc, fa_number, to_fa, truncate

log = logging.getLogger(__name__)


@staff_required
async def panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await views.safe_answer(query)
    db = context.application.bot_data["db"]
    from ..services import users

    is_owner = await users.is_owner(db, update.effective_user.id)
    await views.send_text(
        update,
        context,
        "🛠 <b>پنل مدیریت</b>\n\n"
        "از این‌جا املاک را ثبت و مدیریت می‌کنید و درخواست‌های مشتریان را می‌بینید.",
        keyboards.admin_panel(is_owner),
        edit=query is not None,
    )


@staff_required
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
            [keyboards.btn("🔄 به‌روزرسانی", "ad:stats"), keyboards.btn("🔙 پنل", "menu:staff")]
        ),
        edit=query is not None,
    )


# --------------------------------------------------------------------------- #
# Property list
# --------------------------------------------------------------------------- #
STATUS_FILTERS = {
    "any": "همه (به‌جز آرشیو)",
    "all": "همه وضعیت‌ها",
    "active": "فعال",
    "reserved": "رزرو",
    "sold": "فروخته",
    "rented": "اجاره‌داده",
    "archived": "آرشیو",
}


async def _render_list(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    status: str,
    page: int,
    *,
    edit: bool = True,
) -> None:
    db = context.application.bot_data["db"]
    data = await properties.search(
        db,
        {"status": status if status in STATUS_FILTERS else "any", "sort": "new"},
        page=page,
        per_page=settings.page_size,
        staff=True,
    )
    header = (
        f"🏠 <b>لیست املاک</b> — {STATUS_FILTERS.get(status, status)}\n"
        f"<i>{fa_number(data['total'])} ملک</i>"
    )
    if not data["items"]:
        await views.send_text(
            update,
            context,
            header + "\n\nملکی در این وضعیت وجود ندارد.",
            keyboards.kb(
                [
                    keyboards.btn("➕ ثبت ملک", "ad:add"),
                    keyboards.btn("🔙 پنل", "menu:staff"),
                ]
            ),
            edit=edit,
        )
        return

    rows: list[list] = []
    for prop in data["items"]:
        icon = CATEGORY_ICONS.get(prop.get("category"), "🏠")
        status_icon = STATUS_ICONS.get(prop.get("status"), "")
        label = f"{icon} {prop['code']} · {truncate(prop['title'], 22)} · {status_icon}"
        rows.append([keyboards.btn(label, f"ap:{prop['id']}")])
    if data["pages"] > 1:
        rows.append(keyboards.pagination(f"alp:{status}", data["page"], data["pages"]))
    rows.append(
        [
            keyboards.btn("➕ ثبت ملک", "ad:add"),
            keyboards.btn("🔙 پنل", "menu:staff"),
        ]
    )
    rows.append(
        [
            keyboards.btn("🟢 فعال", "al:active:0"),
            keyboards.btn("🟡 رزرو", "al:reserved:0"),
            keyboards.btn("🔴 فروخته", "al:sold:0"),
        ]
    )
    rows.append(
        [
            keyboards.btn("🗂 آرشیو", "al:archived:0"),
            keyboards.btn("📋 همه", "al:all:0"),
        ]
    )
    await views.send_text(update, context, header, keyboards.kb(*rows), edit=edit)


@staff_required
async def property_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    parts = (query.data or "").split(":")
    if len(parts) == 3:
        _, status, raw_page = parts
    else:
        status, raw_page = "any", "0"
    try:
        page = int(raw_page)
    except ValueError:
        page = 0
    await _render_list(update, context, status, page)


@staff_required
async def list_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    parts = (query.data or "").split(":")
    if len(parts) != 3:
        return
    _, status, raw_page = parts
    try:
        page = int(raw_page)
    except ValueError:
        page = 0
    await _render_list(update, context, status, page)


@staff_required
async def property_card(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        property_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await views.safe_answer(query)
        return
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await views.safe_answer(query, "ملک پیدا نشد.", show_alert=True)
        return
    await views.safe_answer(query)
    await views.send_staff_property(update, context, prop, delete_origin=True)


@staff_required
async def edit_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    try:
        property_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await views.safe_answer(query)
        return
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await views.safe_answer(query, "ملک پیدا نشد.", show_alert=True)
        return
    await views.safe_answer(query)
    await views.send_text(
        update,
        context,
        f"✏️ <b>ویرایش ملک {esc(prop['code'])}</b>\n\n"
        "کدام فیلد را می‌خواهید تغییر دهید؟",
        keyboards.edit_fields(property_id),
        edit=True,
    )


# --------------------------------------------------------------------------- #
# Status / featured / delete
# --------------------------------------------------------------------------- #
@staff_required
async def status_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    property_id = int((query.data or "").split(":", 1)[1])
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await query.answer("ملک پیدا نشد.", show_alert=True)
        return
    await query.answer()
    await views.send_text(
        update,
        context,
        f"📌 وضعیت جدید ملک <code>{esc(prop['code'])}</code> را انتخاب کنید:",
        keyboards.status_picker(property_id),
        edit=True,
    )


@staff_required
async def set_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    parts = (query.data or "").split(":")
    if len(parts) != 3:
        await query.answer()
        return
    _, raw_id, status = parts
    try:
        property_id = int(raw_id)
    except ValueError:
        await query.answer()
        return
    if status not in STATUSES:
        await query.answer("وضعیت نامعتبر است.", show_alert=True)
        return
    await properties.set_status(db, property_id, status)
    await audit.record(
        db, update.effective_user.id, "property.status", target=str(property_id), details=status
    )
    await query.answer(f"وضعیت به «{STATUSES[status]}» تغییر کرد.")
    prop = await properties.get(db, property_id, staff=True)
    if prop:
        await views.send_staff_property(update, context, prop, delete_origin=True)


@staff_required
async def toggle_featured(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    property_id = int((query.data or "").split(":", 1)[1])
    value = await properties.toggle_featured(db, property_id)
    await audit.record(
        db, update.effective_user.id, "property.featured", target=str(property_id), details=str(value)
    )
    await query.answer("⭐ ویژه شد." if value else "از حالت ویژه خارج شد.")
    prop = await properties.get(db, property_id, staff=True)
    if prop:
        await views.send_staff_property(update, context, prop, delete_origin=True)


@staff_required
async def delete_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    property_id = int((query.data or "").split(":", 1)[1])
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await query.answer("ملک پیدا نشد.", show_alert=True)
        return
    await query.answer()
    await views.send_text(
        update,
        context,
        f"⚠️ حذف ملک <code>{esc(prop['code'])}</code> — <b>{esc(prop['title'])}</b>\n\n"
        "این عمل قابل بازگشت نیست و عکس‌ها هم حذف می‌شوند. مطمئن هستید؟",
        keyboards.confirm_delete(property_id),
        edit=True,
    )


@staff_required
async def delete_yes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    property_id = int((query.data or "").split(":", 1)[1])
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await query.answer("ملک پیدا نشد.", show_alert=True)
        return
    code = prop["code"]
    await media.delete_all_for_property(db, property_id)
    await properties.delete(db, property_id)
    await audit.record(db, update.effective_user.id, "property.delete", target=str(property_id), details=code)
    await query.answer("حذف شد.")
    await views.send_text(
        update,
        context,
        f"🗑 ملک <code>{esc(code)}</code> حذف شد.",
        keyboards.kb(
            [keyboards.btn("🏠 لیست املاک", "al:any:0"), keyboards.btn("🔙 پنل", "menu:staff")]
        ),
        edit=True,
    )


# --------------------------------------------------------------------------- #
# Images
# --------------------------------------------------------------------------- #
async def _render_images(update: Update, context: ContextTypes.DEFAULT_TYPE, property_id: int, *, edit: bool) -> None:
    db = context.application.bot_data["db"]
    prop = await properties.get(db, property_id, staff=True)
    if prop is None:
        await views.send_text(
            update, context, "ملک پیدا نشد.", keyboards.back_home(), edit=edit
        )
        return
    images = await media.get_images(db, property_id)
    rows: list[list] = [
        [
            keyboards.btn("➕ افزودن عکس", f"imgadd:{property_id}"),
            keyboards.btn("🗑 حذف همه", f"imgdelall:{property_id}"),
        ]
    ]
    for index, image in enumerate(images[:12], start=1):
        rows.append([keyboards.btn(f"🗑 حذف عکس {to_fa(index)}", f"imgdel:{image['id']}:{property_id}")])
    rows.append([keyboards.btn("🔙 بازگشت به ملک", f"ap:{property_id}")])
    text = (
        f"🖼 <b>عکس‌های ملک {esc(prop['code'])}</b>\n\n"
        f"{to_fa(len(images))} عکس ثبت شده است."
    )
    await views.send_text(update, context, text, keyboards.kb(*rows), edit=edit)


@staff_required
async def images_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    property_id = int((query.data or "").split(":", 1)[1])
    images = await media.get_images(db, property_id)
    await query.answer()
    if images:
        await views.send_album(context.bot, query.message.chat_id, images)
    await _render_images(update, context, property_id, edit=True)


@staff_required
async def image_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    parts = (query.data or "").split(":")
    if len(parts) != 3:
        await query.answer()
        return
    _, raw_image, raw_prop = parts
    try:
        image_id, property_id = int(raw_image), int(raw_prop)
    except ValueError:
        await query.answer()
        return
    await media.delete_image(db, image_id)
    await audit.record(
        db, update.effective_user.id, "property.image_delete", target=str(property_id), details=str(image_id)
    )
    await query.answer("عکس حذف شد.")
    await _render_images(update, context, property_id, edit=True)


@staff_required
async def images_delete_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    property_id = int((query.data or "").split(":", 1)[1])
    await media.delete_all_for_property(db, property_id)
    await audit.record(
        db, update.effective_user.id, "property.images_clear", target=str(property_id)
    )
    await query.answer("همهٔ عکس‌ها حذف شد.")
    await _render_images(update, context, property_id, edit=True)


# --------------------------------------------------------------------------- #
# CSV export
# --------------------------------------------------------------------------- #
CSV_COLUMNS = [
    ("id", "شناسه"),
    ("code", "کد"),
    ("deal_type", "نوع معامله"),
    ("category", "دسته"),
    ("title", "عنوان"),
    ("description", "توضیحات"),
    ("price", "قیمت/ودیعه"),
    ("rent", "اجاره"),
    ("area", "متراژ"),
    ("land_area", "متراژ زمین"),
    ("rooms", "اتاق"),
    ("floor", "طبقه"),
    ("total_floors", "تعداد طبقات"),
    ("year_built", "سال ساخت"),
    ("city", "شهر"),
    ("region", "منطقه"),
    ("neighborhood", "محله"),
    ("approx_address", "آدرس حدودی"),
    ("exact_address", "آدرس دقیق"),
    ("owner_name", "نام مالک"),
    ("owner_phone", "تلفن مالک"),
    ("status", "وضعیت"),
    ("is_featured", "ویژه"),
    ("views", "بازدید"),
    ("created_at", "تاریخ ثبت"),
]


def _csv_safe(value: object) -> str:
    """Neutralise spreadsheet formula injection without mangling normal text."""
    text = "" if value is None else str(value)
    if text[:1] in {"=", "+", "-", "@"}:
        return "'" + text
    return text


@staff_required
async def export_csv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = context.application.bot_data["db"]
    query = update.callback_query
    await views.safe_answer(query, "در حال ساخت فایل…")
    rows = await properties.export_rows(db)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([label for _, label in CSV_COLUMNS])
    for row in rows:
        values = []
        for key, _ in CSV_COLUMNS:
            value = row.get(key)
            if key in ("deal_type",):
                value = DEAL_TYPES.get(value, value)
            elif key == "category":
                value = CATEGORIES.get(value, value)
            elif key == "status":
                value = STATUSES.get(value, value)
            elif key == "is_featured":
                value = "بله" if value else "خیر"
            values.append(_csv_safe(value))
        writer.writerow(values)

    payload = ("\ufeff" + buffer.getvalue()).encode("utf-8")
    stamp = datetime.now(TEHRAN_TZ).strftime("%Y%m%d-%H%M")
    await context.bot.send_document(
        query.message.chat_id,
        document=payload,
        filename=f"properties-{stamp}.csv",
        caption=f"📤 خروجی املاک — {fa_number(len(rows))} ردیف\nشامل اطلاعات محرمانه؛ با احتیاط نگهداری کنید.",
    )
    await audit.record(db, update.effective_user.id, "export.properties", details=str(len(rows)))
