from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    Booking,
    BookingStatus,
    PaymentMethod,
    Trip,
)


async def create_booking(
    session: AsyncSession,
    trip_id: int,
    passenger_id: int,
    seats_count: int,
    payment_method: PaymentMethod,
    pickup_address: str,
    pickup_lat: float | None,
    pickup_lng: float | None,
    dropoff_address: str,
    dropoff_lat: float | None,
    dropoff_lng: float | None,
) -> Booking:
    booking = Booking(
        trip_id=trip_id,
        passenger_id=passenger_id,
        seats_count=seats_count,
        payment_method=payment_method,
        pickup_address=pickup_address,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dropoff_address=dropoff_address,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        status=BookingStatus.PENDING,
    )
    session.add(booking)
    await session.commit()
    await session.refresh(booking)
    return booking


async def get_booking(session: AsyncSession, booking_id: int) -> Booking | None:
    return await session.get(Booking, booking_id)


async def set_booking_status(session: AsyncSession, booking_id: int, status: BookingStatus) -> None:
    await session.execute(update(Booking).where(Booking.id == booking_id).values(status=status))
    await session.commit()


async def bookings_for_trip(session: AsyncSession, trip_id: int, status: BookingStatus | None = None) -> list[Booking]:
    stmt = select(Booking).where(Booking.trip_id == trip_id)
    if status:
        stmt = stmt.where(Booking.status == status)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def active_booking_for_passenger(session: AsyncSession, passenger_id: int) -> Booking | None:
    result = await session.execute(
        select(Booking)
        .join(Trip, Trip.id == Booking.trip_id)
        .where(Booking.passenger_id == passenger_id)
        .where(Booking.status.in_([BookingStatus.PENDING, BookingStatus.ACCEPTED]))
        .order_by(Booking.created_at.desc())
    )
    return result.scalars().first()


async def active_bookings_for_passenger(session: AsyncSession, passenger_id: int) -> list[Booking]:
    """All of the passenger's still-open bookings, not just the latest — a passenger
    who books twice (on purpose, or by double-tapping) must be able to see and cancel
    every one, not just whichever happened most recently."""
    result = await session.execute(
        select(Booking)
        .join(Trip, Trip.id == Booking.trip_id)
        .where(Booking.passenger_id == passenger_id)
        .where(Booking.status.in_([BookingStatus.PENDING, BookingStatus.ACCEPTED]))
        .order_by(Booking.created_at.desc())
    )
    return list(result.scalars().all())


async def stale_pending_bookings(session: AsyncSession, older_than: datetime) -> list[Booking]:
    result = await session.execute(
        select(Booking).where(Booking.status == BookingStatus.PENDING).where(Booking.created_at < older_than)
    )
    return list(result.scalars().all())


async def bookings_needing_reminder(session: AsyncSession, window_start: datetime, window_end: datetime) -> list[Booking]:
    result = await session.execute(
        select(Booking)
        .join(Trip, Trip.id == Booking.trip_id)
        .where(Booking.status == BookingStatus.ACCEPTED)
        .where(Booking.reminder_sent.is_(False))
        .where(Trip.departure_time >= window_start)
        .where(Trip.departure_time <= window_end)
    )
    return list(result.scalars().all())


async def mark_reminder_sent(session: AsyncSession, booking_id: int) -> None:
    await session.execute(update(Booking).where(Booking.id == booking_id).values(reminder_sent=True))
    await session.commit()


async def mark_driver_late_notified(session: AsyncSession, booking_id: int) -> None:
    await session.execute(update(Booking).where(Booking.id == booking_id).values(driver_late_notified=True))
    await session.commit()


async def mark_nearby_notified(session: AsyncSession, booking_id: int) -> None:
    await session.execute(update(Booking).where(Booking.id == booking_id).values(nearby_notified=True))
    await session.commit()


async def count_bookings(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Booking)) or 0


async def total_revenue(session: AsyncSession) -> int:
    result = await session.execute(
        select(func.sum(Trip.price_per_seat * Booking.seats_count))
        .select_from(Booking)
        .join(Trip, Trip.id == Booking.trip_id)
        .where(Booking.status.in_([BookingStatus.ACCEPTED, BookingStatus.COMPLETED]))
    )
    value = result.scalar()
    return int(value) if value else 0
