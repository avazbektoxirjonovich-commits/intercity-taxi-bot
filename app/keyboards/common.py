from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo

from app.config import settings
from app.i18n import t

# Telegram rejects web_app buttons whose URL isn't HTTPS, which would otherwise
# crash the entire keyboard send. Until WEBAPP_BASE_URL is a real HTTPS domain,
# skip these buttons instead of breaking the whole menu.
_WEBAPP_ENABLED = settings.WEBAPP_BASE_URL.startswith("https://")


def language_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🇺🇿 O'zbekcha"), KeyboardButton(text="🇷🇺 Русский")]],
        resize_keyboard=True,
    )


def settings_menu_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_settings_language")), KeyboardButton(text=t(lang, "btn_yoriqnoma"))],
            [KeyboardButton(text=t(lang, "btn_back"))],
        ],
        resize_keyboard=True,
    )


def phone_request_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "share_phone_button"), request_contact=True)]],
        resize_keyboard=True,
    )


def remove_keyboard() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


def _webapp_button(lang: str, text_key: str, page: str) -> KeyboardButton:
    return KeyboardButton(text=t(lang, text_key), web_app=WebAppInfo(url=f"{settings.WEBAPP_BASE_URL}/static/{page}"))


def passenger_main_menu(lang: str) -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton(text=t(lang, "btn_search_trip")), KeyboardButton(text=t(lang, "btn_my_trips"))],
        [KeyboardButton(text=t(lang, "btn_send_parcel")), KeyboardButton(text=t(lang, "btn_become_driver"))],
    ]
    if _WEBAPP_ENABLED:
        keyboard.append([_webapp_button(lang, "btn_webapp_search", "search.html")])
    keyboard.append([KeyboardButton(text=t(lang, "btn_contact_support")), KeyboardButton(text=t(lang, "btn_settings"))])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def driver_main_menu(lang: str) -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton(text=t(lang, "btn_create_trip")), KeyboardButton(text=t(lang, "btn_my_active_trip"))],
        [KeyboardButton(text=t(lang, "btn_repeat_trip")), KeyboardButton(text=t(lang, "btn_send_parcel"))],
    ]
    if _WEBAPP_ENABLED:
        keyboard.append(
            [
                _webapp_button(lang, "btn_webapp_driver_slots", "driver_schedule.html"),
                _webapp_button(lang, "btn_webapp_demand", "demand.html"),
            ]
        )
    keyboard.append([KeyboardButton(text=t(lang, "btn_contact_support")), KeyboardButton(text=t(lang, "btn_settings"))])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)
