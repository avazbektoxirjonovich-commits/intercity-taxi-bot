from datetime import datetime

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import BookingStatus, SeatLocation, TripStatus, User
from app.i18n import t
from app.keyboards.passenger import cancel_warning_kb
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import trips as trips_repo
from app.services.geo import make_tracking_token

router = Router(name="passenger_my_trips")

MY_TRIPS_TEXTS = {t("uz", "btn_my_trips"), t("ru", "btn_my_trips")}
FREE_CANCEL_WINDOW_MINUTES = 30


def _booking_actions_kb(lang: str, booking_id: int, trip_id: int, show_tracking: bool) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if show_tracking:
        token = make_tracking_token(trip_id)
        url = f"{settings.WEBAPP_BASE_URL}/static/tracking.html?trip={trip_id}&token={token}"
        # Telegram only allows web_app buttons on HTTPS URLs; fall back to a
        # plain link button (opens in the system browser) otherwise.
        if url.startswith("https://"):
            b.row(InlineKeyboardButton(text=t(lang, "btn_track_driver"), web_app=WebAppInfo(url=url)))
        else:
            b.row(InlineKeyboardButton(text=t(lang, "btn_track_driver"), url=url))
    b.button(text=t(lang, "btn_cancel"), callback_data=f"cancel_booking:{booking_id}")
    b.adjust(1)
    return b.as_markup()


@router.message(F.text.in_(MY_TRIPS_TEXTS))
async def my_trips(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    booking = await bookings_repo.active_booking_for_passenger(session, db_user.id)
    if not booking:
        await message.answer(t(lang, "no_active_trips"))
        return
    trip = await trips_repo.get_trip(session, booking.trip_id)
    show_tracking = bool(trip and trip.status == TripStatus.STARTED)
    from_city = await cities_repo.get_city(session, trip.from_city_id)
    to_city = await cities_repo.get_city(session, trip.to_city_id)
    text = (
        f"🚗 {from_city.name(lang)} → {to_city.name(lang)}\n"
        f"🕒 {trip.departure_time.strftime('%d.%m %H:%M')}\n"
        f"📍 {booking.pickup_address} → {booking.dropoff_address}\n"
        f"Status: {booking.status.value}"
    )
    await message.answer(text, reply_markup=_booking_actions_kb(lang, booking.id, trip.id, show_tracking))


@router.callback_query(F.data.startswith("cancel_booking:"))
async def cancel_booking(callback: CallbackQuery, session: AsyncSession, lang: str) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking or booking.status not in (BookingStatus.PENDING, BookingStatus.ACCEPTED):
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    trip = await trips_repo.get_trip(session, booking.trip_id)
    minutes_left = (trip.departure_time - datetime.now()).total_seconds() / 60
    if minutes_left > FREE_CANCEL_WINDOW_MINUTES:
        await _do_cancel(callback, session, booking, lang)
        return
    await callback.message.answer(t(lang, "cancel_warning"), reply_markup=cancel_warning_kb(lang, booking_id))
    await callback.answer()


@router.callback_query(F.data.startswith("cancel_confirm:"))
async def cancel_booking_confirm(callback: CallbackQuery, session: AsyncSession, lang: str) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    await _do_cancel(callback, session, booking, lang)


async def _do_cancel(callback: CallbackQuery, session: AsyncSession, booking, lang: str) -> None:
    await bookings_repo.set_booking_status(session, booking.id, BookingStatus.CANCELLED)
    await trips_repo.release_seats(
        session, booking.trip_id, booking.seats_count, booking.seat_location == SeatLocation.FRONT
    )
    await callback.message.edit_text(t(lang, "cancel_free"))
    await callback.answer()
