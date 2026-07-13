from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DriverStatus, User
from app.i18n import t
from app.repositories import cargo as cargo_repo
from app.repositories import drivers as drivers_repo
from app.repositories import users as users_repo
from app.states.cargo import OfferCargoPrice

router = Router(name="cargo_driver")


@router.callback_query(F.data.startswith("cargo_offer:"))
async def cargo_offer_start(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    cargo_id = int(callback.data.split(":", 1)[1])
    await state.update_data(cargo_id=cargo_id)
    await state.set_state(OfferCargoPrice.entering_price)
    await callback.message.answer(t(lang, "ask_cargo_offer_price"))
    await callback.answer()


@router.message(OfferCargoPrice.entering_price, F.text)
async def cargo_offer_price(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, passenger_bot: Bot) -> None:
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver or driver.status != DriverStatus.APPROVED:
        await state.clear()
        await message.answer(t(lang, "driver_blocked"))
        return
    digits = message.text.replace(" ", "")
    if not digits.isdigit() or int(digits) <= 0:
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
    await passenger_bot.send_message(
        cargo.sender_id,
        t(sender.language.value, "cargo_offer_received", price=f"{price:,}".replace(",", " ")),
        reply_markup=kb.as_markup(),
    )
