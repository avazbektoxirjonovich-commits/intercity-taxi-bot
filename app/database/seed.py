from sqlalchemy import select

from app.config import settings
from app.database.engine import async_session
from app.database.models import City, TimeSlotSetting

SLOT_HOURS = list(range(0, 24, 2))  # 12 slots of 2 hours, 00-02, 02-04, ... 22-00

# Qo'qon/Toshkent are the operator's original two cities; the rest are the
# administrative centers of Uzbekistan's 12 viloyats, so every region is reachable.
STARTER_CITIES = [
    ("Qo'qon", "Коканд", settings.KOQON_LAT, settings.KOQON_LNG),
    ("Toshkent", "Ташкент", settings.TOSHKENT_LAT, settings.TOSHKENT_LNG),
    ("Andijon", "Андижан", 40.7821, 72.3442),
    ("Buxoro", "Бухара", 39.7747, 64.4286),
    ("Farg'ona", "Фергана", 40.3864, 71.7864),
    ("Jizzax", "Джизак", 40.1158, 67.8422),
    ("Namangan", "Наманган", 40.9983, 71.6726),
    ("Navoiy", "Навои", 40.0844, 65.3792),
    ("Nurafshon", "Нурафшан", 41.0167, 69.3417),
    ("Qarshi", "Карши", 38.8606, 65.7891),
    ("Samarqand", "Самарканд", 39.6542, 66.9597),
    ("Guliston", "Гулистан", 40.4897, 68.7842),
    ("Termiz", "Термез", 37.2242, 67.2783),
    ("Urganch", "Ургенч", 41.5506, 60.6314),
]


async def seed_defaults() -> None:
    """Populate the starter cities and global time-slot rows if missing (idempotent —
    safe to call on every startup, only inserts cities that don't already exist)."""
    async with async_session() as session:
        for name_uz, name_ru, lat, lng in STARTER_CITIES:
            existing = await session.scalar(select(City).where(City.name_uz == name_uz))
            if not existing:
                session.add(City(name_uz=name_uz, name_ru=name_ru, lat=lat, lng=lng))

        for hour in SLOT_HOURS:
            existing_slot = await session.scalar(
                select(TimeSlotSetting).where(TimeSlotSetting.slot_start_hour == hour)
            )
            if not existing_slot:
                session.add(TimeSlotSetting(slot_start_hour=hour, enabled=True))

        await session.commit()
