from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import City


async def create_city(session: AsyncSession, name_uz: str, name_ru: str, lat: float, lng: float) -> City:
    city = City(name_uz=name_uz, name_ru=name_ru, lat=lat, lng=lng, is_active=True)
    session.add(city)
    await session.commit()
    await session.refresh(city)
    return city


async def get_city(session: AsyncSession, city_id: int) -> City | None:
    return await session.get(City, city_id)


async def list_cities(session: AsyncSession, active_only: bool = True) -> list[City]:
    stmt = select(City).order_by(City.name_uz)
    if active_only:
        stmt = stmt.where(City.is_active.is_(True))
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def toggle_city_active(session: AsyncSession, city_id: int) -> City | None:
    city = await session.get(City, city_id)
    if city:
        city.is_active = not city.is_active
        await session.commit()
    return city
