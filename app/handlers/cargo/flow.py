import json

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.i18n import t
from app.keyboards.cities import city_kb
from app.keyboards.driver import cargo_offer_kb
from app.keyboards.passenger import address_choice_kb
from app.repositories import cargo as cargo_repo
from app.repositories import cities as cities_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.states.cargo import OfferCargoPrice, SendCargo

router = Router(name="cargo_flow")

SEND_PARCEL_TEXTS = {t("uz", "btn_send_parcel"), t("ru", "btn_send_parcel")}


def _skip_kb(lang: str, callback_data: str):
    b = InlineKeyboardBuilder()
    b.button(text=t(lang, "btn_skip"), callback_data=callback_data)
    return b.as_markup()


async def _open_map_picker(callback: CallbackQuery, lang: str, target: str) -> None:
    from app.config import settings

    url = f"{settings.WEBAPP_BASE_URL}/static/map_picker.html?target={target}"
    if url.startswith("https://"):
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_open_map"), web_app=WebAppInfo(url=url))]]
        )
        await callback.message.answer(t(lang, "btn_open_map"), reply_markup=kb)
    else:
        await callback.message.answer(t(lang, "map_not_available"))


@router.message(F.text.in_(SEND_PARCEL_TEXTS))
async def start_cargo(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await state.clear()
    cities = await cities_repo.list_cities(session)
    if len(cities) < 2:
        await message.answer(t(lang, "not_enough_cities"))
        return
    await state.set_state(SendCargo.choosing_from_city)
    await message.answer(t(lang, "choose_from_city"), reply_markup=city_kb(lang, cities, "cargo_from_city"))


@router.callback_query(SendCargo.choosing_from_city, F.data.startswith("cargo_from_city:"))
async def cargo_choose_from_city(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    from_city_id = int(callback.data.split(":", 1)[1])
    cities = await cities_repo.list_cities(session)
    await state.update_data(from_city_id=from_city_id)
    await state.set_state(SendCargo.choosing_to_city)
    await callback.message.edit_text(t(lang, "choose_to_city"), reply_markup=city_kb(lang, cities, "cargo_to_city", exclude_id=from_city_id))
    await callback.answer()


@router.callback_query(SendCargo.choosing_to_city, F.data.startswith("cargo_to_city:"))
async def cargo_choose_to_city(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    to_city_id = int(callback.data.split(":", 1)[1])
    await state.update_data(to_city_id=to_city_id)
    await state.set_state(SendCargo.entering_description)
    await callback.message.edit_text(t(lang, "cargo_ask_description"))
    await callback.answer()


@router.message(SendCargo.entering_description, F.text)
async def cargo_description(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(description=message.text)
    await state.set_state(SendCargo.entering_weight)
    await message.answer(t(lang, "cargo_ask_weight"), reply_markup=_skip_kb(lang, "cargo_skip:weight"))


@router.message(SendCargo.entering_weight, F.text)
async def cargo_weight(message: Message, lang: str, state: FSMContext) -> None:
    try:
        weight = float(message.text.replace(",", "."))
    except ValueError:
        weight = None
    await state.update_data(weight_kg=weight)
    await state.set_state(SendCargo.uploading_photo)
    await message.answer(t(lang, "cargo_ask_photo"), reply_markup=_skip_kb(lang, "cargo_skip:photo"))


@router.message(SendCargo.uploading_photo, F.photo)
async def cargo_photo(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(photo_file_id=message.photo[-1].file_id)
    await _ask_pickup(message, lang, state)


async def _ask_pickup(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(SendCargo.choosing_pickup)
    await message.answer(t(lang, "cargo_ask_pickup"), reply_markup=address_choice_kb(lang, "pickup"))


@router.callback_query(F.data == "cargo_skip:weight")
async def cargo_skip_weight(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.update_data(weight_kg=None)
    await state.set_state(SendCargo.uploading_photo)
    await callback.message.edit_text(t(lang, "cargo_ask_photo"), reply_markup=_skip_kb(lang, "cargo_skip:photo"))
    await callback.answer()


@router.callback_query(F.data == "cargo_skip:photo")
async def cargo_skip_photo(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.update_data(photo_file_id=None)
    await state.set_state(SendCargo.choosing_pickup)
    await callback.message.edit_text(t(lang, "cargo_ask_pickup"), reply_markup=address_choice_kb(lang, "pickup"))
    await callback.answer()


@router.callback_query(SendCargo.choosing_pickup, F.data.startswith("addr:pickup:"))
async def cargo_pickup_method(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    method = callback.data.split(":")[2]
    if method == "type":
        await state.set_state(SendCargo.typing_pickup)
        await callback.message.answer(t(lang, "type_address_prompt"))
    elif method == "gps":
        await callback.message.answer(t(lang, "btn_send_location"))
    elif method == "map":
        await _open_map_picker(callback, lang, "pickup")
    await callback.answer()


@router.message(SendCargo.choosing_pickup, F.web_app_data)
async def cargo_map_pick_pickup(message: Message, lang: str, state: FSMContext) -> None:
    data = json.loads(message.web_app_data.data)
    if data.get("type") != "address_pick":
        return
    await state.update_data(pickup_address=data["address"], pickup_lat=data["lat"], pickup_lng=data["lng"])
    await _ask_dropoff(message, lang, state)


@router.message(SendCargo.typing_pickup, F.text)
async def cargo_type_pickup(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(pickup_address=message.text)
    await _ask_dropoff(message, lang, state)


@router.message(SendCargo.choosing_pickup, F.location)
async def cargo_location_pickup(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(pickup_address="📍 GPS", pickup_lat=message.location.latitude, pickup_lng=message.location.longitude)
    await _ask_dropoff(message, lang, state)


async def _ask_dropoff(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(SendCargo.choosing_dropoff)
    await message.answer(t(lang, "cargo_ask_dropoff"), reply_markup=address_choice_kb(lang, "dropoff"))


@router.callback_query(SendCargo.choosing_dropoff, F.data.startswith("addr:dropoff:"))
async def cargo_dropoff_method(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    method = callback.data.split(":")[2]
    if method == "type":
        await state.set_state(SendCargo.typing_dropoff)
        await callback.message.answer(t(lang, "type_address_prompt"))
    elif method == "gps":
        await callback.message.answer(t(lang, "btn_send_location"))
    elif method == "map":
        await _open_map_picker(callback, lang, "dropoff")
    await callback.answer()


@router.message(SendCargo.choosing_dropoff, F.web_app_data)
async def cargo_map_pick_dropoff(message: Message, lang: str, state: FSMContext) -> None:
    data = json.loads(message.web_app_data.data)
    if data.get("type") != "address_pick":
        return
    await state.update_data(dropoff_address=data["address"], dropoff_lat=data["lat"], dropoff_lng=data["lng"])
    await _ask_sender_phone(message, lang, state)


@router.message(SendCargo.typing_dropoff, F.text)
async def cargo_type_dropoff(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(dropoff_address=message.text)
    await _ask_sender_phone(message, lang, state)


@router.message(SendCargo.choosing_dropoff, F.location)
async def cargo_location_dropoff(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(dropoff_address="📍 GPS", dropoff_lat=message.location.latitude, dropoff_lng=message.location.longitude)
    await _ask_sender_phone(message, lang, state)


async def _ask_sender_phone(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(SendCargo.entering_sender_phone)
    await message.answer(t(lang, "cargo_ask_sender_phone"))


@router.message(SendCargo.entering_sender_phone, F.text | F.contact)
async def cargo_sender_phone(message: Message, lang: str, state: FSMContext) -> None:
    phone = message.contact.phone_number if message.contact else message.text
    await state.update_data(sender_phone=phone)
    await state.set_state(SendCargo.entering_receiver_phone)
    await message.answer(t(lang, "cargo_ask_receiver_phone"))


@router.message(SendCargo.entering_receiver_phone, F.text | F.contact)
async def cargo_receiver_phone(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    phone = message.contact.phone_number if message.contact else message.text
    data = await state.get_data()

    cargo = await cargo_repo.create_cargo_request(
        session,
        sender_id=db_user.id,
        from_city_id=data["from_city_id"],
        to_city_id=data["to_city_id"],
        description=data["description"],
        weight_kg=data.get("weight_kg"),
        photo_file_id=data.get("photo_file_id"),
        pickup_address=data.get("pickup_address", ""),
        pickup_lat=data.get("pickup_lat"),
        pickup_lng=data.get("pickup_lng"),
        dropoff_address=data.get("dropoff_address", ""),
        dropoff_lat=data.get("dropoff_lat"),
        dropoff_lng=data.get("dropoff_lng"),
        sender_phone=data.get("sender_phone", ""),
        receiver_phone=phone,
    )
    await state.clear()
    await message.answer(
        t(
            lang,
            "cargo_review",
            description=cargo.description,
            weight=cargo.weight_kg or "-",
            pickup=cargo.pickup_address,
            dropoff=cargo.dropoff_address,
            sender_phone=cargo.sender_phone,
            receiver_phone=cargo.receiver_phone,
        )
    )
    await message.answer(t(lang, "cargo_created"))

    # Notify drivers with an open trip on this route.
    trips = await trips_repo.search_trips(
        session,
        cargo.from_city_id,
        cargo.to_city_id,
        cargo.created_at,
        cargo.created_at.replace(year=cargo.created_at.year + 1),
        min_seats=0,
    )
    notified_drivers = set()
    for trip in trips:
        if trip.driver_id in notified_drivers:
            continue
        notified_drivers.add(trip.driver_id)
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


@router.callback_query(F.data.startswith("cargo_offer:"))
async def cargo_offer_start(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    cargo_id = int(callback.data.split(":", 1)[1])
    await state.update_data(cargo_id=cargo_id)
    await state.set_state(OfferCargoPrice.entering_price)
    await callback.message.answer(t(lang, "ask_cargo_offer_price"))
    await callback.answer()


@router.message(OfferCargoPrice.entering_price, F.text)
async def cargo_offer_price(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    digits = message.text.replace(" ", "")
    if not digits.isdigit():
        await message.answer(t(lang, "ask_cargo_offer_price"))
        return
    price = int(digits)
    data = await state.get_data()
    cargo_id = data["cargo_id"]
    await cargo_repo.offer_cargo_price(session, cargo_id, db_user.id, price)
    await state.clear()
    await message.answer(t(lang, "cargo_offer_sent"))

    cargo = await cargo_repo.get_cargo(session, cargo_id)
    sender = await users_repo.get_or_create_user(session, cargo.sender_id, "")
    kb = InlineKeyboardBuilder()
    kb.button(text="✅", callback_data=f"cargo_accept:{cargo_id}")
    await bot.send_message(
        cargo.sender_id,
        t(sender.language.value, "cargo_offer_received", price=f"{price:,}".replace(",", " ")),
        reply_markup=kb.as_markup(),
    )


@router.callback_query(F.data.startswith("cargo_accept:"))
async def cargo_accept(callback: CallbackQuery, session: AsyncSession, lang: str, bot: Bot) -> None:
    cargo_id = int(callback.data.split(":", 1)[1])
    cargo = await cargo_repo.get_cargo(session, cargo_id)
    if not cargo or not cargo.driver_id:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    trip = await trips_repo.get_active_driver_trip(session, cargo.driver_id)
    await cargo_repo.accept_cargo(session, cargo_id, trip.id if trip else None)
    await callback.message.edit_text(t(lang, "cargo_accepted"))
    driver = await users_repo.get_or_create_user(session, cargo.driver_id, "")
    await bot.send_message(cargo.driver_id, t(driver.language.value, "cargo_accepted"))
    await callback.answer()
