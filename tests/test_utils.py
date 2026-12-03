from __future__ import annotations

import pytest

from app.utils import (
    format_price,
    gregorian_to_jalali,
    jalali_date,
    mask_phone,
    normalize_digits,
    parse_int,
    parse_phone,
    parse_price,
    parse_year,
    public_location,
)


def test_gregorian_to_jalali_known_dates():
    assert gregorian_to_jalali(2000, 1, 1) == (1378, 10, 11)
    assert gregorian_to_jalali(2024, 3, 20) == (1403, 1, 1)
    assert gregorian_to_jalali(2026, 12, 1) == (1405, 9, 10)


def test_jalali_date_is_persian():
    assert "آذر" in jalali_date("2026-12-01T10:00:00+00:00")
    assert "۱۴۰۵" in jalali_date("2026-12-01T10:00:00+00:00")


def test_normalize_digits():
    assert normalize_digits("۱۲۳۴۵۶۷۸۹۰") == "1234567890"
    assert normalize_digits("٤٥٦") == "456"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("۲.۵ میلیارد", 2_500_000_000),
        ("850 میلیون", 850_000_000),
        ("1,200,000,000", 1_200_000_000),
        ("2 میلیارد و 300 میلیون", 2_300_000_000),
        ("۵۰۰ هزار", 500_000),
        ("850", 850_000_000),
        ("رایگان", 0),
    ],
)
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


def test_parse_price_rejects_garbage():
    with pytest.raises(ValueError):
        parse_price("چند تا")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("۰۹۱۲۳۴۵۶۷۸۹", "09123456789"),
        ("+989121234567", "09121234567"),
        ("9121234567", "09121234567"),
        ("00989121234567", "09121234567"),
    ],
)
def test_parse_phone(raw, expected):
    assert parse_phone(raw) == expected


def test_parse_phone_rejects_landline():
    with pytest.raises(ValueError):
        parse_phone("02188889999")


def test_parse_int_floor_words():
    assert parse_int("همکف", field="طبقه") == 0
    assert parse_int("زیرزمین", field="طبقه") == -1
    assert parse_int("۱۲", field="طبقه") == 12


def test_parse_year_normalizes_gregorian():
    assert parse_year("2024") == 1403
    assert parse_year("۱۴۰۲") == 1402
    with pytest.raises(ValueError):
        parse_year("1000")


def test_format_price():
    assert format_price(2_500_000_000) == "۲ میلیارد و ۵۰۰ میلیون تومان"
    assert format_price(850_000_000) == "۸۵۰ میلیون تومان"
    assert format_price(0) == "توافقی"
    assert format_price(None) == "توافقی"


def test_public_location_never_uses_exact_address():
    prop = {
        "city": "تهران",
        "region": "منطقه ۳",
        "exact_address": "خیابان مخفی، پلاک ۱",
        "approx_address": "",
    }
    assert public_location(prop) == "تهران، منطقه ۳"
    prop["approx_address"] = "تهران، منطقه ۳، نزدیک پارک"
    assert public_location(prop) == "تهران، منطقه ۳، نزدیک پارک"


def test_mask_phone():
    assert mask_phone("09121234567") == "0912***4567"
    assert mask_phone(None) == "—"
