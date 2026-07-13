import json

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DriverStatus, User
from app.i18n import t
from app.repositories import drivers as drivers_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.states.driver import CreateTrip

router = Router(name="driver_webapp_data")


@router.message(F.web_app_data)
async def handle_webapp_data(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    try:
        payload = json.loads(message.web_app_data.data)
    except (ValueError, AttributeError):
        await message.answer(t(lang, "generic_error"))
        return

    if payload.get("type") != "driver_slot_pick":
        await message.answer(t(lang, "generic_error"))
        return

    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver:
        await message.answer(t(lang, "not_a_driver_yet"))
        return
    if driver.status == DriverStatus.BLOCKED:
        await message.answer(t(lang, "driver_blocked"))
        return
    if driver.status == DriverStatus.PENDING:
        await message.answer(t(lang, "driver_pending"))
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
