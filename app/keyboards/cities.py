from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.database.models import City


def city_kb(lang: str, cities: list[City], prefix: str, exclude_id: int | None = None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for city in cities:
        if exclude_id is not None and city.id == exclude_id:
            continue
        b.button(text=city.name(lang), callback_data=f"{prefix}:{city.id}")
    b.adjust(2)
    return b.as_markup()
