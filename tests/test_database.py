from __future__ import annotations

import pytest

from app.database import Database
from app.services import leads, properties, users


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.connect()
    yield database
    await database.close()


def sample(**overrides):
    data = {
        "deal_type": "sale",
        "category": "apartment",
        "title": "آپارتمان تست",
        "description": "توضیح",
        "price": 5_000_000_000,
        "area": 100,
        "rooms": 2,
        "city": "تهران",
        "region": "منطقه ۳",
        "approx_address": "تهران، منطقه ۳",
        "exact_address": "خیابان دقیق، پلاک ۱",
        "owner_name": "مالک تست",
        "owner_phone": "09120000000",
        "status": "active",
    }
    data.update(overrides)
    return data


async def test_public_projection_hides_sensitive_columns(db):
    property_id = await properties.create(db, sample(), staff_id=1)
    public = await properties.get(db, property_id)
    assert public is not None
    assert "exact_address" not in public
    assert "owner_phone" not in public
    assert "owner_name" not in public
    assert public["code"] == f"RE-{property_id:04d}"

    staff_view = await properties.get(db, property_id, staff=True)
    assert staff_view["exact_address"] == "خیابان دقیق، پلاک ۱"
    assert staff_view["owner_phone"] == "09120000000"


async def test_sold_property_disappears_from_public_view(db):
    property_id = await properties.create(db, sample(), staff_id=1)
    await properties.set_status(db, property_id, "sold")
    assert await properties.get(db, property_id) is None
    assert await properties.get(db, property_id, staff=True) is not None


async def test_search_filters_and_pagination(db):
    for index in range(7):
        await properties.create(
            db,
            sample(
                title=f"ملک {index}",
                price=1_000_000_000 * (index + 1),
                area=50 + index * 10,
                deal_type="rent" if index % 2 else "sale",
            ),
            staff_id=1,
        )
    result = await properties.search(db, {"deal_type": "sale"}, page=0, per_page=3)
    assert result["total"] == 4
    assert len(result["items"]) == 3
    assert result["pages"] == 2

    cheap = await properties.search(db, {"max_price": 2_000_000_000}, per_page=20)
    assert cheap["total"] == 2

    text = await properties.search(db, {"q": "ملک 3"}, per_page=20)
    assert text["total"] == 1


async def test_favorites_are_public_only(db):
    property_id = await properties.create(db, sample(), staff_id=1)
    await properties.add_favorite(db, 42, property_id)
    favorites = await properties.list_favorites(db, 42)
    assert favorites["total"] == 1
    item = favorites["items"][0]
    assert "exact_address" not in item
    assert await properties.is_favorite(db, 42, property_id) is True
    await properties.remove_favorite(db, 42, property_id)
    assert await properties.is_favorite(db, 42, property_id) is False


async def test_lead_lifecycle(db):
    property_id = await properties.create(db, sample(), staff_id=1)
    lead_id = await leads.create(
        db,
        property_id=property_id,
        customer_user_id=7,
        name="مشتری",
        phone="09121111111",
        message="سلام",
        lead_type="visit",
    )
    lead = await leads.get(db, lead_id)
    assert lead["status"] == "new"
    assert lead["property_code"] == f"RE-{property_id:04d}"

    await leads.set_status(db, lead_id, "contacted", staff_id=1)
    await leads.set_note(db, lead_id, "تماس گرفته شد")
    lead = await leads.get(db, lead_id)
    assert lead["status"] == "contacted"
    assert lead["note"] == "تماس گرفته شد"

    counts = await leads.counts(db)
    assert counts["contacted"] == 1


async def test_roles_and_staff_listing(db):
    await users.touch_user(db, 1, first_name="Owner", is_owner=True)
    await users.touch_user(db, 2, first_name="Admin")
    await users.set_role(db, 2, "admin")
    await users.touch_user(db, 3, first_name="Customer")

    assert await users.is_owner(db, 1)
    assert await users.is_staff(db, 2)
    assert not await users.is_staff(db, 3)
    assert sorted(await users.staff_ids(db)) == [1, 2]

    await users.set_blocked(db, 2, True)
    assert not await users.is_staff(db, 2)
    assert await users.staff_ids(db) == [1]


async def test_delete_cascades_images_and_clears_lead_reference(db):
    property_id = await properties.create(db, sample(), staff_id=1)
    await db.execute(
        "INSERT INTO property_images (property_id, file_id, sort_order, created_at) VALUES (?,?,?,?)",
        (property_id, "abc", 1, "2026-01-01T00:00:00+00:00"),
    )
    lead_id = await leads.create(
        db,
        property_id=property_id,
        customer_user_id=None,
        name="x",
        phone=None,
        message=None,
    )
    await properties.delete(db, property_id)
    assert await properties.get(db, property_id, staff=True) is None
    assert await db.fetchval("SELECT COUNT(*) FROM property_images") == 0
    lead = await leads.get(db, lead_id)
    assert lead["property_id"] is None
