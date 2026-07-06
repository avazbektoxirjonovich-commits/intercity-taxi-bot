from sqlalchemy import select

from app.config import settings
from app.database.engine import async_session
from app.database.models import City, TimeSlotSetting

SLOT_HOURS = list(range(0, 24, 2))  # 12 slots of 2 hours, 00-02, 02-04, ... 22-00


async def seed_defaults() -> None:
    """Populate the two starter cities and global time-slot rows if missing."""
    async with async_session() as session:
        existing_cities = await session.scalar(select(City).limit(1))
        if not existing_cities:
            session.add_all(
                [
                    City(name_uz="Qo'qon", name_ru="Коканд", lat=settings.KOQON_LAT, lng=settings.KOQON_LNG),
                    City(name_uz="Toshkent", name_ru="Ташкент", lat=settings.TOSHKENT_LAT, lng=settings.TOSHKENT_LNG),
                ]
            )

        for hour in SLOT_HOURS:
            existing_slot = await session.scalar(
                select(TimeSlotSetting).where(TimeSlotSetting.slot_start_hour == hour)
            )
            if not existing_slot:
                session.add(TimeSlotSetting(slot_start_hour=hour, enabled=True))

        await session.commit()
