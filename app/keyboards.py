"""Inline keyboards.  Callback data stays ASCII and under 64 bytes."""

from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from .constants import AMENITIES, CATEGORIES, CITIES, DEAL_TYPES, SORTS, STATUSES

Btn = InlineKeyboardButton


def btn(text: str, data: str) -> Btn:
    return Btn(text, callback_data=data)


def kb(*rows: list[Btn]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(list(rows))


# --------------------------------------------------------------------------- #
# Main menu
# --------------------------------------------------------------------------- #
def main_menu(is_staff: bool = False, is_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [btn("🏠 جستجوی ملک", "menu:browse"), btn("🔎 جستجوی پیشرفته", "menu:search")],
        [btn("❤️ علاقه‌مندی‌ها", "menu:favs"), btn("🧮 ماشین‌حساب", "menu:calc")],
        [btn("📞 درخواست مشاوره", "menu:consult"), btn("📝 ثبت درخواست ملک", "menu:request")],
        [btn("ℹ️ درباره ما", "menu:about"), btn("👤 حساب من", "menu:my")],
    ]
    if is_staff:
        rows.append([btn("🛠 پنل مدیریت", "menu:staff")])
    if is_owner:
        rows.append([btn("👑 پنل سازنده", "menu:owner")])
    return kb(*rows)


def back_home() -> InlineKeyboardMarkup:
    return kb([btn("🏠 منوی اصلی", "menu:home")])


def back_list() -> InlineKeyboardMarkup:
    return kb([btn("🔙 بازگشت به نتایج", "back:list"), btn("🏠 منوی اصلی", "menu:home")])


def cancel_row(target: str = "menu:home", label: str = "✖️ انصراف") -> list[Btn]:
    return [btn(label, target)]


# --------------------------------------------------------------------------- #
# Browse / categories
# --------------------------------------------------------------------------- #
def deal_types(prefix: str = "browse") -> InlineKeyboardMarkup:
    rows = [[btn(label, f"{prefix}:{key}")] for key, label in DEAL_TYPES.items()]
    rows.append([btn("🏠 منوی اصلی", "menu:home")])
    return kb(*rows)


def categories(deal: str, prefix: str = "bcat") -> InlineKeyboardMarkup:
    items = list(CATEGORIES.items())
    rows: list[list[Btn]] = []
    for index in range(0, len(items), 2):
        row = [btn(label, f"{prefix}:{deal}:{key}") for key, label in items[index : index + 2]]
        rows.append(row)
    rows.append([btn("🔙 بازگشت", "menu:browse"), btn("🏠 منوی اصلی", "menu:home")])
    return kb(*rows)


def property_public(property_id: int, is_fav: bool, has_similar: bool = True) -> InlineKeyboardMarkup:
    fav_label = "💔 حذف از علاقه‌مندی" if is_fav else "❤️ ذخیره ملک"
    fav_action = f"unfav:{property_id}" if is_fav else f"fav:{property_id}"
    rows = [
        [btn(fav_label, fav_action), btn("📅 درخواست بازدید", f"lead:{property_id}")],
        [btn("📞 تماس با مشاور", f"lead:{property_id}")],
        [btn("🔗 اشتراک‌گذاری", f"share:{property_id}")],
    ]
    if has_similar:
        rows.append([btn("🏡 ملک‌های مشابه", f"sim:{property_id}")])
    rows.append([btn("🔙 بازگشت", "back:list"), btn("🏠 منوی اصلی", "menu:home")])
    return kb(*rows)


def property_staff(property_id: int, is_featured: bool) -> InlineKeyboardMarkup:
    return kb(
        [btn("✏️ ویرایش", f"edm:{property_id}"), btn("🖼 عکس‌ها", f"imgs:{property_id}")],
        [btn("📌 وضعیت", f"apst:{property_id}"), btn("⭐ ویژه" if not is_featured else "☆ عادی", f"ft:{property_id}")],
        [btn("👁 پیش‌نمایش عمومی", f"pv:{property_id}"), btn("🔗 لینک", f"share:{property_id}")],
        [btn("🗑 حذف ملک", f"del:{property_id}"), btn("🔙 لیست", "ad:list")],
    )


def status_picker(property_id: int) -> InlineKeyboardMarkup:
    rows = [[btn(label, f"st:{property_id}:{key}")] for key, label in STATUSES.items()]
    rows.append([btn("🔙 بازگشت", f"ap:{property_id}")])
    return kb(*rows)


EDIT_FIELDS: list[tuple[str, str]] = [
    ("title", "عنوان"),
    ("deal_type", "نوع معامله"),
    ("category", "دسته"),
    ("price", "قیمت / ودیعه"),
    ("rent", "اجاره ماهیانه"),
    ("area", "متراژ"),
    ("rooms", "اتاق"),
    ("floor", "طبقه"),
    ("total_floors", "تعداد طبقات"),
    ("year_built", "سال ساخت"),
    ("city", "شهر"),
    ("region", "منطقه"),
    ("neighborhood", "محله"),
    ("approx_address", "آدرس حدودی"),
    ("exact_address", "آدرس دقیق 🔒"),
    ("owner_name", "نام مالک 🔒"),
    ("owner_phone", "تلفن مالک 🔒"),
    ("description", "توضیحات"),
    ("amenities", "امکانات"),
]


def edit_fields(property_id: int) -> InlineKeyboardMarkup:
    rows: list[list[Btn]] = []
    for index in range(0, len(EDIT_FIELDS), 2):
        row = [
            btn(label, f"ed:{property_id}:{key}")
            for key, label in EDIT_FIELDS[index : index + 2]
        ]
        rows.append(row)
    rows.append([btn("🔙 بازگشت", f"ap:{property_id}")])
    return kb(*rows)


def confirm_delete(property_id: int) -> InlineKeyboardMarkup:
    return kb(
        [btn("🗑 بله، حذف کن", f"delyes:{property_id}"), btn("✖️ انصراف", f"ap:{property_id}")]
    )


# --------------------------------------------------------------------------- #
# Wizard
# --------------------------------------------------------------------------- #
def wizard_nav(
    *,
    skippable: bool = False,
    show_back: bool = True,
    show_cancel: bool = True,
) -> InlineKeyboardMarkup:
    rows: list[list[Btn]] = []
    if skippable:
        rows.append([btn("⏭ رد کردن", "wz:skip")])
    nav = []
    if show_back:
        nav.append(btn("🔙 مرحله قبل", "wz:back"))
    if show_cancel:
        nav.append(btn("✖️ انصراف", "wz:cancel"))
    if nav:
        rows.append(nav)
    return kb(*rows)


def choice(options: list[tuple[str, str]], *, per_row: int = 2, extra: list[list[Btn]] | None = None) -> InlineKeyboardMarkup:
    rows: list[list[Btn]] = []
    for index in range(0, len(options), per_row):
        rows.append([btn(label, f"wz:pick:{key}") for key, label in options[index : index + per_row]])
    if extra:
        rows.extend(extra)
    return kb(*rows)


def amenities(selected: set[str]) -> InlineKeyboardMarkup:
    rows: list[list[Btn]] = []
    items = list(AMENITIES.items())
    for index in range(0, len(items), 2):
        row = []
        for key, label in items[index : index + 2]:
            mark = "✅ " if key in selected else "▫️ "
            row.append(btn(mark + label, f"wz:am:{key}"))
        rows.append(row)
    rows.append([btn("💾 ذخیره امکانات", "wz:save")])
    return kb(*rows)


def photos_nav() -> InlineKeyboardMarkup:
    return kb(
        [btn("✅ پایان عکس‌ها", "wz:done")],
        [btn("🔙 مرحله قبل", "wz:back"), btn("✖️ انصراف", "wz:cancel")],
    )


def confirm_save() -> InlineKeyboardMarkup:
    return kb(
        [btn("✅ ثبت نهایی ملک", "wz:save")],
        [btn("✏️ ویرایش فیلد", "wz:editmenu"), btn("✖️ انصراف", "wz:cancel")],
    )


# --------------------------------------------------------------------------- #
# Admin panel
# --------------------------------------------------------------------------- #
def admin_panel(is_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [btn("➕ ثبت ملک جدید", "ad:add"), btn("🏠 لیست املاک", "ad:list")],
        [btn("📩 درخواست‌ها", "ad:leads"), btn("📊 آمار", "ad:stats")],
        [btn("🔎 جستجو", "menu:search"), btn("📤 خروجی CSV", "ad:export")],
    ]
    if is_owner:
        rows.append([btn("👑 پنل سازنده", "ow:panel")])
    rows.append([btn("🏠 منوی اصلی", "menu:home")])
    return kb(*rows)


def property_list_filters() -> InlineKeyboardMarkup:
    rows = [[btn("همه", "al:all:0"), btn("فعال", "al:active:0"), btn("رزرو", "al:reserved:0")],
            [btn("فروخته", "al:sold:0"), btn("آرشیو", "al:archived:0"), btn("همه وضعیت‌ها", "al:any:0")],
            [btn("🔙 پنل", "menu:staff")]]
    return kb(*rows)


def pagination(prefix: str, page: int, pages: int) -> list[Btn]:
    row: list[Btn] = []
    if page > 0:
        row.append(btn("◀️ قبلی", f"{prefix}:{page - 1}"))
    row.append(btn(f"{page + 1} / {max(pages, 1)}", "noop"))
    if page + 1 < pages:
        row.append(btn("بعدی ▶️", f"{prefix}:{page + 1}"))
    return row


# --------------------------------------------------------------------------- #
# Leads
# --------------------------------------------------------------------------- #
def lead_card(lead_id: int) -> InlineKeyboardMarkup:
    return kb(
        [btn("📞 پیگیری شد", f"ldst:{lead_id}:contacted"), btn("✅ انجام شد", f"ldst:{lead_id}:done")],
        [btn("📝 یادداشت", f"ldnote:{lead_id}"), btn("✖️ بستن", f"ldst:{lead_id}:closed")],
        [btn("🔙 لیست درخواست‌ها", "ad:leads")],
    )


def leads_filter() -> InlineKeyboardMarkup:
    return kb(
        [btn("🆕 جدید", "lds:new:0"), btn("📞 پیگیری", "lds:contacted:0")],
        [btn("✅ انجام‌شده", "lds:done:0"), btn("📋 همه", "lds:all:0")],
        [btn("🔙 پنل", "menu:staff")],
    )


# --------------------------------------------------------------------------- #
# Search
# --------------------------------------------------------------------------- #
SEARCH_CITIES = ["tehran", "karaj", "mashhad", "isfahan", "shiraz", "tabriz"]
PRICE_MAX_PRESETS = [
    (0, "بدون سقف"),
    (500_000_000, "۵۰۰ م"),
    (1_000_000_000, "۱ میلیارد"),
    (2_000_000_000, "۲ میلیارد"),
    (5_000_000_000, "۵ میلیارد"),
    (10_000_000_000, "۱۰ میلیارد"),
]


def search_panel(filters: dict) -> InlineKeyboardMarkup:
    deal = filters.get("deal_type") or "any"
    cat = filters.get("category") or "any"
    city = filters.get("city_key") or "any"
    rooms = filters.get("rooms")
    sort = filters.get("sort") or "new"
    max_price = filters.get("max_price") or 0

    rows: list[list[Btn]] = []
    rows.append([
        btn("✅ همه" if deal == "any" else "همه", "sf:deal:any"),
        *[btn(("✅ " if deal == key else "") + label, f"sf:deal:{key}") for key, label in DEAL_TYPES.items()],
    ])
    cat_buttons = [btn("✅ همه" if cat == "any" else "همه", "sf:cat:any")]
    cat_buttons += [
        btn(("✅ " if cat == key else "") + label, f"sf:cat:{key}")
        for key, label in list(CATEGORIES.items())[:4]
    ]
    rows.append(cat_buttons)
    city_buttons = [btn("✅ همه" if city == "any" else "همه شهرها", "sf:city:any")]
    city_buttons += [
        btn(("✅ " if city == key else "") + CITIES[key], f"sf:city:{key}")
        for key in SEARCH_CITIES
    ]
    rows.append(city_buttons)
    price_row = [
        btn(("✅ " if max_price == value else "") + label, f"sf:max:{value}")
        for value, label in PRICE_MAX_PRESETS
    ]
    rows.append(price_row[:3])
    rows.append(price_row[3:])
    rows.append([
        btn(("✅ " if not rooms else "") + "همه اتاق‌ها", "sf:rooms:any"),
        *[btn(("✅ " if str(rooms) == str(value) else "") + label, f"sf:rooms:{value}")
          for value, label in [(1, "۱"), (2, "۲"), (3, "۳"), ("4+", "۴+")]],
    ])
    rows.append([
        btn(("✅ " if sort == key else "") + label, f"sf:sort:{key}")
        for key, label in [("new", "جدیدترین"), ("price_asc", "ارزان‌ترین"), ("price_desc", "گران‌ترین")]
    ])
    rows.append([btn("🔤 جستجوی متنی", "sf:text")])
    rows.append([btn("🔍 نمایش نتایج", "sf:apply"), btn("♻️ پاک کردن", "sf:reset")])
    rows.append([btn("🏠 منوی اصلی", "menu:home")])
    return kb(*rows)


def search_result_nav(page: int, pages: int) -> list[Btn]:
    return pagination("pg", page, pages)


def calculator() -> InlineKeyboardMarkup:
    return kb(
        [btn("💰 ودیعه ← اجاره", "calc:deposit"), btn("🔑 اجاره ← ودیعه", "calc:rent")],
        [btn("🏠 منوی اصلی", "menu:home")],
    )


# --------------------------------------------------------------------------- #
# Owner panel
# --------------------------------------------------------------------------- #
def owner_panel() -> InlineKeyboardMarkup:
    return kb(
        [btn("👥 ادمین‌ها", "ow:admins"), btn("➕ افزودن ادمین", "ow:addadmin")],
        [btn("📊 آمار کامل", "ow:stats"), btn("📢 پیام همگانی", "ow:broadcast")],
        [btn("👤 کاربران", "ow:users"), btn("🧾 لاگ عملیات", "ow:audit")],
        [btn("⚙️ تنظیمات", "ow:settings"), btn("💾 بکاپ دیتابیس", "ow:backup")],
        [btn("🛠 پنل مدیریت", "menu:staff"), btn("🏠 منوی اصلی", "menu:home")],
    )


def admins_list(admins: list[dict]) -> InlineKeyboardMarkup:
    rows: list[list[Btn]] = []
    for admin in admins:
        name = admin.get("first_name") or admin.get("username") or str(admin["user_id"])
        rows.append([btn(f"🗑 حذف {name}", f"owrm:{admin['user_id']}")])
    rows.append([btn("➕ افزودن ادمین", "ow:addadmin"), btn("🔙 بازگشت", "ow:panel")])
    return kb(*rows)


def users_list(rows_in: list[dict], page: int, pages: int) -> InlineKeyboardMarkup:
    rows: list[list[Btn]] = []
    for user in rows_in:
        name = user.get("first_name") or user.get("username") or str(user["user_id"])
        block = "✅ رفع بلاک" if user.get("is_blocked") else "🚫 بلاک"
        rows.append([btn(f"{name} — {user['user_id']}", f"owusr:{user['user_id']}")])
        rows.append([btn(block, f"owblk:{user['user_id']}")])
    rows.append(pagination("owu", page, pages))
    rows.append([btn("🔙 بازگشت", "ow:panel")])
    return kb(*rows)


def settings_panel(maintenance: bool = False) -> InlineKeyboardMarkup:
    return kb(
        [btn("🏷 نام آژانس", "owset:agency_name"), btn("📞 پشتیبانی", "owset:support_username")],
        [btn("🏙 شهر پیش‌فرض", "owset:default_city"), btn("📈 نرخ ودیعه", "owset:deposit_to_rent_rate")],
        [btn("📝 یادداشت خوش‌آمد", "owset:welcome_note")],
        [btn("🛠 حالت تعمیر: روشن" if maintenance else "🛠 حالت تعمیر: خاموش", "ow:maint")],
        [btn("🔙 بازگشت", "ow:panel")],
    )


def broadcast_confirm() -> InlineKeyboardMarkup:
    return kb([btn("📢 ارسال کن", "owbc:send"), btn("✖️ انصراف", "owbc:cancel")])


def lead_flow_deals() -> InlineKeyboardMarkup:
    return kb(
        [btn(label, f"lf:deal:{key}") for key, label in DEAL_TYPES.items()],
        [btn("✖️ انصراف", "lf:cancel")],
    )
