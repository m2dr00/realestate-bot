"""Domain vocabulary.

Keys are stable machine identifiers stored in SQLite; values are the Persian
labels rendered in the UI.  Never translate keys in code.
"""

from __future__ import annotations

DEAL_TYPES: dict[str, str] = {
    "sale": "فروش",
    "rent": "اجاره",
    "presale": "پیش‌فروش",
}

CATEGORIES: dict[str, str] = {
    "apartment": "آپارتمان",
    "villa": "ویلا / خانه",
    "land": "زمین",
    "shop": "مغازه",
    "office": "دفتر کار",
    "warehouse": "انبار / سالن",
    "garden": "باغ / باغ‌ویلا",
}

STATUSES: dict[str, str] = {
    "active": "فعال",
    "reserved": "رزرو شده",
    "sold": "فروخته شده",
    "rented": "اجاره داده شده",
    "archived": "آرشیو",
}

# Statuses a customer is allowed to see at all.
PUBLIC_STATUSES: tuple[str, ...] = ("active", "reserved")

LEAD_TYPES: dict[str, str] = {
    "inquiry": "درخواست اطلاعات",
    "visit": "درخواست بازدید",
    "consult": "درخواست مشاوره",
    "request": "درخواست ملک",
}

LEAD_STATUSES: dict[str, str] = {
    "new": "جدید",
    "contacted": "پیگیری شده",
    "done": "انجام شده",
    "closed": "بسته",
}

AMENITIES: dict[str, str] = {
    "parking": "پارکینگ",
    "elevator": "آسانسور",
    "storage": "انبار",
    "balcony": "بالکن",
    "furnished": "مبله",
}

CITIES: dict[str, str] = {
    "tehran": "تهران",
    "karaj": "کرج",
    "mashhad": "مشهد",
    "isfahan": "اصفهان",
    "shiraz": "شیراز",
    "tabriz": "تبریز",
    "ahvaz": "اهواز",
    "qom": "قم",
    "rasht": "رشت",
    "kish": "کیش",
    "other": "شهر دیگر",
}

TEHRAN_REGIONS: tuple[str, ...] = (
    "منطقه ۱",
    "منطقه ۲",
    "منطقه ۳",
    "منطقه ۴",
    "منطقه ۵",
    "منطقه ۶",
    "منطقه ۷",
    "منطقه ۸",
    "منطقه ۹",
    "منطقه ۱۰",
    "منطقه ۱۱",
    "منطقه ۱۲",
    "منطقه ۱۳",
    "منطقه ۱۴",
    "منطقه ۱۵",
    "منطقه ۱۶",
    "منطقه ۱۷",
    "منطقه ۱۸",
    "منطقه ۱۹",
    "منطقه ۲۰",
    "منطقه ۲۱",
    "منطقه ۲۲",
)

ROLES: tuple[str, ...] = ("owner", "admin", "customer")

MAX_TITLE = 90
MAX_DESCRIPTION = 1200
MAX_ADDRESS = 300

# Sort options exposed to customers.
SORTS: dict[str, str] = {
    "new": "جدیدترین",
    "price_asc": "ارزان‌ترین",
    "price_desc": "گران‌ترین",
    "area_desc": "بزرگ‌ترین",
    "views": "پربازدیدترین",
}

DEAL_ICONS = {"sale": "🏷", "rent": "🔑", "presale": "🏗"}
CATEGORY_ICONS = {
    "apartment": "🏢",
    "villa": "🏡",
    "land": "🌱",
    "shop": "🏪",
    "office": "🏬",
    "warehouse": "🏭",
    "garden": "🌳",
}
STATUS_ICONS = {
    "active": "🟢",
    "reserved": "🟡",
    "sold": "🔴",
    "rented": "🔵",
    "archived": "⚫",
}
