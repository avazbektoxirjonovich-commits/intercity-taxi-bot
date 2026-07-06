from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import LiveLocation


async def upsert_location(session: AsyncSession, trip_id: int, lat: float, lng: float) -> None:
    loc = await session.get(LiveLocation, trip_id)
    if loc is None:
        loc = LiveLocation(trip_id=trip_id, lat=lat, lng=lng)
        session.add(loc)
    else:
        loc.lat = lat
        loc.lng = lng
    await session.commit()


async def get_location(session: AsyncSession, trip_id: int) -> LiveLocation | None:
    return await session.get(LiveLocation, trip_id)
