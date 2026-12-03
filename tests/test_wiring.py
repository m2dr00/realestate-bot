from __future__ import annotations

from telegram.ext import ApplicationBuilder

from app import handlers, keyboards
from app.constants import AMENITIES, CATEGORIES, CITIES, DEAL_TYPES


def _callback_lengths(markup) -> list[int]:
    lengths = []
    for row in markup.inline_keyboard:
        for button in row:
            if button.callback_data:
                lengths.append(len(button.callback_data.encode("utf-8")))
    return lengths


def test_keyboards_fit_callback_limit():
    markups = [
        keyboards.main_menu(True, True),
        keyboards.deal_types(),
        keyboards.categories("sale"),
        keyboards.property_public(1, False),
        keyboards.property_staff(1, False),
        keyboards.status_picker(1),
        keyboards.edit_fields(1),
        keyboards.admin_panel(True),
        keyboards.owner_panel(),
        keyboards.search_panel({"sort": "new"}),
        keyboards.leads_filter(),
        keyboards.lead_card(1),
        keyboards.settings_panel(False),
        keyboards.amenities(set(AMENITIES)),
        keyboards.wizard_nav(skippable=True),
        keyboards.confirm_save(),
        keyboards.photos_nav(),
        keyboards.calculator(),
        keyboards.users_list([{"user_id": 123, "first_name": "x", "is_blocked": 0}], 0, 1),
        keyboards.admins_list([{"user_id": 123, "first_name": "x"}]),
    ]
    for markup in markups:
        lengths = _callback_lengths(markup)
        assert lengths, "keyboard should contain callback buttons"
        assert max(lengths) <= 64


def test_all_domain_keys_have_labels():
    assert DEAL_TYPES and CATEGORIES and CITIES
    for key in DEAL_TYPES:
        assert DEAL_TYPES[key]
    for key in CATEGORIES:
        assert CATEGORIES[key]


def test_handler_wiring_builds():
    app = ApplicationBuilder().token("123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ").build()
    handlers.register(app)
    assert len(app.handlers[0]) >= 40
