"""Formatting, parsing and Persian/Jalali helpers.

Pure functions only — this module must stay trivially unit-testable and free of
Telegram imports.
"""

from __future__ import annotations

import html
import math
import re
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Sequence

# Iran stopped observing DST in 2022, so a fixed offset is correct and avoids a
# dependency on the tzdata package (Windows has no system tz database).
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))

_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_TO_ASCII = str.maketrans(_FA_DIGITS + _AR_DIGITS, "0123456789" * 2)
_TO_FA = str.maketrans("0123456789", _FA_DIGITS)

JALALI_MONTHS = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)

_PRICE_UNITS = {
    "میلیارد": 1_000_000_000,
    "ميليارد": 1_000_000_000,
    "ملیارد": 1_000_000_000,
    "بیلیون": 1_000_000_000,
    "میلیون": 1_000_000,
    "ميليون": 1_000_000,
    "ملیون": 1_000_000,
    "ملیون‌": 1_000_000,
    "هزار": 1_000,
    "تومان": 1,
    "تومن": 1,
}

_PRICE_RE = re.compile(
    r"(\d+(?:[./]\d+)?)\s*(میلیارد|ميليارد|ملیارد|بیلیون|میلیون|ميليون|ملیون|هزار|تومان|تومن)?"
)

# A comma followed by exactly three digits is a thousands separator; any other
# comma is treated as a decimal mark ("2,5 میلیارد").
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?:\D|$))")


# --------------------------------------------------------------------------- #
# Digits & text
# --------------------------------------------------------------------------- #
def normalize_digits(text: str) -> str:
    """Convert Persian/Arabic digits and separators to ASCII."""
    if text is None:
        return ""
    return (
        str(text)
        .translate(_TO_ASCII)
        .replace("٫", ".")
        .replace("٬", "")
        .replace("\u200f", "")
        .replace("\u200e", "")
        .replace("\u200c", " ")
    )


def to_fa(value: object) -> str:
    return str(value).translate(_TO_FA)


def esc(value: object) -> str:
    """Escape user text for Telegram HTML parse mode."""
    if value is None:
        return ""
    return html.escape(str(value), quote=False)


def clean(value: str, limit: int | None = None) -> str:
    text = " ".join(str(value).split())
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def fa_number(value: int | float | None) -> str:
    if value is None:
        return "—"
    try:
        number = int(value)
    except (TypeError, ValueError):
        return "—"
    return to_fa(f"{number:,}")


def truncate(text: str, limit: int) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def parse_int(
    raw: str,
    *,
    field: str = "مقدار",
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    text = normalize_digits(raw).strip().lower()
    if not text:
        raise ValueError(f"{field} را وارد کنید.")
    if text in {"همکف", "همکف."}:
        value = 0
    elif text.startswith("زیرزمین"):
        value = -1
    else:
        match = re.search(r"-?\d+", text.replace(",", ""))
        if not match:
            raise ValueError(f"{field} باید عدد باشد. دوباره تلاش کنید.")
        value = int(match.group())
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} نباید کمتر از {to_fa(minimum)} باشد.")
    if maximum is not None and value > maximum:
        raise ValueError(f"{field} نباید بیشتر از {to_fa(maximum)} باشد.")
    return value


def parse_price(raw: str, *, field: str = "قیمت") -> int:
    """Parse Iranian price shorthand: ``2.5 میلیارد``, ``850 میلیون``, ``1,200,000,000``."""
    text = normalize_digits(raw).strip().lower().replace("،", " ")
    if not text:
        raise ValueError(f"{field} را وارد کنید.")
    if text in {"رایگان", "مجانی", "0", "صفر"}:
        return 0

    text = _THOUSANDS_RE.sub("", text).replace(",", ".")
    matches = _PRICE_RE.findall(text)
    if not matches:
        raise ValueError(f"{field} نامعتبر است. مثلاً «۲.۵ میلیارد» یا «۸۵۰ میلیون».")

    total = 0.0
    for number_raw, unit_raw in matches:
        number = float(number_raw.replace(",", "").replace("/", "."))
        unit = _PRICE_UNITS.get(unit_raw)
        if unit is None:
            # Bare numbers are ambiguous.  Iranians usually quote prices in
            # millions ("۸۵۰"), so small bare numbers mean millions.
            unit = 1_000_000 if number < 1_000 else 1
        total += number * unit

    value = int(round(total))
    if value < 0:
        raise ValueError(f"{field} نمی‌تواند منفی باشد.")
    if value > 10**15:
        raise ValueError(f"{field} بیش از حد بزرگ است.")
    return value


def parse_year(raw: str) -> int:
    text = normalize_digits(raw).strip()
    if text in {"نو", "نوساز", "0"}:
        return 0
    value = parse_int(text, field="سال ساخت", minimum=1200, maximum=2100)
    if 1700 <= value <= 2100:  # Gregorian -> Jalali
        value -= 621
    if not (1300 <= value <= 1500):
        raise ValueError("سال ساخت را شمسی وارد کنید (مثلاً ۱۴۰۲).")
    return value


_PHONE_RE = re.compile(r"^09\d{9}$")


def parse_phone(raw: str) -> str:
    text = normalize_digits(raw).strip()
    digits = re.sub(r"[^\d+]", "", text)
    if digits.startswith("+98"):
        digits = "0" + digits[3:]
    elif digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif digits.startswith("9") and len(digits) == 10:
        digits = "0" + digits
    if not _PHONE_RE.match(digits):
        raise ValueError("شماره موبایل معتبر نیست. نمونه: ۰۹۱۲۳۴۵۶۷۸۹")
    return digits


def mask_phone(phone: str | None) -> str:
    if not phone:
        return "—"
    digits = normalize_digits(phone)
    if len(digits) < 7:
        return "—"
    return f"{digits[:4]}***{digits[-4:]}"


# --------------------------------------------------------------------------- #
# Display formatting
# --------------------------------------------------------------------------- #
def format_price(amount: int | None, currency: str = "تومان") -> str:
    if amount is None:
        return "توافقی"
    amount = int(amount)
    if amount <= 0:
        return "توافقی"
    if amount < 1_000:
        return f"{to_fa(amount)} {currency}"

    parts: list[str] = []
    billion, rest = divmod(amount, 1_000_000_000)
    million, rest = divmod(rest, 1_000_000)
    thousand = rest // 1_000
    remainder = rest % 1_000

    if billion:
        parts.append(f"{to_fa(billion)} میلیارد")
    if million:
        parts.append(f"{to_fa(million)} میلیون")
    if thousand and not billion:
        parts.append(f"{to_fa(thousand)} هزار")
    if remainder and not billion and not million and not thousand:
        parts.append(to_fa(remainder))
    return " و ".join(parts) + f" {currency}"


def format_area(area: int | None) -> str:
    if not area:
        return "—"
    return f"{fa_number(area)} متر"


def format_deal_price(prop: dict, currency: str = "تومان") -> str:
    deal = prop.get("deal_type")
    price = prop.get("price")
    rent = prop.get("rent")
    if deal == "rent":
        deposit = format_price(price, currency) if price else "ودیعه توافقی"
        monthly = format_price(rent, currency) if rent else "اجاره توافقی"
        return f"ودیعه {deposit} + اجاره ماهیانه {monthly}"
    return format_price(price, currency)


def amenities_list(prop: dict) -> str:
    from .constants import AMENITIES

    labels = [label for key, label in AMENITIES.items() if prop.get(f"has_{key}")]
    return "، ".join(labels) if labels else "—"


# --------------------------------------------------------------------------- #
# Jalali calendar
# --------------------------------------------------------------------------- #
def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Gregorian -> Jalali conversion (algorithm from jalaali-js, MIT)."""
    g_d_m = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        - 80
        + gd
        + g_d_m[gm - 1]
    )
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def jalali_parts(value: str | datetime | date | None) -> tuple[int, int, int] | None:
    moment = _as_tehran(value)
    if moment is None:
        return None
    return gregorian_to_jalali(moment.year, moment.month, moment.day)


def jalali_date(value: str | datetime | date | None, with_year: bool = True) -> str:
    parts = jalali_parts(value)
    if parts is None:
        return "—"
    jy, jm, jd = parts
    month = JALALI_MONTHS[jm - 1]
    if with_year:
        return f"{to_fa(jd)} {month} {to_fa(jy)}"
    return f"{to_fa(jd)} {month}"


def jalali_datetime(value: str | datetime | date | None) -> str:
    moment = _as_tehran(value)
    if moment is None:
        return "—"
    return f"{jalali_date(moment)} ساعت {to_fa(moment.strftime('%H:%M'))}"


def _as_tehran(value: str | datetime | date | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        moment = datetime(value.year, value.month, value.day)
    else:
        raw = str(value).strip()
        if not raw:
            return None
        try:
            moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(TEHRAN_TZ)


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def relative_time(value: str | datetime | None) -> str:
    moment = _as_tehran(value)
    if moment is None:
        return "—"
    delta = datetime.now(TEHRAN_TZ) - moment
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return "همین حالا"
    if seconds < 3600:
        return f"{to_fa(seconds // 60)} دقیقه پیش"
    if seconds < 86400:
        return f"{to_fa(seconds // 3600)} ساعت پیش"
    if seconds < 86400 * 7:
        return f"{to_fa(seconds // 86400)} روز پیش"
    return jalali_date(moment)


# --------------------------------------------------------------------------- #
# Pagination
# --------------------------------------------------------------------------- #
def page_count(total: int, per_page: int) -> int:
    if per_page <= 0:
        return 1
    return max(1, math.ceil(total / per_page))


def clamp_page(page: int, total: int, per_page: int) -> int:
    return max(0, min(page, page_count(total, per_page) - 1))


def page_slice(items: Sequence, page: int, per_page: int) -> Sequence:
    start = page * per_page
    return items[start : start + per_page]


def chunked(items: Sequence, size: int) -> Iterable[Sequence]:
    for index in range(0, len(items), size):
        yield items[index : index + size]


# --------------------------------------------------------------------------- #
# Misc
# --------------------------------------------------------------------------- #
def yes_no(value: object) -> str:
    return "دارد" if value else "ندارد"


def public_location(prop: dict) -> str:
    """Approximate location shown to customers — never the exact address."""
    approx = (prop.get("approx_address") or "").strip()
    if approx:
        return approx
    parts = [prop.get("city") or "", prop.get("region") or ""]
    return "، ".join(part for part in parts if part) or "نامشخص"


def short_code(code: str | None) -> str:
    return code or "—"
