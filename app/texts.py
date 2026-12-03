"""Persian copy and card renderers."""

from __future__ import annotations

from .constants import (
    AMENITIES,
    CATEGORIES,
    CATEGORY_ICONS,
    DEAL_ICONS,
    DEAL_TYPES,
    LEAD_STATUSES,
    LEAD_TYPES,
    STATUS_ICONS,
    STATUSES,
)
from .utils import (
    amenities_list,
    esc,
    fa_number,
    format_area,
    format_deal_price,
    format_price,
    jalali_date,
    jalali_datetime,
    public_location,
    relative_time,
    to_fa,
    truncate,
    yes_no,
)

FIELD_LABELS: dict[str, str] = {
    "deal_type": "نوع معامله",
    "category": "دسته",
    "title": "عنوان",
    "description": "توضیحات",
    "price": "قیمت / ودیعه",
    "rent": "اجاره ماهیانه",
    "area": "متراژ",
    "land_area": "متراژ زمین",
    "rooms": "تعداد اتاق",
    "floor": "طبقه",
    "total_floors": "تعداد طبقات",
    "year_built": "سال ساخت",
    "city": "شهر",
    "region": "منطقه",
    "neighborhood": "محله",
    "approx_address": "آدرس حدودی",
    "exact_address": "آدرس دقیق",
    "owner_name": "نام مالک",
    "owner_phone": "تلفن مالک",
}


def welcome(name: str, agency: str, staff: bool = False) -> str:
    hello = f"سلام {esc(name)} 👋" if name else "سلام 👋"
    extra = "\n\n🛠 شما به پنل مدیریت دسترسی دارید." if staff else ""
    return (
        f"{hello}\n\n"
        f"به <b>{esc(agency)}</b> خوش آمدید.\n"
        "اینجا می‌توانید ملک‌های فروش، اجاره و پیش‌فروش را ببینید، "
        "ذخیره کنید و درخواست بازدید یا مشاوره ثبت کنید."
        f"{extra}\n\n"
        "از منوی زیر انتخاب کنید 👇"
    )


def about(agency: str, support: str, bot_name: str) -> str:
    support_line = f"📞 پشتیبانی: @{esc(support)}" if support else "📞 پشتیبانی: از طریق همین ربات"
    return (
        f"ℹ️ <b>درباره {esc(agency)}</b>\n\n"
        f"{esc(bot_name)} دستیار هوشمند جستجوی ملک است.\n"
        "• مشاهدهٔ ملک‌ها با موقعیت حدودی\n"
        "• ذخیرهٔ علاقه‌مندی‌ها\n"
        "• ثبت درخواست بازدید و مشاوره\n"
        "• پیگیری توسط مشاور\n\n"
        f"{support_line}\n\n"
        "🔒 حریم خصوصی: آدرس دقیق و اطلاعات تماس مالک هرگز به‌صورت عمومی "
        "نمایش داده نمی‌شود و تنها پس از هماهنگی با مشاور در اختیار شما قرار می‌گیرد."
    )


def help_text(is_staff: bool) -> str:
    lines = [
        "📚 <b>راهنما</b>",
        "",
        "/start — منوی اصلی",
        "/search — جستجوی پیشرفته",
        "/favorites — علاقه‌مندی‌ها",
        "/contact — درخواست مشاوره",
        "/cancel — لغو عملیات جاری",
    ]
    if is_staff:
        lines += [
            "",
            "<b>مدیران:</b>",
            "/admin — پنل مدیریت",
            "/add — ثبت ملک جدید",
            "/leads — درخواست‌ها",
            "/stats — آمار",
        ]
    lines += ["", "برای شروع /start را بزنید."]
    return "\n".join(lines)


def maintenance() -> str:
    return "🛠 ربات موقتاً در حال به‌روزرسانی است. لطفاً چند دقیقه بعد تلاش کنید."


def property_public_card(prop: dict, currency: str = "تومان") -> str:
    deal = DEAL_TYPES.get(prop.get("deal_type"), "—")
    category = CATEGORIES.get(prop.get("category"), "—")
    icon = CATEGORY_ICONS.get(prop.get("category"), "🏠")

    lines = [
        f"{icon} <b>{esc(prop.get('title'))}</b>",
        f"<code>{esc(prop.get('code'))}</code>",
        "",
        f"🏷 نوع: {deal} · {category}",
        f"📍 موقعیت: <b>{esc(public_location(prop))}</b> <i>(آدرس حدودی)</i>",
        f"📐 متراژ: {format_area(prop.get('area'))}",
    ]
    if prop.get("land_area"):
        lines.append(f"🌱 متراژ زمین: {format_area(prop.get('land_area'))}")
    if prop.get("rooms") is not None:
        lines.append(f"🛏 اتاق: {to_fa(prop.get('rooms'))}")
    if prop.get("floor") is not None:
        floor = "همکف" if prop.get("floor") == 0 else to_fa(prop.get("floor"))
        if prop.get("total_floors"):
            floor = f"{floor} از {to_fa(prop.get('total_floors'))}"
        lines.append(f"🏢 طبقه: {floor}")
    if prop.get("year_built"):
        lines.append(f"🗓 سال ساخت: {to_fa(prop.get('year_built'))}")
    lines.append(f"✨ امکانات: {amenities_list(prop)}")
    lines.append(f"💰 قیمت: <b>{format_deal_price(prop, currency)}</b>")

    if prop.get("status") == "reserved":
        lines += ["", "🟡 این ملک فعلاً رزرو شده است."]

    description = (prop.get("description") or "").strip()
    if description:
        lines += ["", f"📝 {esc(truncate(description, 700))}"]

    lines += [
        "",
        "🔒 آدرس دقیق و شمارهٔ مالک پس از هماهنگی با مشاور اعلام می‌شود.",
        f"👁 {fa_number(prop.get('views'))} بازدید · {jalali_date(prop.get('created_at'))}",
    ]
    return "\n".join(lines)


def property_staff_card(prop: dict, images_count: int = 0, currency: str = "تومان") -> str:
    status = prop.get("status", "active")
    lines = [
        f"{CATEGORY_ICONS.get(prop.get('category'), '🏠')} <b>{esc(prop.get('title'))}</b>",
        f"<code>{esc(prop.get('code'))}</code> · شناسه <code>{prop.get('id')}</code>",
        "",
        f"وضعیت: {STATUS_ICONS.get(status, '')} {STATUSES.get(status, status)}"
        + (" · ⭐ ویژه" if prop.get("is_featured") else ""),
        f"نوع: {DEAL_TYPES.get(prop.get('deal_type'), '—')} · {CATEGORIES.get(prop.get('category'), '—')}",
        f"📍 موقعیت عمومی: {esc(public_location(prop))}",
        f"🔒 آدرس دقیق: {esc(prop.get('exact_address') or '—')}",
        f"🏘 محله: {esc(prop.get('neighborhood') or '—')}",
        f"📐 متراژ: {format_area(prop.get('area'))}"
        + (f" · زمین {format_area(prop.get('land_area'))}" if prop.get("land_area") else ""),
        f"🛏 اتاق: {to_fa(prop.get('rooms')) if prop.get('rooms') is not None else '—'}"
        f" · 🏢 طبقه: {to_fa(prop.get('floor')) if prop.get('floor') is not None else '—'}"
        + (f" از {to_fa(prop.get('total_floors'))}" if prop.get("total_floors") else ""),
        f"🗓 سال ساخت: {to_fa(prop.get('year_built')) if prop.get('year_built') else '—'}",
        f"✨ {amenities_list(prop)}",
        f"💰 {format_deal_price(prop, currency)}",
        "",
        "🔐 <b>اطلاعات محرمانه</b>",
        f"👤 مالک: {esc(prop.get('owner_name') or '—')}",
        f"📞 تلفن: <code>{esc(prop.get('owner_phone') or '—')}</code>",
        f"👁 بازدید: {fa_number(prop.get('views'))} · 🖼 عکس: {to_fa(images_count)}",
        f"🗓 ثبت: {jalali_datetime(prop.get('created_at'))} · به‌روزرسانی: {relative_time(prop.get('updated_at'))}",
    ]
    description = (prop.get("description") or "").strip()
    if description:
        lines += ["", f"📝 {esc(truncate(description, 600))}"]
    return "\n".join(lines)


def lead_card_text(lead: dict) -> str:
    status = lead.get("status", "new")
    lines = [
        f"📩 <b>درخواست #{to_fa(lead.get('id'))}</b>",
        f"نوع: {LEAD_TYPES.get(lead.get('lead_type'), lead.get('lead_type'))}",
        f"وضعیت: {LEAD_STATUSES.get(status, status)}",
        "",
    ]
    if lead.get("name"):
        lines.append(f"👤 نام: {esc(lead['name'])}")
    if lead.get("phone"):
        lines.append(f"📞 تلفن: <code>{esc(lead['phone'])}</code>")
    if lead.get("username"):
        lines.append(f"💬 یوزرنیم: @{esc(lead['username'])}")
    if lead.get("customer_user_id"):
        lines.append(f"🆔 آیدی تلگرام: <code>{lead['customer_user_id']}</code>")
    if lead.get("property_code"):
        lines.append(f"🏠 ملک: {esc(lead['property_code'])} — {esc(lead.get('property_title') or '')}")
    if lead.get("message"):
        lines += ["", f"📝 پیام: {esc(lead['message'])}"]
    if lead.get("note"):
        lines += ["", f"🗒 یادداشت: {esc(lead['note'])}"]
    lines += ["", f"🗓 {jalali_datetime(lead.get('created_at'))}"]
    return "\n".join(lines)


def lead_short(lead: dict) -> str:
    status = lead.get("status", "new")
    name = esc(lead.get("name") or lead.get("username") or "مشتری")
    phone = esc(lead.get("phone") or "—")
    prop = esc(lead.get("property_code") or "—")
    return (
        f"#{to_fa(lead.get('id'))} · {LEAD_TYPES.get(lead.get('lead_type'), '')} · "
        f"{LEAD_STATUSES.get(status, status)}\n"
        f"{name} — {phone} — ملک {prop} — {relative_time(lead.get('created_at'))}"
    )


def stats_text(data: dict, currency: str = "تومان") -> str:
    deals = data.get("deals", {})
    deal_line = " · ".join(
        f"{DEAL_TYPES.get(key, key)} {to_fa(value)}" for key, value in deals.items()
    ) or "—"
    top = data.get("top_viewed") or []
    top_lines = "\n".join(
        f"  {to_fa(index)}. {esc(item['code'])} — {esc(truncate(item['title'], 30))} ({fa_number(item['views'])})"
        for index, item in enumerate(top, start=1)
    )
    return (
        "📊 <b>آمار ربات</b>\n\n"
        f"🏠 کل املاک: <b>{fa_number(data.get('properties_total'))}</b>\n"
        f"🟢 فعال: {fa_number(data.get('active'))} · 🟡 رزرو: {fa_number(data.get('reserved'))}\n"
        f"🔴 فروخته: {fa_number(data.get('sold'))} · 🔵 اجاره‌داده: {fa_number(data.get('rented'))}\n"
        f"🗂 آرشیو: {fa_number(data.get('archived'))}\n"
        f"🏷 {deal_line}\n\n"
        f"👁 مجموع بازدید: {fa_number(data.get('views'))}\n"
        f"📩 درخواست‌ها: {fa_number(data.get('leads_total'))} "
        f"(🆕 {fa_number(data.get('leads_new'))})\n"
        f"👥 کاربران: {fa_number(data.get('users_total'))}\n"
        f"🆕 ۷ روز اخیر: {fa_number(data.get('new_week'))}\n"
        + (f"\n🔥 <b>پربازدیدترین‌ها</b>\n{top_lines}" if top_lines else "")
    )


def confirm_summary(data: dict, currency: str = "تومان") -> str:
    deal = DEAL_TYPES.get(data.get("deal_type"), "—")
    category = CATEGORIES.get(data.get("category"), "—")
    lines = [
        "🧾 <b>پیش‌نمایش ملک</b>",
        "",
        f"🏷 {deal} · {category}",
        f"📝 {esc(data.get('title') or '—')}",
        f"📍 {esc(data.get('city') or '—')}، {esc(data.get('region') or '—')}",
    ]
    if data.get("neighborhood"):
        lines.append(f"🏘 محله: {esc(data['neighborhood'])}")
    if data.get("approx_address"):
        lines.append(f"🗺 آدرس حدودی: {esc(data['approx_address'])}")
    if data.get("exact_address"):
        lines.append(f"🔒 آدرس دقیق: {esc(data['exact_address'])}")
    lines.append(f"📐 متراژ: {format_area(data.get('area'))}")
    if data.get("land_area"):
        lines.append(f"🌱 زمین: {format_area(data['land_area'])}")
    if data.get("rooms") is not None:
        lines.append(f"🛏 اتاق: {to_fa(data['rooms'])}")
    if data.get("floor") is not None:
        lines.append(f"🏢 طبقه: {to_fa(data['floor'])}")
    if data.get("year_built"):
        lines.append(f"🗓 سال ساخت: {to_fa(data['year_built'])}")
    lines.append(f"✨ امکانات: {amenities_list(data)}")
    lines.append(f"💰 قیمت: <b>{format_deal_price(data, currency)}</b>")
    lines.append(
        f"👤 مالک: {esc(data.get('owner_name') or '—')} — "
        f"<code>{esc(data.get('owner_phone') or '—')}</code>"
    )
    if data.get("description"):
        lines.append(f"\n📝 {esc(truncate(data['description'], 300))}")
    lines.append("\nثبت شود؟")
    return "\n".join(lines)


def property_row(prop: dict, currency: str = "تومان") -> str:
    icon = CATEGORY_ICONS.get(prop.get("category"), "🏠")
    deal = DEAL_TYPES.get(prop.get("deal_type"), "")
    location = public_location(prop)
    return (
        f"{icon} <b>{esc(truncate(prop.get('title', ''), 45))}</b> · <code>{esc(prop.get('code'))}</code>\n"
        f"   {deal} · {format_area(prop.get('area'))} · {esc(location)}\n"
        f"   💰 {format_deal_price(prop, currency)}"
    )
