from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Rating


async def add_rating(session: AsyncSession, trip_id: int, from_user_id: int, to_user_id: int, stars: int) -> bool:
    rating = Rating(trip_id=trip_id, from_user_id=from_user_id, to_user_id=to_user_id, stars=stars)
    session.add(rating)
    try:
        await session.commit()
        return True
    except IntegrityError:
        await session.rollback()
        return False
