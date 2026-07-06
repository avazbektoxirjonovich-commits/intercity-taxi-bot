from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.database.models import GenderPreference, LuggageType, SeatLocation
from app.i18n import t
from app.services.timeslots import slot_label


def message_reply_kb(lang: str, booking_id: int, driver_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_message_passenger"), callback_data=f"msg_relay:{booking_id}:{driver_id}")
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


def seats_count_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for n in range(1, 5):
        b.button(text=str(n), callback_data=f"seats:{n}")
    b.adjust(4)
    return b.as_markup()


def seat_location_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "seat_front"), callback_data=f"seatloc:{SeatLocation.FRONT.value}")
    b.button(text=t(lang, "seat_back"), callback_data=f"seatloc:{SeatLocation.BACK.value}")
    b.button(text=t(lang, "seat_any"), callback_data=f"seatloc:{SeatLocation.ANY.value}")
    b.adjust(3)
    return b.as_markup()


def luggage_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "luggage_normal"), callback_data=f"luggage:{LuggageType.NORMAL.value}")
    b.button(text=t(lang, "luggage_large"), callback_data=f"luggage:{LuggageType.LARGE.value}")
    b.button(text=t(lang, "luggage_trunk"), callback_data=f"luggage:{LuggageType.NEEDS_TRUNK.value}")
    b.adjust(1)
    return b.as_markup()


def gender_pref_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "gender_pref_female_driver"), callback_data=f"genderpref:{GenderPreference.FEMALE_DRIVER.value}")
    b.button(text=t(lang, "gender_pref_not_opposite"), callback_data=f"genderpref:{GenderPreference.NOT_OPPOSITE.value}")
    b.button(text=t(lang, "gender_pref_any"), callback_data=f"genderpref:{GenderPreference.ANY.value}")
    b.adjust(1)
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
