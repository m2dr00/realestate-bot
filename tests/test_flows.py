"""End-to-end-ish flows with a fake Telegram transport.

These tests exercise the real handlers (wizard, lead flow, permission gates)
without touching the network.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import wizard
from app.database import Database
from app.handlers import leadflow
from app.services import leads, properties, users


class FakeMessage:
    _next_id = 100

    def __init__(self, chat_id: int = 1, text: str | None = None, photo=None):
        FakeMessage._next_id += 1
        self.message_id = FakeMessage._next_id
        self.chat_id = chat_id
        self.chat = SimpleNamespace(id=chat_id)
        self.text = text
        self.photo = photo
        self.forward_origin = None

    async def reply_text(self, text, **kwargs):
        return FakeMessage(self.chat_id, text)

    async def delete(self):
        return True

    async def edit_text(self, text, **kwargs):
        self.text = text
        return self

    async def edit_reply_markup(self, **kwargs):
        return True

    async def set_reaction(self, *args, **kwargs):
        return True


class FakeCallback:
    def __init__(self, data: str, message: FakeMessage | None = None):
        self.data = data
        self.message = message or FakeMessage()
        self.answered: str | None = None

    async def answer(self, text=None, show_alert=False):
        self.answered = text
        return True


class FakeBot:
    username = "test_estate_bot"

    def __init__(self):
        self.messages: list[tuple[int, str]] = []
        self.deleted: list[int] = []
        self.documents: list[dict] = []

    async def send_message(self, chat_id, text, **kwargs):
        self.messages.append((chat_id, text))
        return FakeMessage(chat_id, text)

    async def delete_message(self, chat_id, message_id):
        self.deleted.append(message_id)
        return True

    async def edit_message_text(self, text, chat_id=None, message_id=None, **kwargs):
        return FakeMessage(chat_id or 1, text)

    async def send_media_group(self, chat_id, media, **kwargs):
        return [FakeMessage(chat_id)]

    async def send_photo(self, chat_id, photo=None, **kwargs):
        return FakeMessage(chat_id)

    async def send_document(self, chat_id, document=None, **kwargs):
        self.documents.append({"chat_id": chat_id, "filename": kwargs.get("filename")})
        return FakeMessage(chat_id)

    async def copy_message(self, chat_id, from_chat_id, message_id, **kwargs):
        return FakeMessage(chat_id)

    async def get_file(self, file_id):
        class _File:
            async def download_to_drive(self, path):
                return path

        return _File()


class FakeUpdate:
    def __init__(self, user, message=None, callback=None):
        self.effective_user = user
        self.effective_chat = SimpleNamespace(id=(message.chat_id if message else 1))
        self.effective_message = message or (callback.message if callback else None)
        self.message = message
        self.callback_query = callback


class FakeContext:
    def __init__(self, db: Database, bot: FakeBot | None = None):
        self.bot = bot or FakeBot()
        self.user_data: dict = {}
        self.chat_data: dict = {}
        self.bot_data: dict = {}
        self.args: list[str] = []
        self.application = SimpleNamespace(
            bot_data={"db": db, "limiter": None},
        )


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "flows.db")
    await database.connect()
    await users.touch_user(database, 1, first_name="Owner", is_owner=True)
    await users.touch_user(database, 2, first_name="Customer")
    yield database
    await database.close()


def _user(user_id: int, name: str = "User"):
    return SimpleNamespace(id=user_id, username=f"u{user_id}", first_name=name, last_name=None)


async def _answer(context, step, value):
    if step.kind == "choice":
        callback = FakeCallback(f"wz:pick:{value}")
        update = FakeUpdate(_user(1), callback=callback)
        return await wizard.wizard_callback(update, context)
    if step.kind == "multi":
        callback = FakeCallback("wz:save")
        update = FakeUpdate(_user(1), callback=callback)
        return await wizard.wizard_callback(update, context)
    if step.kind == "photos":
        callback = FakeCallback("wz:done")
        update = FakeUpdate(_user(1), callback=callback)
        return await wizard.wizard_callback(update, context)
    update = FakeUpdate(_user(1), message=FakeMessage(text=value))
    return await wizard.wizard_text(update, context)


CREATE_ANSWERS = {
    "deal_type": "sale",
    "category": "apartment",
    "title": "آپارتمان تست ۱۰۰ متری",
    "description": "توضیحات تست",
    "city": "تهران",
    "region": "منطقه ۳",
    "neighborhood": "ونک",
    "approx_address": "تهران، منطقه ۳، ونک",
    "exact_address": "خیابان تست، پلاک ۱، واحد ۲",
    "area": "۱۰۰",
    "rooms": "۲",
    "floor": "۳",
    "total_floors": "۵",
    "year_built": "۱۴۰۰",
    "price": "۵ میلیارد",
    "owner_name": "آقای تست",
    "owner_phone": "09121234567",
}


async def test_full_create_wizard(db):
    context = FakeContext(db)
    update = FakeUpdate(_user(1), message=FakeMessage(text="/add"))
    state = await wizard.begin_create(update, context)
    assert state == wizard.WIZARD_STATE
    assert context.user_data["wizard"]["stage"] == "steps"

    for _ in range(60):
        wiz = context.user_data.get("wizard")
        if wiz is None or wiz["stage"] == "confirm":
            break
        step = wiz["steps"][wiz["idx"]]
        if step.kind in ("text", "int", "price", "phone", "year"):
            assert step.key in CREATE_ANSWERS, f"unexpected step {step.key}"
        await _answer(context, step, CREATE_ANSWERS.get(step.key, ""))

    assert context.user_data["wizard"]["stage"] == "confirm"
    callback = FakeCallback("wz:save")
    update = FakeUpdate(_user(1), callback=callback)
    result = await wizard.wizard_callback(update, context)
    assert result == wizard.ConversationHandler.END
    assert "wizard" not in context.user_data

    rows = await properties.search(db, {}, per_page=10, staff=True)
    assert rows["total"] == 1
    prop = rows["items"][0]
    assert prop["title"] == "آپارتمان تست ۱۰۰ متری"
    assert prop["price"] == 5_000_000_000
    assert prop["owner_phone"] == "09121234567"

    public = await properties.get(db, prop["id"])
    assert "exact_address" not in public
    assert public["approx_address"] == "تهران، منطقه ۳، ونک"


async def test_non_staff_cannot_start_wizard(db):
    context = FakeContext(db)
    update = FakeUpdate(_user(2), message=FakeMessage(text="/add"))
    result = await wizard.begin_create(update, context)
    assert result == wizard.ConversationHandler.END
    assert "wizard" not in context.user_data


async def test_single_field_edit(db):
    property_id = await properties.create(
        db,
        {
            "deal_type": "sale",
            "category": "apartment",
            "title": "عنوان قدیمی",
            "price": 1_000_000_000,
            "area": 80,
            "city": "تهران",
            "region": "منطقه ۱",
        },
        staff_id=1,
    )
    context = FakeContext(db)
    callback = FakeCallback(f"ed:{property_id}:title", FakeMessage())
    update = FakeUpdate(_user(1), callback=callback)
    state = await wizard.begin_edit(update, context)
    assert state == wizard.WIZARD_STATE

    update = FakeUpdate(_user(1), message=FakeMessage(text="عنوان جدید و بلند"))
    result = await wizard.wizard_text(update, context)
    assert result == wizard.ConversationHandler.END

    prop = await properties.get(db, property_id, staff=True)
    assert prop["title"] == "عنوان جدید و بلند"


async def test_visit_lead_flow(db):
    property_id = await properties.create(
        db,
        {
            "deal_type": "sale",
            "category": "apartment",
            "title": "ملک برای بازدید",
            "price": 2_000_000_000,
            "area": 90,
            "city": "تهران",
            "region": "منطقه ۲",
        },
        staff_id=1,
    )
    context = FakeContext(db)
    callback = FakeCallback(f"lead:{property_id}", FakeMessage())
    update = FakeUpdate(_user(2, "Customer"), callback=callback)
    state = await leadflow.start_visit(update, context)
    assert state == leadflow.LEAD_STATE
    assert context.user_data["lead_flow"]["kind"] == "visit"

    update = FakeUpdate(_user(2, "Customer"), message=FakeMessage(text="علی رضایی"))
    await leadflow.lead_text(update, context)

    update = FakeUpdate(_user(2, "Customer"), message=FakeMessage(text="۰۹۱۲۳۳۳۴۴۵۵"))
    await leadflow.lead_text(update, context)

    callback = FakeCallback("lf:skip", FakeMessage())
    update = FakeUpdate(_user(2, "Customer"), callback=callback)
    result = await leadflow.lead_callback(update, context)
    assert result == leadflow.ConversationHandler.END

    found = await leads.list_leads(db, page=0, per_page=10)
    assert found["total"] == 1
    lead = found["items"][0]
    assert lead["phone"] == "09123334455"
    assert lead["property_id"] == property_id
    assert lead["lead_type"] == "visit"

    # staff received the alert
    assert any("درخواست" in text for _, text in context.bot.messages)
