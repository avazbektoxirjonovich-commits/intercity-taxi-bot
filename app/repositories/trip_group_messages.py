from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Trip, TripGroupMessage, TripStatus


async def upsert(session: AsyncSession, trip_id: int, chat_id: int, message_id: int) -> None:
    existing = await session.scalar(
        select(TripGroupMessage).where(TripGroupMessage.trip_id == trip_id).where(TripGroupMessage.chat_id == chat_id)
    )
    if existing:
        existing.message_id = message_id
    else:
        session.add(TripGroupMessage(trip_id=trip_id, chat_id=chat_id, message_id=message_id))
    await session.commit()


async def for_trip(session: AsyncSession, trip_id: int) -> list[TripGroupMessage]:
    result = await session.execute(select(TripGroupMessage).where(TripGroupMessage.trip_id == trip_id))
    return list(result.scalars().all())


async def delete_for_trip_chat(session: AsyncSession, trip_id: int, chat_id: int) -> None:
    await session.execute(
        delete(TripGroupMessage).where(TripGroupMessage.trip_id == trip_id).where(TripGroupMessage.chat_id == chat_id)
    )
    await session.commit()


async def delete_all_for_trip(session: AsyncSession, trip_id: int) -> None:
    await session.execute(delete(TripGroupMessage).where(TripGroupMessage.trip_id == trip_id))
    await session.commit()


async def open_trip_ids_with_group_messages(session: AsyncSession) -> list[int]:
    """Distinct trip ids that currently have at least one live group announcement —
    used by the periodic "bump to bottom of chat" job."""
    result = await session.execute(
        select(TripGroupMessage.trip_id)
        .join(Trip, Trip.id == TripGroupMessage.trip_id)
        .where(Trip.status == TripStatus.OPEN)
        .where(Trip.seats_available > 0)
        .distinct()
    )
    return list(result.scalars().all())
