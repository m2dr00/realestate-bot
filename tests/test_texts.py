from __future__ import annotations

from app import texts

PROPERTY = {
    "id": 1,
    "code": "RE-0001",
    "deal_type": "sale",
    "category": "apartment",
    "title": "آپارتمان تست",
    "description": "توضیح",
    "price": 5_000_000_000,
    "area": 100,
    "rooms": 2,
    "city": "تهران",
    "region": "منطقه ۳",
    "neighborhood": "ونک",
    "approx_address": "تهران، منطقه ۳، ونک",
    "exact_address": "خیابان کاملاً محرمانه، پلاک ۹۹، واحد ۷",
    "owner_name": "مالک محرمانه",
    "owner_phone": "09121234567",
    "status": "active",
    "is_featured": 1,
    "views": 12,
    "created_at": "2026-12-01T10:00:00+00:00",
    "updated_at": "2026-12-01T10:00:00+00:00",
}


def test_public_card_never_leaks_sensitive_fields():
    card = texts.property_public_card(PROPERTY)
    assert "خیابان کاملاً محرمانه" not in card
    assert "09121234567" not in card
    assert "مالک محرمانه" not in card
    assert "تهران، منطقه ۳، ونک" in card


def test_staff_card_contains_sensitive_fields():
    card = texts.property_staff_card(PROPERTY, images_count=2)
    assert "خیابان کاملاً محرمانه" in card
    assert "09121234567" in card
    assert "مالک محرمانه" in card


def test_public_card_uses_fallback_location():
    prop = dict(PROPERTY)
    prop["approx_address"] = ""
    card = texts.property_public_card(prop)
    assert "تهران، منطقه ۳" in card
    assert "خیابان کاملاً محرمانه" not in card
