from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import settings
from app.database.models import PaymentMethod
from app.i18n import t
from app.services.geo import make_tracking_token
from app.services.timeslots import slot_label


def location_request_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_send_location"), request_location=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def tracking_kb(lang: str, trip_id: int) -> InlineKeyboardMarkup:
    token = make_tracking_token(trip_id)
    url = f"{settings.WEBAPP_BASE_URL}/static/tracking.html?trip={trip_id}&token={token}"
    b = InlineKeyboardBuilder()
    # Telegram only allows web_app buttons on HTTPS URLs; fall back to a plain
    # link button (opens in the system browser) otherwise.
    if url.startswith("https://"):
        b.row(InlineKeyboardButton(text=t(lang, "btn_track_driver"), web_app=WebAppInfo(url=url)))
    else:
        b.row(InlineKeyboardButton(text=t(lang, "btn_track_driver"), url=url))
    return b.as_markup()


def message_reply_kb(lang: str, booking_id: int, driver_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_message_passenger"), callback_data=f"msg_relay:{booking_id}:{driver_id}")
    return b.as_markup()


def contact_reply_kb(lang: str, trip_id: int, reply_to_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_message_passenger"), callback_data=f"contact_relay:{trip_id}:{reply_to_id}")
    return b.as_markup()


def date_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "date_now"), callback_data="date:now")
    b.button(text=t(lang, "date_today"), callback_data="date:today")
    b.button(text=t(lang, "date_tomorrow"), callback_data="date:tomorrow")
    b.adjust(3)
    return b.as_markup()


def slots_kb(hours_with_counts: list[tuple[int, int]]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for hour, count in hours_with_counts:
        label = f"{slot_label(hour)} ({count})" if count else slot_label(hour)
        b.button(text=label, callback_data=f"slot:{hour}")
    b.adjust(2)
    return b.as_markup()


def trip_card_kb(trip_id: int, lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_select_trip"), callback_data=f"trip:{trip_id}")
    return b.as_markup()


def seats_count_kb(max_seats: int = 4) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for n in range(1, min(max_seats, 4) + 1):
        b.button(text=str(n), callback_data=f"seats:{n}")
    b.adjust(4)
    return b.as_markup()


def payment_method_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_pay_cash"), callback_data=f"payment:{PaymentMethod.CASH.value}")
    b.button(text=t(lang, "btn_pay_card"), callback_data=f"payment:{PaymentMethod.CARD.value}")
    b.adjust(2)
    return b.as_markup()


def address_choice_kb(lang: str, target: str) -> InlineKeyboardMarkup:
    """target is 'pickup' or 'dropoff' — distinguishes which address step we're in."""
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_send_location"), callback_data=f"addr:{target}:gps")
    b.button(text=t(lang, "btn_open_map"), callback_data=f"addr:{target}:map")
    b.button(text=t(lang, "btn_type_address"), callback_data=f"addr:{target}:type")
    b.adjust(1)
    return b.as_markup()


def booking_confirm_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_confirm_booking"), callback_data="confirm_booking")
    b.button(text=t(lang, "btn_cancel"), callback_data="cancel_flow")
    b.adjust(1)
    return b.as_markup()


def booking_response_kb(lang: str, booking_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_accept"), callback_data=f"booking_accept:{booking_id}")
    b.button(text=t(lang, "btn_reject"), callback_data=f"booking_reject:{booking_id}")
    b.adjust(2)
    return b.as_markup()


def rating_kb(trip_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for n in range(1, 6):
        b.button(text=f"⭐ {n}", callback_data=f"rate:{trip_id}:{n}")
    b.adjust(5)
    return b.as_markup()


def cancel_warning_kb(lang: str, booking_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "cancel_confirm"), callback_data=f"cancel_confirm:{booking_id}")
    b.adjust(1)
    return b.as_markup()
