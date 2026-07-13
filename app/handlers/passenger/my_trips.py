from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import BookingStatus, SeatLocation, TripStatus, User
from app.i18n import t
from app.keyboards.passenger import cancel_warning_kb, tracking_kb
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import trips as trips_repo
from app.services import group_announcements

router = Router(name="passenger_my_trips")

MY_TRIPS_TEXTS = {t("uz", "btn_my_trips"), t("ru", "btn_my_trips")}
FREE_CANCEL_WINDOW_MINUTES = 30


def _booking_actions_kb(lang: str, booking_id: int, trip_id: int, show_tracking: bool) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if show_tracking:
        b.attach(InlineKeyboardBuilder.from_markup(tracking_kb(lang, trip_id)))
    b.button(text=t(lang, "btn_cancel"), callback_data=f"cancel_booking:{booking_id}")
    b.adjust(1)
    return b.as_markup()


@router.message(F.text.in_(MY_TRIPS_TEXTS))
async def my_trips(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    bookings = await bookings_repo.active_bookings_for_passenger(session, db_user.id)
    if not bookings:
        await message.answer(t(lang, "no_active_trips"))
        return
    for booking in bookings:
        trip = await trips_repo.get_trip(session, booking.trip_id)
        if not trip:
            continue
        show_tracking = trip.status == TripStatus.STARTED
        from_city = await cities_repo.get_city(session, trip.from_city_id)
        to_city = await cities_repo.get_city(session, trip.to_city_id)
        text = t(
            lang,
            "my_trip_card",
            route=f"{from_city.name(lang)} → {to_city.name(lang)}",
            time=trip.departure_time.strftime("%d.%m %H:%M"),
            pickup=booking.pickup_address,
            dropoff=booking.dropoff_address,
            status=t(lang, f"booking_status_{booking.status.value}"),
        )
        await message.answer(text, reply_markup=_booking_actions_kb(lang, booking.id, trip.id, show_tracking))


@router.callback_query(F.data.startswith("cancel_booking:"))
async def cancel_booking(callback: CallbackQuery, session: AsyncSession, lang: str, bot: Bot) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking or booking.status not in (BookingStatus.PENDING, BookingStatus.ACCEPTED):
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    trip = await trips_repo.get_trip(session, booking.trip_id)
    minutes_left = (trip.departure_time - datetime.now()).total_seconds() / 60
    if minutes_left > FREE_CANCEL_WINDOW_MINUTES:
        await _do_cancel(callback, session, booking, lang, bot)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(t(lang, "cancel_warning"), reply_markup=cancel_warning_kb(lang, booking_id))
    await callback.answer()


@router.callback_query(F.data.startswith("cancel_confirm:"))
async def cancel_booking_confirm(callback: CallbackQuery, session: AsyncSession, lang: str, bot: Bot) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    await _do_cancel(callback, session, booking, lang, bot)


async def _do_cancel(callback: CallbackQuery, session: AsyncSession, booking, lang: str, bot: Bot) -> None:
    await bookings_repo.set_booking_status(session, booking.id, BookingStatus.CANCELLED)
    await trips_repo.release_seats(
        session, booking.trip_id, booking.seats_count, booking.seat_location == SeatLocation.FRONT
    )
    trip = await trips_repo.get_trip(session, booking.trip_id)
    await group_announcements.sync_trip_announcement(bot, session, trip)
    await callback.message.edit_text(t(lang, "cancel_free"), reply_markup=None)
    await callback.answer()
