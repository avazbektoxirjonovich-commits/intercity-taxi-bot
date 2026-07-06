from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Driver, Trip, TripStatus, User


async def create_trip(
    session: AsyncSession,
    driver_id: int,
    from_city_id: int,
    to_city_id: int,
    departure_time: datetime,
    price_per_seat: int,
    seats_total: int,
) -> Trip:
    trip = Trip(
        driver_id=driver_id,
        from_city_id=from_city_id,
        to_city_id=to_city_id,
        departure_time=departure_time,
        price_per_seat=price_per_seat,
        seats_total=seats_total,
        seats_available=seats_total,
        status=TripStatus.OPEN,
    )
    session.add(trip)
    await session.commit()
    await session.refresh(trip)
    return trip


async def get_trip(session: AsyncSession, trip_id: int) -> Trip | None:
    return await session.get(Trip, trip_id)


async def get_active_driver_trip(session: AsyncSession, driver_id: int) -> Trip | None:
    result = await session.execute(
        select(Trip)
        .where(Trip.driver_id == driver_id)
        .where(Trip.status.in_([TripStatus.OPEN, TripStatus.STARTED]))
        .order_by(Trip.created_at.desc())
    )
    return result.scalars().first()


async def get_last_driver_trip(session: AsyncSession, driver_id: int) -> Trip | None:
    result = await session.execute(
        select(Trip).where(Trip.driver_id == driver_id).order_by(Trip.created_at.desc())
    )
    return result.scalars().first()


async def try_book_seats(session: AsyncSession, trip_id: int, seats_count: int, wants_front: bool) -> bool:
    """Atomically reserve seats on a trip via a compare-and-swap UPDATE.

    Returns True only if the update actually changed a row, guaranteeing two
    concurrent passengers can never overbook the same seats.
    """
    conditions = [
        Trip.id == trip_id,
        Trip.status == TripStatus.OPEN,
        Trip.seats_available >= seats_count,
    ]
    values = {"seats_available": Trip.seats_available - seats_count}
    if wants_front:
        conditions.append(Trip.front_seat_taken.is_(False))
        values["front_seat_taken"] = True

    result = await session.execute(update(Trip).where(*conditions).values(**values))
    await session.commit()
    return result.rowcount == 1


async def release_seats(session: AsyncSession, trip_id: int, seats_count: int, had_front: bool) -> None:
    values = {"seats_available": Trip.seats_available + seats_count}
    if had_front:
        values["front_seat_taken"] = False
    await session.execute(update(Trip).where(Trip.id == trip_id).values(**values))
    await session.commit()


async def search_trips(
    session: AsyncSession,
    from_city_id: int,
    to_city_id: int,
    window_start: datetime,
    window_end: datetime,
    min_seats: int = 1,
) -> list[Trip]:
    result = await session.execute(
        select(Trip)
        .where(Trip.from_city_id == from_city_id)
        .where(Trip.to_city_id == to_city_id)
        .where(Trip.status == TripStatus.OPEN)
        .where(Trip.departure_time >= window_start)
        .where(Trip.departure_time <= window_end)
        .where(Trip.seats_available >= min_seats)
        .order_by(Trip.departure_time.asc())
    )
    return list(result.scalars().all())


async def count_open_trips_in_slot(
    session: AsyncSession, from_city_id: int, to_city_id: int, slot_start: datetime, slot_end: datetime
) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(Trip)
            .where(Trip.from_city_id == from_city_id)
            .where(Trip.to_city_id == to_city_id)
            .where(Trip.status == TripStatus.OPEN)
            .where(Trip.departure_time >= slot_start)
            .where(Trip.departure_time < slot_end)
        )
        or 0
    )


async def start_trip(session: AsyncSession, trip_id: int) -> None:
    await session.execute(
        update(Trip).where(Trip.id == trip_id).values(status=TripStatus.STARTED, started_at=func.now())
    )
    await session.commit()


async def complete_trip(session: AsyncSession, trip_id: int) -> None:
    await session.execute(
        update(Trip).where(Trip.id == trip_id).values(status=TripStatus.COMPLETED, completed_at=func.now())
    )
    await session.commit()


async def cancel_trip(session: AsyncSession, trip_id: int) -> None:
    await session.execute(update(Trip).where(Trip.id == trip_id).values(status=TripStatus.CANCELLED))
    await session.commit()


async def stale_open_trips(session: AsyncSession, older_than: datetime) -> list[Trip]:
    result = await session.execute(
        select(Trip).where(Trip.status == TripStatus.OPEN).where(Trip.departure_time < older_than)
    )
    return list(result.scalars().all())


async def open_trips_departed_by(session: AsyncSession, cutoff: datetime) -> list[Trip]:
    """Open trips whose departure_time is at or before cutoff (driver hasn't started yet)."""
    result = await session.execute(
        select(Trip).where(Trip.status == TripStatus.OPEN).where(Trip.departure_time <= cutoff)
    )
    return list(result.scalars().all())


async def open_trips_in_now_window(session: AsyncSession, window_start: datetime, now: datetime) -> list[Trip]:
    result = await session.execute(
        select(Trip)
        .where(Trip.status == TripStatus.OPEN)
        .where(Trip.departure_time >= window_start)
        .where(Trip.departure_time <= now)
        .where(Trip.now_notified.is_(False))
    )
    return list(result.scalars().all())


async def mark_now_notified(session: AsyncSession, trip_id: int) -> None:
    await session.execute(update(Trip).where(Trip.id == trip_id).values(now_notified=True))
    await session.commit()


async def count_active_trips(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(Trip)
            .where(Trip.status.in_([TripStatus.OPEN, TripStatus.STARTED]))
        )
        or 0
    )


async def count_completed_trips(session: AsyncSession) -> int:
    return (
        await session.scalar(select(func.count()).select_from(Trip).where(Trip.status == TripStatus.COMPLETED))
        or 0
    )


async def driver_with_user(session: AsyncSession, driver_id: int) -> tuple[Driver, User] | None:
    driver = await session.get(Driver, driver_id)
    if not driver:
        return None
    user = await session.get(User, driver_id)
    if not user:
        return None
    return driver, user
