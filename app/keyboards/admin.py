from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.database.models import City, TimeSlotSetting
from app.i18n import t
from app.services.timeslots import slot_label


def admin_main_menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "admin_btn_stats")), KeyboardButton(text=t(lang, "admin_btn_drivers"))],
            [KeyboardButton(text=t(lang, "admin_btn_cities")), KeyboardButton(text=t(lang, "admin_btn_pricing"))],
            [KeyboardButton(text=t(lang, "admin_btn_slots")), KeyboardButton(text=t(lang, "admin_btn_broadcast"))],
        ],
        resize_keyboard=True,
    )


def driver_approval_kb(lang: str, driver_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "admin_approve"), callback_data=f"admin_driver_approve:{driver_id}")
    b.button(text=t(lang, "admin_block"), callback_data=f"admin_driver_block:{driver_id}")
    b.adjust(2)
    return b.as_markup()


def cities_list_kb(lang: str, cities: list[City]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for city in cities:
        mark = "✅" if city.is_active else "🚫"
        b.button(text=f"{mark} {city.name_uz}", callback_data=f"admin_city_toggle:{city.id}")
    b.adjust(2)

    add_button = InlineKeyboardBuilder()
    add_button.button(text=t(lang, "admin_add_city"), callback_data="admin_city_add")
    b.attach(add_button)
    return b.as_markup()


def pricing_action_kb(lang: str, from_city_id: int, to_city_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "admin_btn_pricing"), callback_data=f"admin_price_base:{from_city_id}:{to_city_id}")
    b.button(text="⚡ Surge", callback_data=f"admin_price_surge:{from_city_id}:{to_city_id}")
    b.adjust(1)
    return b.as_markup()


def slots_toggle_kb(slots: list[TimeSlotSetting]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for slot in slots:
        mark = "✅" if slot.enabled else "🚫"
        b.button(
            text=f"{mark} {slot_label(slot.slot_start_hour)}",
            callback_data=f"admin_slot_toggle:{slot.slot_start_hour}",
        )
    b.adjust(2)
    return b.as_markup()


def broadcast_target_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "admin_broadcast_all"), callback_data="broadcast_target:all")
    b.button(text=t(lang, "admin_broadcast_drivers"), callback_data="broadcast_target:drivers")
    b.button(text=t(lang, "admin_broadcast_passengers"), callback_data="broadcast_target:passengers")
    b.adjust(1)
    return b.as_markup()
