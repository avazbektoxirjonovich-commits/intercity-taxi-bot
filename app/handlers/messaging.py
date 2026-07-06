from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.i18n import t
from app.repositories import users as users_repo
from app.states.messaging import RelayMessage

router = Router(name="messaging")


@router.callback_query(F.data.startswith("msg_relay:"))
async def start_relay(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    _, booking_id, target_id = callback.data.split(":")
    await state.update_data(relay_booking_id=int(booking_id), relay_target_id=int(target_id))
    await state.set_state(RelayMessage.typing)
    await callback.message.answer(t(lang, "ask_relay_message"))
    await callback.answer()


@router.message(RelayMessage.typing, F.text)
async def send_relay_message(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    target_id = data["relay_target_id"]
    booking_id = data["relay_booking_id"]
    await state.clear()

    from app.keyboards.passenger import message_reply_kb

    target = await users_repo.get_or_create_user(session, target_id, "")
    try:
        await bot.send_message(
            target_id,
            t(target.language.value, "relay_incoming", name=db_user.full_name, text=message.text),
            reply_markup=message_reply_kb(target.language.value, booking_id, db_user.id),
        )
        await message.answer(t(lang, "relay_sent"))
    except Exception:
        await message.answer(t(lang, "generic_error"))
