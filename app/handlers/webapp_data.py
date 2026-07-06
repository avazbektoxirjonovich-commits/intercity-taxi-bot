import json

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    GenderPreference,
    LuggageType,
    SeatLocation,
    User,
)
from app.i18n import t
from app.keyboards.driver import new_booking_kb
from app.repositories import bookings as bookings_repo
from app.repositories import cargo as cargo_repo
from app.repositories import drivers as drivers_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.states.driver import CreateTrip

router = Router(name="webapp_data")


@router.message(F.web_app_data)
async def handle_webapp_data(message: Message, session: AsyncSession, db_user: User, lang: str, bot: Bot, state: FSMContext) -> None:
    try:
        payload = json.loads(message.web_app_data.data)
    except (ValueError, AttributeError):
        await message.answer(t(lang, "generic_error"))
        return

    handler = {
        "passenger_booking": _handle_passenger_booking,
        "cargo_request": _handle_cargo_request,
        "driver_slot_pick": _handle_driver_slot_pick,
    }.get(payload.get("type"))

    if handler is None:
        await message.answer(t(lang, "generic_error"))
        return
    await handler(message, session, db_user, lang, bot, payload, state)


async def _handle_passenger_booking(message, session, db_user, lang, bot, payload, state) -> None:
    trip_id = payload["trip_id"]
    seats_count = int(payload.get("seats_count", 1))
    seat_location = SeatLocation(payload.get("seat_location", "any"))
    wants_front = seat_location == SeatLocation.FRONT

    ok = await trips_repo.try_book_seats(session, trip_id, seats_count, wants_front)
    if not ok:
        await message.answer(t(lang, "no_trips_found"))
        return

    booking = await bookings_repo.create_booking(
        session,
        trip_id=trip_id,
        passenger_id=db_user.id,
        seats_count=seats_count,
        seat_location=seat_location,
        luggage_type=LuggageType(payload.get("luggage_type", "normal")),
        gender_preference=GenderPreference(payload.get("gender_preference", "any")),
        pickup_address=payload.get("pickup_address", ""),
        pickup_lat=payload.get("pickup_lat"),
        pickup_lng=payload.get("pickup_lng"),
        dropoff_address=payload.get("dropoff_address", ""),
        dropoff_lat=payload.get("dropoff_lat"),
        dropoff_lng=payload.get("dropoff_lng"),
    )

    trip = await trips_repo.get_trip(session, trip_id)
    driver_user = await users_repo.get_or_create_user(session, trip.driver_id, "")
    driver_lang = driver_user.language.value
    luggage_key = "luggage_trunk" if booking.luggage_type == LuggageType.NEEDS_TRUNK else f"luggage_{booking.luggage_type.value}"
    text = t(
        driver_lang,
        "new_booking_driver",
        pickup=booking.pickup_address,
        dropoff=booking.dropoff_address,
        seats=booking.seats_count,
        seat_location=t(driver_lang, f"seat_{booking.seat_location.value}"),
        luggage=t(driver_lang, luggage_key),
    )
    await bot.send_message(trip.driver_id, text, reply_markup=new_booking_kb(driver_lang, booking.id, db_user.id))
    await message.answer(t(lang, "booking_sent"))


async def _handle_cargo_request(message, session, db_user, lang, bot, payload, state) -> None:
    cargo = await cargo_repo.create_cargo_request(
        session,
        sender_id=db_user.id,
        from_city_id=payload["from_city_id"],
        to_city_id=payload["to_city_id"],
        description=payload.get("description", ""),
        weight_kg=payload.get("weight_kg"),
        photo_file_id=None,
        pickup_address=payload.get("pickup_address", ""),
        pickup_lat=payload.get("pickup_lat"),
        pickup_lng=payload.get("pickup_lng"),
        dropoff_address=payload.get("dropoff_address", ""),
        dropoff_lat=payload.get("dropoff_lat"),
        dropoff_lng=payload.get("dropoff_lng"),
        sender_phone=payload.get("sender_phone", ""),
        receiver_phone=payload.get("receiver_phone", ""),
    )
    await message.answer(t(lang, "cargo_created"))

    from app.keyboards.driver import cargo_offer_kb

    trips = await trips_repo.search_trips(
        session,
        cargo.from_city_id,
        cargo.to_city_id,
        cargo.created_at,
        cargo.created_at.replace(year=cargo.created_at.year + 1),
        min_seats=0,
    )
    notified = set()
    for trip in trips:
        if trip.driver_id in notified:
            continue
        notified.add(trip.driver_id)
        driver_user = await users_repo.get_or_create_user(session, trip.driver_id, "")
        driver_lang = driver_user.language.value
        text = t(
            driver_lang,
            "cargo_new_request_driver",
            description=cargo.description,
            weight=cargo.weight_kg or "-",
            pickup=cargo.pickup_address,
            dropoff=cargo.dropoff_address,
        )
        try:
            await bot.send_message(trip.driver_id, text, reply_markup=cargo_offer_kb(driver_lang, cargo.id))
        except Exception:
            continue


async def _handle_driver_slot_pick(message, session, db_user, lang, bot, payload, state) -> None:
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver:
        await message.answer(t(lang, "not_a_driver_yet"))
        return
    existing = await trips_repo.get_active_driver_trip(session, db_user.id)
    if existing:
        await message.answer(t(lang, "trip_already_active"))
        return

    from_city_id, to_city_id = payload["from_city_id"], payload["to_city_id"]
    suggested = await pricing_repo.current_price(session, from_city_id, to_city_id)
    await state.update_data(from_city_id=from_city_id, to_city_id=to_city_id, trip_day=payload["day"], slot_hour=payload["hour"], suggested_price=suggested)
    await state.set_state(CreateTrip.entering_price)
    await message.answer(t(lang, "ask_trip_price", suggested=f"{suggested:,}".replace(",", " ")))
