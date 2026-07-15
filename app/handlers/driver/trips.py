from datetime import date, datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import BookingStatus, DriverStatus, TripStatus, User
from app.i18n import t
from app.keyboards.cities import city_kb
from app.keyboards.common import driver_main_menu
from app.keyboards.driver import active_trip_kb, passenger_contact_kb, seats_adjust_kb, trip_review_kb
from app.keyboards.passenger import date_kb, rating_kb, slots_kb, tracking_kb
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import drivers as drivers_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.services import group_announcements
from app.services import group_leads as group_leads_service
from app.services.timeslots import available_slots_for_day, slot_bounds
from app.states.driver import CreateTrip

router = Router(name="driver_trips")

# A driver who rapid-fires create→cancel→create posts a brand-new photo announcement
# to the group each time (each is a distinct message, not an edit) — with no gap
# between them this reads as spam to everyone else in the group.
TRIP_CREATE_COOLDOWN_MINUTES = 5

CREATE_TRIP_TEXTS = {t("uz", "btn_create_trip"), t("ru", "btn_create_trip")}
ACTIVE_TRIP_TEXTS = {t("uz", "btn_my_active_trip"), t("ru", "btn_my_active_trip")}
REPEAT_TRIP_TEXTS = {t("uz", "btn_repeat_trip"), t("ru", "btn_repeat_trip")}
VIEW_PASSENGERS_TEXTS = {t("uz", "btn_view_passengers"), t("ru", "btn_view_passengers")}
START_TRIP_TEXTS = {t("uz", "btn_start_trip"), t("ru", "btn_start_trip")}
CANCEL_TRIP_TEXTS = {t("uz", "btn_cancel_trip"), t("ru", "btn_cancel_trip")}
FINISH_TRIP_TEXTS = {t("uz", "btn_finish_trip"), t("ru", "btn_finish_trip")}


async def _require_approved_driver(message: Message, session: AsyncSession, db_user: User, lang: str):
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver:
        await message.answer(t(lang, "not_a_driver_yet"))
        return None
    if driver.status == DriverStatus.BLOCKED:
        await message.answer(t(lang, "driver_blocked"))
        return None
    if driver.status == DriverStatus.PENDING:
        await message.answer(t(lang, "driver_pending"))
        return None
    return driver


async def _route_label(session: AsyncSession, lang: str, from_city_id: int, to_city_id: int) -> str:
    from_city = await cities_repo.get_city(session, from_city_id)
    to_city = await cities_repo.get_city(session, to_city_id)
    return f"{from_city.name(lang)} → {to_city.name(lang)}"


async def _blocked_by_cooldown(message: Message, session: AsyncSession, db_user: User, lang: str) -> bool:
    last = await trips_repo.get_last_driver_trip(session, db_user.id)
    if not last:
        return False
    # created_at is DB-side func.now(), which SQLite evaluates in UTC — compare
    # against UTC here, or a non-UTC server clock makes `elapsed` always look bigger
    # (or smaller) than it really is and the cooldown silently stops blocking anyone.
    elapsed = datetime.utcnow() - last.created_at
    remaining = timedelta(minutes=TRIP_CREATE_COOLDOWN_MINUTES) - elapsed
    if remaining <= timedelta(0):
        return False
    await message.answer(t(lang, "trip_create_cooldown", minutes=max(1, round(remaining.total_seconds() / 60))))
    return True


@router.message(F.text.in_(CREATE_TRIP_TEXTS))
async def start_create_trip(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    driver = await _require_approved_driver(message, session, db_user, lang)
    if not driver:
        return
    existing = await trips_repo.get_active_driver_trip(session, db_user.id)
    if existing:
        await message.answer(t(lang, "trip_already_active"))
        return
    if await _blocked_by_cooldown(message, session, db_user, lang):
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


@router.callback_query(CreateTrip.choosing_date, F.data == "date:now")
async def ct_date_now(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    """The shared date_kb keyboard also offers a 'right now' option (used by the
    passenger search flow) — it used to have no handler on the driver side at all,
    so tapping it was a dead end with no feedback."""
    departure = datetime.now() + timedelta(minutes=10)
    data = await state.get_data()
    suggested = await pricing_repo.current_price(session, data["from_city_id"], data["to_city_id"])
    await state.update_data(departure_override=departure.isoformat(), suggested_price=suggested)
    await state.set_state(CreateTrip.entering_price)
    await callback.message.edit_text(t(lang, "ask_trip_price", suggested=f"{suggested:,}".replace(",", " ")))
    await callback.answer()


def _resolve_departure(data: dict) -> datetime:
    if "departure_override" in data:
        return datetime.fromisoformat(data["departure_override"])
    day = date.fromisoformat(data["trip_day"])
    start, _ = slot_bounds(day, data["slot_hour"])
    return start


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
async def ct_enter_price(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    digits = message.text.replace(" ", "").replace(",", "")
    if not digits.isdigit() or int(digits) <= 0:
        await message.answer(t(lang, "ask_trip_price", suggested=""))
        return
    price = int(digits)
    await state.update_data(price=price)
    driver = await drivers_repo.get_driver(session, db_user.id)
    await state.set_state(CreateTrip.entering_seats)
    await message.answer(t(lang, "ask_trip_seats", max=driver.seats_total))


@router.message(CreateTrip.entering_seats, F.text)
async def ct_enter_seats(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not message.text.isdigit() or not (1 <= int(message.text) <= driver.seats_total):
        await message.answer(t(lang, "ask_trip_seats", max=driver.seats_total))
        return
    seats = int(message.text)
    data = await state.update_data(seats_available=seats)
    start = _resolve_departure(data)
    await state.set_state(CreateTrip.reviewing)
    route_label = await _route_label(session, lang, data["from_city_id"], data["to_city_id"])
    await message.answer(
        t(
            lang,
            "trip_review",
            direction=route_label,
            time=start.strftime("%d.%m %H:%M"),
            price=f"{data['price']:,}".replace(",", " "),
            seats=seats,
        ),
        reply_markup=trip_review_kb(lang),
    )


@router.callback_query(CreateTrip.reviewing, F.data == "trip_confirm")
async def ct_confirm(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, state: FSMContext, passenger_bot: Bot, driver_bot: Bot) -> None:
    data = await state.get_data()
    driver = await drivers_repo.get_driver(session, db_user.id)
    start = _resolve_departure(data)
    if start <= datetime.now():
        await callback.answer(t(lang, "trip_time_in_past"), show_alert=True)
        await state.set_state(CreateTrip.choosing_date)
        await callback.message.edit_text(t(lang, "choose_date"), reply_markup=date_kb(lang))
        return
    trip = await trips_repo.create_trip(
        session,
        driver_id=db_user.id,
        from_city_id=data["from_city_id"],
        to_city_id=data["to_city_id"],
        departure_time=start,
        price_per_seat=data["price"],
        seats_total=data.get("seats_available", driver.seats_total),
    )
    await state.clear()
    await callback.message.edit_text(t(lang, "trip_created"))
    await callback.message.answer(t(lang, "main_menu_driver"), reply_markup=active_trip_kb(lang))
    await callback.answer()
    await group_announcements.announce_trip(passenger_bot, session, trip, driver, db_user)
    await group_leads_service.notify_driver_of_pending_leads(driver_bot, session, trip, db_user)


@router.callback_query(CreateTrip.reviewing, F.data == "trip_edit")
async def ct_edit(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.set_state(CreateTrip.entering_price)
    await callback.message.edit_text(t(lang, "ask_trip_price", suggested=""))
    await callback.answer()


@router.message(F.text.in_(REPEAT_TRIP_TEXTS))
async def repeat_trip(message: Message, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot, driver_bot: Bot) -> None:
    driver = await _require_approved_driver(message, session, db_user, lang)
    if not driver:
        return
    existing = await trips_repo.get_active_driver_trip(session, db_user.id)
    if existing:
        await message.answer(t(lang, "trip_already_active"))
        return
    if await _blocked_by_cooldown(message, session, db_user, lang):
        return
    last = await trips_repo.get_last_driver_trip(session, db_user.id)
    if not last:
        await message.answer(t(lang, "no_trips_found"))
        return
    # last.departure_time may be days/weeks old if the driver hasn't posted a trip in a
    # while — walk forward a day at a time (preserving time-of-day) until it's actually
    # in the future, instead of blindly adding one day and risking a past departure that
    # the scheduler would silently auto-cancel with no explanation.
    departure = last.departure_time + timedelta(days=1)
    now = datetime.now()
    while departure <= now:
        departure += timedelta(days=1)
    trip = await trips_repo.create_trip(
        session,
        driver_id=db_user.id,
        from_city_id=last.from_city_id,
        to_city_id=last.to_city_id,
        departure_time=departure,
        price_per_seat=last.price_per_seat,
        seats_total=min(last.seats_total, driver.seats_total),
    )
    await message.answer(t(lang, "trip_created"), reply_markup=active_trip_kb(lang))
    await group_announcements.announce_trip(passenger_bot, session, trip, driver, db_user)
    await group_leads_service.notify_driver_of_pending_leads(driver_bot, session, trip, db_user)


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
    if trip.status == TripStatus.OPEN:
        await message.answer(t(lang, "ask_seats_adjust"), reply_markup=seats_adjust_kb(trip.id, trip.seats_available, trip.seats_total))


@router.callback_query(F.data == "trip_seats_noop")
async def trip_seats_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("trip_seats:"))
async def adjust_trip_seats(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot) -> None:
    _, trip_id_s, delta_s = callback.data.split(":")
    trip_id, delta = int(trip_id_s), int(delta_s)
    trip = await trips_repo.get_trip(session, trip_id)
    if not trip or trip.driver_id != db_user.id or trip.status != TripStatus.OPEN:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver or driver.status != DriverStatus.APPROVED:
        await callback.answer(t(lang, "driver_blocked"), show_alert=True)
        return
    new_available = trip.seats_available + delta
    if new_available < 0 or new_available > trip.seats_total:
        await callback.answer()
        return
    await trips_repo.set_seats_available(session, trip_id, new_available)
    trip = await trips_repo.get_trip(session, trip_id)
    await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
    await callback.message.edit_reply_markup(reply_markup=seats_adjust_kb(trip.id, trip.seats_available, trip.seats_total))
    await callback.answer()


@router.message(F.text.in_(VIEW_PASSENGERS_TEXTS))
async def view_passengers(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    if not accepted:
        await message.answer(t(lang, "no_accepted_passengers"))
        return
    for booking in accepted:
        passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
        await message.answer(
            t(
                lang,
                "driver_passenger_entry",
                pickup=booking.pickup_address,
                dropoff=booking.dropoff_address,
                seats=booking.seats_count,
                phone=passenger.phone or "-",
            ),
            reply_markup=passenger_contact_kb(lang, booking.id, booking.passenger_id),
        )


@router.message(F.text.in_(START_TRIP_TEXTS))
async def start_trip(message: Message, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip or trip.status != TripStatus.OPEN:
        await message.answer(t(lang, "no_active_trips"))
        return
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver or driver.status != DriverStatus.APPROVED:
        await message.answer(t(lang, "driver_blocked"))
        return
    await trips_repo.start_trip(session, trip.id)
    trip = await trips_repo.get_trip(session, trip.id)
    await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
    await message.answer(t(lang, "ask_send_location_share"))

    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    for booking in accepted:
        passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
        passenger_lang = passenger.language.value
        try:
            await passenger_bot.send_message(
                booking.passenger_id,
                t(passenger_lang, "trip_started"),
                reply_markup=tracking_kb(passenger_lang, trip.id),
            )
        except Exception:
            continue


@router.message(F.text.in_(CANCEL_TRIP_TEXTS))
async def cancel_trip(message: Message, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    bookings = await bookings_repo.bookings_for_trip(session, trip.id)
    await trips_repo.cancel_trip(session, trip.id)
    trip = await trips_repo.get_trip(session, trip.id)
    await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
    for booking in bookings:
        if booking.status in (BookingStatus.PENDING, BookingStatus.ACCEPTED):
            passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
            try:
                await passenger_bot.send_message(booking.passenger_id, t(passenger.language.value, "trip_cancelled_notify_passengers"))
            except Exception:
                continue
            await bookings_repo.set_booking_status(session, booking.id, BookingStatus.CANCELLED)
    await message.answer(t(lang, "cancel_free"), reply_markup=driver_main_menu(lang))


@router.message(F.text.in_(FINISH_TRIP_TEXTS))
async def finish_trip(message: Message, session: AsyncSession, db_user: User, lang: str, passenger_bot: Bot) -> None:
    trip = await trips_repo.get_active_driver_trip(session, db_user.id)
    if not trip:
        await message.answer(t(lang, "no_active_trips"))
        return
    await trips_repo.complete_trip(session, trip.id)
    trip = await trips_repo.get_trip(session, trip.id)
    await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
    accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
    for booking in accepted:
        await bookings_repo.set_booking_status(session, booking.id, BookingStatus.COMPLETED)
        passenger = await users_repo.get_or_create_user(session, booking.passenger_id, "")
        passenger_lang = passenger.language.value
        try:
            await passenger_bot.send_message(booking.passenger_id, t(passenger_lang, "trip_completed_passenger"))
            await passenger_bot.send_message(booking.passenger_id, t(passenger_lang, "rate_trip_prompt"), reply_markup=rating_kb(trip.id))
        except Exception:
            continue
    await message.answer(t(lang, "trip_finished_driver"), reply_markup=driver_main_menu(lang))
