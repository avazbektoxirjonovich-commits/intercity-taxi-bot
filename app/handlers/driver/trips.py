from datetime import date, timedelta

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import BookingStatus, DriverStatus, TripStatus, User
from app.i18n import t
from app.keyboards.cities import city_kb
from app.keyboards.common import driver_main_menu
from app.keyboards.driver import active_trip_kb, trip_review_kb
from app.keyboards.passenger import date_kb, rating_kb, slots_kb
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import drivers as drivers_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.services.timeslots import available_slots_for_day, slot_bounds
from app.states.driver import CreateTrip

router = Router(name="driver_trips")

CREATE_TRIP_TEXTS = {t("uz", "btn_create_trip"), t("ru", "btn_create_trip")}
ACTIVE_TRIP_TEXTS = {t("uz", "btn_my_active_trip"), t("ru", "btn_my_active_trip")}
REPEAT_TRIP_TEXTS = {t("uz", "btn_repeat_trip"), t("ru", "btn_repeat_trip")}
VIEW_PASSENGERS_TEXTS = {t("uz", "btn_view_passengers"), t("ru", "btn_view_passengers")}
START_TRIP_TEXTS = {t("uz", "btn_start_trip"), t("ru", "btn_start_trip")}
CANCEL_TRIP_TEXTS = {t("uz", "btn_cancel_trip"), t("ru", "btn_cancel_trip")}
FINISH_TRIP_TEXTS = {t("uz", "btn_finish_trip"), t("ru", "btn_finish_trip")}


async def _require_approved_driver(message: Message, session: AsyncSession, db_user: User, lang: str):
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver or driver.status != DriverStatus.APPROVED:
        await message.answer(t(lang, "not_a_driver_yet"))
        return None
    return driver


async def _route_label(session: AsyncSession, lang: str, from_city_id: int, to_city_id: int) -> str:
    from_city = await cities_repo.get_city(session, from_city_id)
    to_city = await cities_repo.get_city(session, to_city_id)
    return f"{from_city.name(lang)} → {to_city.name(lang)}"


@router.message(F.text.in_(CREATE_TRIP_TEXTS))
async def start_create_trip(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    driver = await _require_approved_driver(message, session, db_user, lang)
    if not driver:
        return
    existing = await trips_repo.get_active_driver_trip(session, db_user.id)
    if existing:
        await message.answer(t(lang, "trip_already_active"))
        return
    cities = await cities_repo.list_cities(session)
    if len(cities) < 2:
        await message.answer(t(lang, "not_enough_cities"))
        return
    await state.set_state(CreateTrip.choosing_from_city)
    await message.answer(t(lang, "choose_from_city"), reply_markup=city_kb(lang, cities, "from_city"))


@router.callback_query(CreateTrip.choosing_from_city, F.data.startswith("from_city:"))
async def ct_choose_from_city(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    from_city_id = int(callback.data.split(":", 1)[1])
    cities = await cities_repo.list_cities(session)
    await state.update_data(from_city_id=from_city_id)
    await state.set_state(CreateTrip.choosing_to_city)
    await callback.message.edit_text(t(lang, "choose_to_city"), reply_markup=city_kb(lang, cities, "to_city", exclude_id=from_city_id))
    await callback.answer()


@router.callback_query(CreateTrip.choosing_to_city, F.data.startswith("to_city:"))
async def ct_choose_to_city(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    to_city_id = int(callback.data.split(":", 1)[1])
    await state.update_data(to_city_id=to_city_id)
    await state.set_state(CreateTrip.choosing_date)
    await callback.message.edit_text(t(lang, "choose_date"), reply_markup=date_kb(lang))
    await callback.answer()


async def _show_create_slots(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext, day: date) -> None:
    data = await state.get_data()
    from_city_id, to_city_id = data["from_city_id"], data["to_city_id"]
    enabled_hours = await pricing_repo.enabled_slot_hours(session)
    hours = available_slots_for_day(day, enabled_hours)
    if not hours:
        await callback.message.edit_text(t(lang, "no_slots_available"))
        return
    counts = []
    for hour in hours:
        start, end = slot_bounds(day, hour)
        count = await trips_repo.count_open_trips_in_slot(session, from_city_id, to_city_id, start, end)
        counts.append((hour, count))
    await state.update_data(trip_day=day.isoformat())
    await state.set_state(CreateTrip.choosing_slot)
    await callback.message.edit_text(t(lang, "ask_trip_time"), reply_markup=slots_kb(counts))


@router.callback_query(CreateTrip.choosing_date, F.data == "date:today")
async def ct_date_today(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await _show_create_slots(callback, session, lang, state, date.today())
    await callback.answer()


@router.callback_query(CreateTrip.choosing_date, F.data == "date:tomorrow")
async def ct_date_tomorrow(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await _show_create_slots(callback, session, lang, state, date.today() + timedelta(days=1))
    await callback.answer()


@router.callback_query(CreateTrip.choosing_slot, F.data.startswith("slot:"))
async def ct_choose_slot(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    hour = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    await state.update_data(slot_hour=hour)
    suggested = await pricing_repo.current_price(session, data["from_city_id"], data["to_city_id"])
    await state.update_data(suggested_price=suggested)
    await state.set_state(CreateTrip.entering_price)
    await callback.message.edit_text(t(lang, "ask_trip_price", suggested=f"{suggested:,}".replace(",", " ")))
    await callback.answer()


@router.message(CreateTrip.entering_price, F.text)
async def ct_enter_price(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    digits = message.text.replace(" ", "").replace(",", "")
    if not digits.isdigit():
        await message.answer(t(lang, "ask_trip_price", suggested=""))
        return
    price = int(digits)
    data = await state.get_data()
    day = date.fromisoformat(data["trip_day"])
    hour = data["slot_hour"]
    start, _ = slot_bounds(day, hour)
    await state.update_data(price=price)
    await state.set_state(CreateTrip.reviewing)
    route_label = await _route_label(session, lang, data["from_city_id"], data["to_city_id"])
    await message.answer(
        t(
            lang,
            "trip_review",
            direction=route_label,
            time=start.strftime("%d.%m %H:%M"),
            price=f"{price:,}".replace(",", " "),
            seats="-",
        ),
        reply_markup=trip_review_kb(lang),
    )


@router.callback_query(CreateTrip.reviewing, F.data == "trip_confirm")
async def ct_confirm(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    data = await state.get_data()
    driver = await drivers_repo.get_driver(session, db_user.id)
    day = date.fromisoformat(data["trip_day"])
    start, _ = slot_bounds(day, data["slot_hour"])
    await trips_repo.create_trip(
        session,
        driver_id=db_user.id,
        from_city_id=data["from_city_id"],
        to_city_id=data["to_city_id"],
        departure_time=start,
        price_per_seat=data["price"],
        seats_total=driver.seats_total,
    )
    await state.clear()
    await callback.message.edit_text(t(lang, "trip_created"))
    await callback.message.answer(t(lang, "main_menu_driver"), reply_markup=active_trip_kb(lang))
    await callback.answer()


@router.callback_query(CreateTrip.reviewing, F.data == "trip_edit")
async def ct_edit(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.set_state(CreateTrip.entering_price)
    await callback.message.edit_text(t(lang, "ask_trip_price", suggested=""))
    await callback.answer()


@router.message(F.text.in_(REPEAT_TRIP_TEXTS))
async def repeat_trip(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    driver = await _require_approved_driver(message, session, db_user, lang)
    if not driver:
        return
    existing = await trips_repo.get_active_driver_trip(session, db_user.id)
    if existing:
        await message.answer(t(lang, "trip_already_active"))
        return
    last = await trips_repo.get_last_driver_trip(session, db_user.id)
    if not last:
        await message.answer(t(lang, "no_trips_found"))
        return
    now = last.departure_time
    await trips_repo.create_trip(
        session,
        driver_id=db_user.id,
        from_city_id=last.from_city_id,
        to_city_id=last.to_city_id,
        departure_time=now + timedelta(days=1),
        price_per_seat=last.price_per_seat,
        seats_total=driver.seats_total,
    )
    await message.answer(t(lang, "trip_created"), reply_markup=active_trip_kb(lang))


@router.message(F.text.in_(ACTIVE_TRIP_TEXTS))
async def view_active_trip(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    route_label = await _route_label(session, lang, trip.from_city_id, trip.to_city_id)
    await message.answer(
        t(lang, "trip_review", direction=route_label, time=trip.departure_time.strftime("%d.%m %H:%M"), price=trip.price_per_seat, seats=trip.seats_available),
        reply_markup=active_trip_kb(lang),
    )


@router.message(F.text.in_(VIEW_PASSENGERS_TEXTS))
async def view_passengers(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    if not accepted:
        await message.answer(t(lang, "no_active_trips"))
        return
    for booking in accepted:
        await message.answer(
            f"👤 {booking.pickup_address} → {booking.dropoff_address}\n"
            f"🧭 {booking.seats_count} joy"
        )


@router.message(F.text.in_(START_TRIP_TEXTS))
async def start_trip(message: Message, session: AsyncSession, db_user: User, lang: str, bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip or trip.status != TripStatus.OPEN:
        await message.answer(t(lang, "no_active_trips"))
        return
    await trips_repo.start_trip(session, trip.id)
    await message.answer(t(lang, "ask_send_location_share"))

    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    for booking in accepted:
        passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
        try:
            await bot.send_message(booking.passenger_id, t(passenger.language.value, "trip_started"))
        except Exception:
            continue


@router.message(F.text.in_(CANCEL_TRIP_TEXTS))
async def cancel_trip(message: Message, session: AsyncSession, db_user: User, lang: str, bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    bookings = await bookings_repo.bookings_for_trip(session, trip.id)
    await trips_repo.cancel_trip(session, trip.id)
    for booking in bookings:
        if booking.status in (BookingStatus.PENDING, BookingStatus.ACCEPTED):
            passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
            try:
                await bot.send_message(booking.passenger_id, t(passenger.language.value, "trip_cancelled_notify_passengers"))
            except Exception:
                continue
            await bookings_repo.set_booking_status(session, booking.id, BookingStatus.CANCELLED)
    await message.answer(t(lang, "cancel_free"), reply_markup=driver_main_menu(lang))


@router.message(F.text.in_(FINISH_TRIP_TEXTS))
async def finish_trip(message: Message, session: AsyncSession, db_user: User, lang: str, bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    await trips_repo.complete_trip(session, trip.id)
    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    for booking in accepted:
        await bookings_repo.set_booking_status(session, booking.id, BookingStatus.COMPLETED)
        passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
        passenger_lang = passenger.language.value
        try:
            await bot.send_message(booking.passenger_id, t(passenger_lang, "trip_completed_passenger"))
            await bot.send_message(booking.passenger_id, t(passenger_lang, "rate_trip_prompt"), reply_markup=rating_kb(trip.id))
        except Exception:
            continue
    await message.answer(t(lang, "trip_finished_driver"), reply_markup=driver_main_menu(lang))
