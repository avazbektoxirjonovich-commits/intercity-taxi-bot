from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import BookingStatus, DriverStatus, SeatLocation, User
from app.i18n import t
from app.keyboards.passenger import message_reply_kb
from app.repositories import bookings as bookings_repo
from app.repositories import drivers as drivers_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.services import group_announcements

router = Router(name="driver_requests")


@router.callback_query(F.data.startswith("booking_accept:"))
async def accept_booking(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking or booking.status != BookingStatus.PENDING:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    trip = await trips_repo.get_trip(session, booking.trip_id)
    if not trip or trip.driver_id != db_user.id:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    driver = await drivers_repo.get_driver(session, trip.driver_id)
    if not driver or driver.status != DriverStatus.APPROVED:
        await callback.answer(t(lang, "driver_blocked"), show_alert=True)
        return

    await bookings_repo.set_booking_status(session, booking_id, BookingStatus.ACCEPTED)
    passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
    passenger_lang = passenger.language.value

    await passenger_bot.send_message(
        booking.passenger_id,
        t(
            passenger_lang,
            "booking_accepted_passenger",
            driver_name=db_user.full_name,
            car_brand=driver.car_brand,
            car_model=driver.car_model,
            car_color=driver.car_color,
            plate=driver.plate_number,
            rating=db_user.rating_avg if db_user.rating_avg is not None else "—",
            phone=db_user.phone or "-",
        ),
        reply_markup=message_reply_kb(passenger_lang, booking.id, trip.driver_id),
    )
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer(t(lang, "btn_accept"))


@router.callback_query(F.data.startswith("booking_reject:"))
async def reject_booking(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking or booking.status != BookingStatus.PENDING:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    owning_trip = await trips_repo.get_trip(session, booking.trip_id)
    if not owning_trip or owning_trip.driver_id != db_user.id:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return

    await bookings_repo.set_booking_status(session, booking_id, BookingStatus.REJECTED)
    await trips_repo.release_seats(
        session, booking.trip_id, booking.seats_count, booking.seat_location == SeatLocation.FRONT
    )
    trip = await trips_repo.get_trip(session, booking.trip_id)
    await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
    passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
    await passenger_bot.send_message(booking.passenger_id, t(passenger.language.value, "booking_rejected_passenger"))
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer(t(lang, "btn_reject"))


@router.callback_query(F.data.startswith("booking_phone:"))
async def get_passenger_phone(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    booking_id = int(callback.data.split(":", 1)[1])
    booking = await bookings_repo.get_booking(session, booking_id)
    if not booking:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    owning_trip = await trips_repo.get_trip(session, booking.trip_id)
    if not owning_trip or owning_trip.driver_id != db_user.id:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
    await callback.message.answer(f"📞 {passenger.phone or '-'}")
    await callback.answer()
