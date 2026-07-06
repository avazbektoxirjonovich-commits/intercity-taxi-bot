from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart, Filter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import DriverStatus, User
from app.i18n import t
from app.keyboards.admin import (
    admin_main_menu,
    broadcast_target_kb,
    cities_list_kb,
    driver_approval_kb,
    pricing_action_kb,
    slots_toggle_kb,
)
from app.keyboards.cities import city_kb
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import drivers as drivers_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.states.admin import AddCityFlow, BroadcastFlow, PricingFlow

router = Router(name="admin_panel")


class IsAdmin(Filter):
    async def __call__(self, event: Message | CallbackQuery, db_user: User | None = None) -> bool:
        return bool(db_user) and db_user.id in settings.admin_ids


router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

# Unfiltered router: registered after `router` in the admin dispatcher, so it only
# ever sees updates from non-admins (IsAdmin already blocked them from `router`).
unauthorized_router = Router(name="admin_unauthorized")

STATS_TEXTS = {t("uz", "admin_btn_stats"), t("ru", "admin_btn_stats")}
DRIVERS_TEXTS = {t("uz", "admin_btn_drivers"), t("ru", "admin_btn_drivers")}
CITIES_TEXTS = {t("uz", "admin_btn_cities"), t("ru", "admin_btn_cities")}
PRICING_TEXTS = {t("uz", "admin_btn_pricing"), t("ru", "admin_btn_pricing")}
SLOTS_TEXTS = {t("uz", "admin_btn_slots"), t("ru", "admin_btn_slots")}
BROADCAST_TEXTS = {t("uz", "admin_btn_broadcast"), t("ru", "admin_btn_broadcast")}


@router.message(CommandStart())
@router.message(Command("admin"))
async def open_admin_panel(message: Message, lang: str) -> None:
    await message.answer(t(lang, "admin_menu"), reply_markup=admin_main_menu(lang))


@unauthorized_router.message()
async def deny_unauthorized(message: Message, lang: str) -> None:
    await message.answer(t(lang, "admin_only"))


@router.message(F.text.in_(STATS_TEXTS))
async def show_stats(message: Message, session: AsyncSession, lang: str) -> None:
    users = await users_repo.count_users(session)
    drivers = await drivers_repo.count_drivers(session)
    active_trips = await trips_repo.count_active_trips(session)
    completed_trips = await trips_repo.count_completed_trips(session)
    bookings = await bookings_repo.count_bookings(session)
    revenue = await bookings_repo.total_revenue(session)
    await message.answer(
        t(
            lang,
            "admin_stats",
            users=users,
            drivers=drivers,
            active_trips=active_trips,
            completed_trips=completed_trips,
            bookings=bookings,
            revenue=f"{revenue:,}".replace(",", " "),
        )
    )


@router.message(F.text.in_(DRIVERS_TEXTS))
async def show_pending_drivers(message: Message, session: AsyncSession, lang: str) -> None:
    pending = await drivers_repo.pending_drivers(session)
    if not pending:
        await message.answer(t(lang, "admin_no_pending_drivers"))
        return
    for driver in pending:
        user = await users_repo.get_or_create_user(session, driver.user_id, "")
        text = t(
            lang,
            "admin_new_driver_application",
            name=user.full_name,
            car_brand=driver.car_brand,
            car_model=driver.car_model,
            car_color=driver.car_color,
            plate=driver.plate_number,
            year=driver.car_year,
            seats=driver.seats_total,
        )
        await message.answer_photo(driver.car_photo_file_id, caption=text, reply_markup=driver_approval_kb(lang, driver.user_id))


@router.callback_query(F.data.startswith("admin_driver_approve:"))
async def approve_driver(callback: CallbackQuery, session: AsyncSession, lang: str, main_bot: Bot) -> None:
    driver_id = int(callback.data.split(":", 1)[1])
    await drivers_repo.set_driver_status(session, driver_id, DriverStatus.APPROVED)
    driver_user = await users_repo.get_or_create_user(session, driver_id, "")
    await main_bot.send_message(driver_id, t(driver_user.language.value, "admin_driver_approved"))
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer(t(lang, "admin_approve"))


@router.callback_query(F.data.startswith("admin_driver_block:"))
async def block_driver(callback: CallbackQuery, session: AsyncSession, lang: str, main_bot: Bot) -> None:
    driver_id = int(callback.data.split(":", 1)[1])
    await drivers_repo.set_driver_status(session, driver_id, DriverStatus.BLOCKED)
    driver_user = await users_repo.get_or_create_user(session, driver_id, "")
    await main_bot.send_message(driver_id, t(driver_user.language.value, "admin_driver_blocked"))
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer(t(lang, "admin_block"))


@router.message(F.text.in_(CITIES_TEXTS))
async def cities_menu(message: Message, session: AsyncSession, lang: str) -> None:
    cities = await cities_repo.list_cities(session, active_only=False)
    await message.answer(t(lang, "admin_btn_cities"), reply_markup=cities_list_kb(lang, cities))


@router.callback_query(F.data.startswith("admin_city_toggle:"))
async def city_toggle(callback: CallbackQuery, session: AsyncSession, lang: str) -> None:
    city_id = int(callback.data.split(":", 1)[1])
    await cities_repo.toggle_city_active(session, city_id)
    cities = await cities_repo.list_cities(session, active_only=False)
    await callback.message.edit_reply_markup(reply_markup=cities_list_kb(lang, cities))
    await callback.answer()


@router.callback_query(F.data == "admin_city_add")
async def city_add_start(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.set_state(AddCityFlow.entering_name_uz)
    await callback.message.answer(t(lang, "ask_city_name_uz"))
    await callback.answer()


@router.message(AddCityFlow.entering_name_uz, F.text)
async def city_add_name_uz(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(name_uz=message.text)
    await state.set_state(AddCityFlow.entering_name_ru)
    await message.answer(t(lang, "ask_city_name_ru"))


@router.message(AddCityFlow.entering_name_ru, F.text)
async def city_add_name_ru(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(name_ru=message.text)
    await state.set_state(AddCityFlow.entering_lat)
    await message.answer(t(lang, "ask_city_lat"))


@router.message(AddCityFlow.entering_lat, F.location)
async def city_add_lat_gps(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    await state.update_data(lat=message.location.latitude, lng=message.location.longitude)
    await _finish_city_add(message, session, lang, state)


@router.message(AddCityFlow.entering_lat, F.text)
async def city_add_lat(message: Message, lang: str, state: FSMContext) -> None:
    try:
        lat = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer(t(lang, "ask_city_lat"))
        return
    await state.update_data(lat=lat)
    await state.set_state(AddCityFlow.entering_lng)
    await message.answer(t(lang, "ask_city_lng"))


@router.message(AddCityFlow.entering_lng, F.location)
async def city_add_lng_gps(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    # A location shares both coordinates at once; use it for the whole pair
    # even if a latitude was already typed in the previous step.
    await state.update_data(lat=message.location.latitude, lng=message.location.longitude)
    await _finish_city_add(message, session, lang, state)


@router.message(AddCityFlow.entering_lng, F.text)
async def city_add_lng(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    try:
        lng = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer(t(lang, "ask_city_lng"))
        return
    await state.update_data(lng=lng)
    await _finish_city_add(message, session, lang, state)


async def _finish_city_add(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    data = await state.get_data()
    await cities_repo.create_city(session, data["name_uz"], data["name_ru"], data["lat"], data["lng"])
    await state.clear()
    await message.answer(t(lang, "city_added"), reply_markup=admin_main_menu(lang))


@router.message(AddCityFlow.entering_name_uz)
async def city_add_name_uz_fallback(message: Message, lang: str) -> None:
    await message.answer(t(lang, "ask_city_name_uz"))


@router.message(AddCityFlow.entering_name_ru)
async def city_add_name_ru_fallback(message: Message, lang: str) -> None:
    await message.answer(t(lang, "ask_city_name_ru"))


@router.message(AddCityFlow.entering_lat)
async def city_add_lat_fallback(message: Message, lang: str) -> None:
    await message.answer(t(lang, "ask_city_lat"))


@router.message(AddCityFlow.entering_lng)
async def city_add_lng_fallback(message: Message, lang: str) -> None:
    await message.answer(t(lang, "ask_city_lng"))


@router.message(F.text.in_(PRICING_TEXTS))
async def pricing_menu(message: Message, session: AsyncSession, lang: str) -> None:
    cities = await cities_repo.list_cities(session)
    if len(cities) < 2:
        await message.answer(t(lang, "not_enough_cities"))
        return
    await message.answer(t(lang, "choose_from_city"), reply_markup=city_kb(lang, cities, "admin_price_from"))


@router.callback_query(F.data.startswith("admin_price_from:"))
async def pricing_pick_from(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    from_city_id = int(callback.data.split(":", 1)[1])
    cities = await cities_repo.list_cities(session)
    await state.update_data(price_from_city_id=from_city_id)
    await callback.message.edit_text(t(lang, "choose_to_city"), reply_markup=city_kb(lang, cities, "admin_price_to", exclude_id=from_city_id))
    await callback.answer()


@router.callback_query(F.data.startswith("admin_price_to:"))
async def pricing_pick_to(callback: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext) -> None:
    to_city_id = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    from_city_id = data["price_from_city_id"]
    from_city = await cities_repo.get_city(session, from_city_id)
    to_city = await cities_repo.get_city(session, to_city_id)
    await state.update_data(price_to_city_id=to_city_id)
    await callback.message.edit_text(
        f"{from_city.name(lang)} → {to_city.name(lang)}", reply_markup=pricing_action_kb(lang, from_city_id, to_city_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_price_base:"))
async def pricing_ask_base(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    _, from_city_id, to_city_id = callback.data.split(":")
    await state.update_data(from_city_id=int(from_city_id), to_city_id=int(to_city_id))
    await state.set_state(PricingFlow.entering_base_price)
    await callback.message.answer(t(lang, "admin_ask_base_price", direction=""))
    await callback.answer()


@router.message(PricingFlow.entering_base_price, F.text)
async def pricing_set_base(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    digits = message.text.replace(" ", "")
    if not digits.isdigit():
        await message.answer(t(lang, "admin_ask_base_price", direction=""))
        return
    data = await state.get_data()
    await pricing_repo.set_base_price(session, data["from_city_id"], data["to_city_id"], int(digits))
    await state.clear()
    await message.answer(t(lang, "admin_price_updated"), reply_markup=admin_main_menu(lang))


@router.callback_query(F.data.startswith("admin_price_surge:"))
async def pricing_ask_surge(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    _, from_city_id, to_city_id = callback.data.split(":")
    await state.update_data(from_city_id=int(from_city_id), to_city_id=int(to_city_id))
    await state.set_state(PricingFlow.entering_surge_multiplier)
    await callback.message.answer(t(lang, "admin_ask_surge"))
    await callback.answer()


@router.message(PricingFlow.entering_surge_multiplier, F.text)
async def pricing_set_surge_multiplier(message: Message, lang: str, state: FSMContext) -> None:
    try:
        multiplier = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer(t(lang, "admin_ask_surge"))
        return
    await state.update_data(multiplier=multiplier)
    await state.set_state(PricingFlow.entering_surge_minutes)
    await message.answer(t(lang, "admin_ask_surge_minutes"))


@router.message(PricingFlow.entering_surge_minutes, F.text)
async def pricing_set_surge_minutes(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    if not message.text.isdigit():
        await message.answer(t(lang, "admin_ask_surge_minutes"))
        return
    data = await state.get_data()
    await pricing_repo.set_surge(session, data["from_city_id"], data["to_city_id"], data["multiplier"], int(message.text))
    await state.clear()
    await message.answer(t(lang, "admin_surge_updated"), reply_markup=admin_main_menu(lang))


@router.message(F.text.in_(SLOTS_TEXTS))
async def slots_menu(message: Message, session: AsyncSession, lang: str) -> None:
    slots = await pricing_repo.all_slots(session)
    await message.answer(t(lang, "admin_btn_slots"), reply_markup=slots_toggle_kb(slots))


@router.callback_query(F.data.startswith("admin_slot_toggle:"))
async def slots_toggle(callback: CallbackQuery, session: AsyncSession, lang: str) -> None:
    hour = int(callback.data.split(":", 1)[1])
    await pricing_repo.toggle_slot(session, hour)
    slots = await pricing_repo.all_slots(session)
    await callback.message.edit_reply_markup(reply_markup=slots_toggle_kb(slots))
    await callback.answer()


@router.message(F.text.in_(BROADCAST_TEXTS))
async def broadcast_menu(message: Message, lang: str) -> None:
    await message.answer(t(lang, "admin_ask_broadcast_target"), reply_markup=broadcast_target_kb(lang))


@router.callback_query(F.data.startswith("broadcast_target:"))
async def broadcast_pick_target(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    target = callback.data.split(":", 1)[1]
    await state.update_data(target=target)
    await state.set_state(BroadcastFlow.entering_text)
    await callback.message.edit_text(t(lang, "admin_ask_broadcast_text"))
    await callback.answer()


@router.message(BroadcastFlow.entering_text, F.text)
async def broadcast_send(message: Message, session: AsyncSession, lang: str, state: FSMContext, main_bot: Bot) -> None:
    data = await state.get_data()
    target = data["target"]
    if target == "drivers":
        user_ids = await users_repo.all_user_ids(session, drivers_only=True)
    elif target == "passengers":
        user_ids = await users_repo.all_user_ids(session, passengers_only=True)
    else:
        user_ids = await users_repo.all_user_ids(session)

    sent = 0
    for uid in user_ids:
        try:
            await main_bot.send_message(uid, message.text)
            sent += 1
        except Exception:
            continue
    await state.clear()
    await message.answer(t(lang, "admin_broadcast_sent", count=sent), reply_markup=admin_main_menu(lang))
