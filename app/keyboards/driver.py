from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.i18n import t


def yes_no_kb(lang: str, prefix: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "yes"), callback_data=f"{prefix}:yes")
    b.button(text=t(lang, "no"), callback_data=f"{prefix}:no")
    b.adjust(2)
    return b.as_markup()


def gender_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "gender_male"), callback_data="gender:male")
    b.button(text=t(lang, "gender_female"), callback_data="gender:female")
    b.adjust(2)
    return b.as_markup()


def trip_review_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_confirm"), callback_data="trip_confirm")
    b.button(text=t(lang, "btn_edit"), callback_data="trip_edit")
    b.adjust(1)
    return b.as_markup()


def active_trip_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_view_passengers"))],
            [KeyboardButton(text=t(lang, "btn_start_trip")), KeyboardButton(text=t(lang, "btn_cancel_trip"))],
            [KeyboardButton(text=t(lang, "btn_finish_trip"))],
        ],
        resize_keyboard=True,
    )


def seats_adjust_kb(trip_id: int, seats_available: int, seats_total: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="➖", callback_data=f"trip_seats:{trip_id}:-1")
    b.button(text=f"{seats_available}/{seats_total}", callback_data="trip_seats_noop")
    b.button(text="➕", callback_data=f"trip_seats:{trip_id}:1")
    b.adjust(3)
    return b.as_markup()


def new_booking_kb(lang: str, booking_id: int, passenger_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_accept"), callback_data=f"booking_accept:{booking_id}")
    b.button(text=t(lang, "btn_reject"), callback_data=f"booking_reject:{booking_id}")
    b.button(text=t(lang, "btn_get_phone"), callback_data=f"booking_phone:{booking_id}")
    b.button(text=t(lang, "btn_message_passenger"), callback_data=f"msg_relay:{booking_id}:{passenger_id}")
    b.adjust(2, 1, 1)
    return b.as_markup()


def passenger_contact_kb(lang: str, booking_id: int, passenger_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_get_phone"), callback_data=f"booking_phone:{booking_id}")
    b.button(text=t(lang, "btn_message_passenger"), callback_data=f"msg_relay:{booking_id}:{passenger_id}")
    b.adjust(2)
    return b.as_markup()


def group_passenger_lead_kb(lang: str, lead_id: int, group_message_url: str | None, username: str | None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_group_lead_claim"), callback_data=f"grouplead_claim:{lead_id}")
    if group_message_url:
        b.button(text=t(lang, "btn_view_group_message"), url=group_message_url)
    if username:
        b.button(text=t(lang, "btn_passenger_profile"), url=f"https://t.me/{username}")
    b.adjust(1)
    return b.as_markup()


def group_lead_resolved_kb(lang: str, group_message_url: str | None, username: str | None) -> InlineKeyboardMarkup | None:
    """Same as group_passenger_lead_kb but without the claim button — used once a
    lead has been claimed (by this driver or another), so the passenger's group
    link / profile stays reachable instead of disappearing along with the button."""
    b = InlineKeyboardBuilder()
    if group_message_url:
        b.button(text=t(lang, "btn_view_group_message"), url=group_message_url)
    if username:
        b.button(text=t(lang, "btn_passenger_profile"), url=f"https://t.me/{username}")
    b.adjust(1)
    markup = b.as_markup()
    return markup if markup.inline_keyboard else None


def cargo_offer_kb(lang: str, cargo_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_offer_price"), callback_data=f"cargo_offer:{cargo_id}")
    return b.as_markup()
