from datetime import date, datetime, timedelta

import json

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    GenderPreference,
    LuggageType,
    SeatLocation,
    User,
)
from app.i18n import t
from app.keyboards.cities import city_kb
from app.keyboards.passenger import (
    address_choice_kb,
    booking_confirm_kb,
    date_kb,
    gender_pref_kb,
    luggage_kb,
    seat_location_kb,
    seats_count_kb,
    slots_kb,
    trip_card_kb,
)
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.services.timeslots import available_slots_for_day, slot_bounds, slot_label
from app.states.passenger import SearchTrip

router = Router(name="passenger_search")

SEARCH_BTN_TEXTS = {t("uz", "btn_search_trip"), t("ru", "btn_search_trip")}


@router.message(F.text.in_(SEARCH_BTN_TEXTS))
async def start_search(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await state.clear()
    cities = await cities_repo.list_cities(session)
    if len(cities) < 2:
        await message.answer(t(lang, "not_enough_cities"))
        return
    await state.set_state(SearchTrip.choosing_from_city)
    await message.answer(t(lang, "choose_from_city"), reply_markup=city_kb(lang, cities, "from_city"))


@router.callback_query(SearchTrip.choosing_from_city, F.data.startswith("from_city:"))
async def choose_from_city(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    from_city_id = int(callback.data.split(":", 1)[1])
    cities = await cities_repo.list_cities(session)
    await state.update_data(from_city_id=from_city_id)
    await state.set_state(SearchTrip.choosing_to_city)
    await callback.message.edit_text(t(lang, "choose_to_city"), reply_markup=city_kb(lang, cities, "to_city", exclude_id=from_city_id))
    await callback.answer()


@router.callback_query(SearchTrip.choosing_to_city, F.data.startswith("to_city:"))
async def choose_to_city(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    to_city_id = int(callback.data.split(":", 1)[1])
    await state.update_data(to_city_id=to_city_id)
    await state.set_state(SearchTrip.choosing_date)
    await callback.message.edit_text(t(lang, "choose_date"), reply_markup=date_kb(lang))
    await callback.answer()


async def _show_slots(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext, day: date) -> None:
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
    await state.update_data(search_day=day.isoformat())
    await state.set_state(SearchTrip.choosing_slot)
    await callback.message.edit_text(t(lang, "choose_time_slot", count=sum(c for _, c in counts)), reply_markup=slots_kb(counts))


@router.callback_query(SearchTrip.choosing_date, F.data == "date:today")
async def choose_date_today(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await _show_slots(callback, session, lang, state, date.today())
    await callback.answer()


@router.callback_query(SearchTrip.choosing_date, F.data == "date:tomorrow")
async def choose_date_tomorrow(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await _show_slots(callback, session, lang, state, date.today() + timedelta(days=1))
    await callback.answer()


async def _send_trip_cards(callback: CallbackQuery, session: AsyncSession, lang: str, trips: list) -> None:
    for trip in trips:
        result = await trips_repo.driver_with_user(session, trip.driver_id)
        if not result:
            continue
        driver, driver_user = result
        features = []
        if driver.has_ac:
            features.append("❄️")
        if driver.has_trunk:
            features.append("📦")
        if driver.has_child_seat:
            features.append("🧒")
        text = t(
            lang,
            "trip_card",
            driver_name=driver_user.full_name,
            rating=driver_user.rating_avg or "—",
            car_brand=driver.car_brand,
            car_model=driver.car_model,
            car_color=driver.car_color,
            plate=driver.plate_number,
            price=f"{trip.price_per_seat:,}".replace(",", " "),
            seats=trip.seats_available,
            features=" ".join(features),
            time=trip.departure_time.strftime("%d.%m %H:%M"),
        )
        await callback.message.answer(text, reply_markup=trip_card_kb(trip.id, lang))


@router.callback_query(SearchTrip.choosing_date, F.data == "date:now")
async def choose_date_now(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    now = datetime.now()
    window_start = now - timedelta(minutes=30)
    data = await state.get_data()
    trips = await trips_repo.search_trips(session, data["from_city_id"], data["to_city_id"], window_start, now)
    await state.set_state(SearchTrip.choosing_trip)
    if not trips:
        await callback.message.edit_text(t(lang, "no_trips_found"))
        await callback.answer()
        return
    await callback.message.edit_text(t(lang, "choose_time_slot", count=len(trips)))
    await _send_trip_cards(callback, session, lang, trips)
    await callback.answer()


@router.callback_query(SearchTrip.choosing_slot, F.data.startswith("slot:"))
async def choose_slot(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    hour = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    from_city_id, to_city_id = data["from_city_id"], data["to_city_id"]
    day = date.fromisoformat(data["search_day"])
    start, end = slot_bounds(day, hour)

    trips = await trips_repo.search_trips(session, from_city_id, to_city_id, start, end)
    await state.set_state(SearchTrip.choosing_trip)
    if trips:
        await callback.message.edit_text(f"{slot_label(hour)}")
        await _send_trip_cards(callback, session, lang, trips)
        await callback.answer()
        return

    alt_start = start - timedelta(hours=2)
    alt_end = end + timedelta(hours=2)
    alt_trips = await trips_repo.search_trips(session, from_city_id, to_city_id, alt_start, alt_end)
    if alt_trips:
        await callback.message.edit_text(t(lang, "alt_trips_found"))
        await _send_trip_cards(callback, session, lang, alt_trips)
    else:
        await callback.message.edit_text(t(lang, "no_trips_found"))
    await callback.answer()


@router.callback_query(SearchTrip.choosing_trip, F.data.startswith("trip:"))
async def choose_trip(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    trip_id = int(callback.data.split(":", 1)[1])
    trip = await trips_repo.get_trip(session, trip_id)
    if not trip or trip.seats_available < 1:
        await callback.answer(t(lang, "no_trips_found"), show_alert=True)
        return
    await state.update_data(trip_id=trip_id)
    await state.set_state(SearchTrip.choosing_seats)
    await callback.message.answer(t(lang, "ask_seats_count"), reply_markup=seats_count_kb())
    await callback.answer()


@router.callback_query(SearchTrip.choosing_seats, F.data.startswith("seats:"))
async def choose_seats(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    seats = int(callback.data.split(":", 1)[1])
    await state.update_data(seats_count=seats)
    await state.set_state(SearchTrip.choosing_seat_location)
    await callback.message.edit_text(t(lang, "ask_seat_location"), reply_markup=seat_location_kb(lang))
    await callback.answer()


@router.callback_query(SearchTrip.choosing_seat_location, F.data.startswith("seatloc:"))
async def choose_seat_location(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    loc = callback.data.split(":", 1)[1]
    await state.update_data(seat_location=loc)
    await state.set_state(SearchTrip.choosing_luggage)
    await callback.message.edit_text(t(lang, "ask_luggage"), reply_markup=luggage_kb(lang))
    await callback.answer()


@router.callback_query(SearchTrip.choosing_luggage, F.data.startswith("luggage:"))
async def choose_luggage(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    luggage = callback.data.split(":", 1)[1]
    await state.update_data(luggage_type=luggage)
    await state.set_state(SearchTrip.choosing_gender_pref)
    await callback.message.edit_text(t(lang, "ask_gender_pref"), reply_markup=gender_pref_kb(lang))
    await callback.answer()


@router.callback_query(SearchTrip.choosing_gender_pref, F.data.startswith("genderpref:"))
async def choose_gender_pref(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    pref = callback.data.split(":", 1)[1]
    await state.update_data(gender_preference=pref)
    await state.set_state(SearchTrip.choosing_pickup)
    await callback.message.edit_text(t(lang, "ask_pickup"), reply_markup=address_choice_kb(lang, "pickup"))
    await callback.answer()


@router.callback_query(F.data.startswith("addr:"))
async def choose_address_method(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    _, target, method = callback.data.split(":")
    if method == "gps":
        await callback.message.answer(t(lang, "btn_send_location"))
        await callback.answer()
        return
    if method == "type":
        next_state = SearchTrip.typing_pickup if target == "pickup" else SearchTrip.typing_dropoff
        await state.set_state(next_state)
        await callback.message.answer(t(lang, "type_address_prompt"))
        await callback.answer()
        return
    if method == "map":
        from app.config import settings

        url = f"{settings.WEBAPP_BASE_URL}/static/map_picker.html?target={target}"
        if url.startswith("https://"):
            kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_open_map"), web_app=WebAppInfo(url=url))]]
            )
            await callback.message.answer(t(lang, "btn_open_map"), reply_markup=kb)
        else:
            await callback.message.answer(t(lang, "map_not_available"))
        await callback.answer()
        return


async def _advance_after_pickup(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(SearchTrip.choosing_dropoff)
    await message.answer(t(lang, "ask_dropoff"), reply_markup=address_choice_kb(lang, "dropoff"))


async def _finalize_booking(message: Message, session: AsyncSession, db_user: User, lang: str, bot: Bot, state: FSMContext) -> None:
    data = await state.get_data()
    trip = await trips_repo.get_trip(session, data["trip_id"])
    if not trip:
        await message.answer(t(lang, "no_trips_found"))
        await state.clear()
        return
    result = await trips_repo.driver_with_user(session, trip.driver_id)
    driver, driver_user = result
    seat_location = data.get("seat_location", SeatLocation.ANY.value)
    text = t(
        lang,
        "booking_summary",
        driver_name=driver_user.full_name,
        car_brand=driver.car_brand,
        car_model=driver.car_model,
        time=trip.departure_time.strftime("%d.%m %H:%M"),
        seats=data.get("seats_count", 1),
        seat_location=t(lang, f"seat_{seat_location}"),
        price=f"{trip.price_per_seat * data.get('seats_count', 1):,}".replace(",", " "),
        pickup=data.get("pickup_address", "-"),
        dropoff=data.get("dropoff_address", "-"),
    )
    await state.set_state(SearchTrip.confirming)
    await message.answer(text, reply_markup=booking_confirm_kb(lang))


@router.message(SearchTrip.typing_pickup, F.text)
async def type_pickup(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(pickup_address=message.text)
    await _advance_after_pickup(message, lang, state)


@router.message(SearchTrip.typing_dropoff, F.text)
async def type_dropoff(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    await state.update_data(dropoff_address=message.text)
    await _finalize_booking(message, session, db_user, lang, bot, state)


@router.message(SearchTrip.choosing_pickup, F.location)
async def location_pickup(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(
        pickup_address="📍 GPS",
        pickup_lat=message.location.latitude,
        pickup_lng=message.location.longitude,
    )
    await _advance_after_pickup(message, lang, state)


@router.message(SearchTrip.choosing_pickup, F.web_app_data)
async def map_pick_pickup(message: Message, lang: str, state: FSMContext) -> None:
    data = json.loads(message.web_app_data.data)
    if data.get("type") != "address_pick":
        return
    await state.update_data(pickup_address=data["address"], pickup_lat=data["lat"], pickup_lng=data["lng"])
    await _advance_after_pickup(message, lang, state)


@router.message(SearchTrip.choosing_dropoff, F.web_app_data)
async def map_pick_dropoff(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    data = json.loads(message.web_app_data.data)
    if data.get("type") != "address_pick":
        return
    await state.update_data(dropoff_address=data["address"], dropoff_lat=data["lat"], dropoff_lng=data["lng"])
    await _finalize_booking(message, session, db_user, lang, bot, state)


@router.message(SearchTrip.choosing_dropoff, F.location)
async def location_dropoff(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    await state.update_data(
        dropoff_address="📍 GPS",
        dropoff_lat=message.location.latitude,
        dropoff_lng=message.location.longitude,
    )
    await _finalize_booking(message, session, db_user, lang, bot, state)


@router.callback_query(SearchTrip.confirming, F.data == "confirm_booking")
async def confirm_booking(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    trip_id = data["trip_id"]
    seats_count = data.get("seats_count", 1)
    seat_location = SeatLocation(data.get("seat_location", SeatLocation.ANY.value))
    wants_front = seat_location == SeatLocation.FRONT

    ok = await trips_repo.try_book_seats(session, trip_id, seats_count, wants_front)
    if not ok:
        await callback.answer(t(lang, "no_trips_found"), show_alert=True)
        await state.clear()
        return

    booking = await bookings_repo.create_booking(
        session,
        trip_id=trip_id,
        passenger_id=db_user.id,
        seats_count=seats_count,
        seat_location=seat_location,
        luggage_type=LuggageType(data.get("luggage_type", LuggageType.NORMAL.value)),
        gender_preference=GenderPreference(data.get("gender_preference", GenderPreference.ANY.value)),
        pickup_address=data.get("pickup_address", ""),
        pickup_lat=data.get("pickup_lat"),
        pickup_lng=data.get("pickup_lng"),
        dropoff_address=data.get("dropoff_address", ""),
        dropoff_lat=data.get("dropoff_lat"),
        dropoff_lng=data.get("dropoff_lng"),
    )

    trip = await trips_repo.get_trip(session, trip_id)
    driver_user = await users_repo.get_or_create_user(session, trip.driver_id, "")
    driver_lang = driver_user.language.value

    from app.keyboards.driver import new_booking_kb

    text = t(
        driver_lang,
        "new_booking_driver",
        pickup=booking.pickup_address,
        dropoff=booking.dropoff_address,
        seats=booking.seats_count,
        seat_location=t(driver_lang, f"seat_{booking.seat_location.value}"),
        luggage=t(driver_lang, f"luggage_{booking.luggage_type.value.replace('needs_trunk', 'trunk')}"),
    )
    await bot.send_message(trip.driver_id, text, reply_markup=new_booking_kb(driver_lang, booking.id, db_user.id))

    await callback.message.edit_text(t(lang, "booking_sent"))
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "cancel_flow")
async def cancel_flow(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(t(lang, "btn_cancel"))
    await callback.answer()
