from aiogram import Bot, F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import BookingStatus, TripStatus, User
from app.i18n import t
from app.repositories import bookings as bookings_repo
from app.repositories import live_location as live_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.services.geo import NEARBY_RADIUS_KM, haversine_km

router = Router(name="driver_tracking")


async def _handle_location_update(message: Message, session: AsyncSession, db_user: User, lat: float, lng: float, passenger_bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip or trip.status != TripStatus.STARTED:
        return

    await live_repo.upsert_location(session, trip.id, lat, lng)

    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    for booking in accepted:
        if booking.nearby_notified or booking.pickup_lat is None or booking.pickup_lng is None:
            continue
        distance = haversine_km(lat, lng, booking.pickup_lat, booking.pickup_lng)
        if distance <= NEARBY_RADIUS_KM:
            passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
            try:
                await passenger_bot.send_message(booking.passenger_id, t(passenger.language.value, "driver_nearby"))
            except Exception:
                pass
            await bookings_repo.mark_nearby_notified(session, booking.id)


@router.message(F.location)
async def live_location_message(message: Message, session: AsyncSession, db_user: User, passenger_bot: Bot) -> None:
    await _handle_location_update(message, session, db_user, message.location.latitude, message.location.longitude, passenger_bot)


@router.edited_message(F.location)
async def live_location_edited(message: Message, session: AsyncSession, db_user: User, passenger_bot: Bot) -> None:
    await _handle_location_update(message, session, db_user, message.location.latitude, message.location.longitude, passenger_bot)
