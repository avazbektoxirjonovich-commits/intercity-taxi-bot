from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import TripStatus, User
from app.i18n import t
from app.repositories import bookings as bookings_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.states.messaging import ColdContact, RelayMessage


def build_router() -> Router:
    """Booking-relay chat, shared by the passenger and driver dispatchers. A fresh
    Router is built per call because aiogram routers can only be attached to one
    parent dispatcher at a time."""
    router = Router(name="messaging")

    @router.callback_query(F.data.startswith("msg_relay:"))
    async def start_relay(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
        _, booking_id, target_id = callback.data.split(":")
        booking_id = int(booking_id)
        target_id = int(target_id)
        booking = await bookings_repo.get_booking(session, booking_id)
        trip = await trips_repo.get_trip(session, booking.trip_id) if booking else None
        if not booking or not trip:
            await callback.answer(t(lang, "generic_error"), show_alert=True)
            return
        valid_parties = {booking.passenger_id, trip.driver_id}
        if db_user.id not in valid_parties or target_id not in valid_parties or target_id == db_user.id:
            await callback.answer(t(lang, "generic_error"), show_alert=True)
            return
        await state.update_data(relay_booking_id=booking_id, relay_target_id=target_id)
        await state.set_state(RelayMessage.typing)
        await callback.message.answer(t(lang, "ask_relay_message"))
        await callback.answer()

    @router.message(RelayMessage.typing, F.text)
    async def send_relay_message(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, other_bot: Bot) -> None:
        data = await state.get_data()
        target_id = data["relay_target_id"]
        booking_id = data["relay_booking_id"]
        await state.clear()

        from app.keyboards.passenger import message_reply_kb

        target = await users_repo.get_or_create_user(session, target_id, "")
        try:
            await other_bot.send_message(
                target_id,
                t(target.language.value, "relay_incoming", name=db_user.full_name, text=message.text),
                reply_markup=message_reply_kb(target.language.value, booking_id, db_user.id),
            )
            await message.answer(t(lang, "relay_sent"))
        except Exception:
            await message.answer(t(lang, "generic_error"))

    @router.callback_query(F.data.startswith("contact_relay:"))
    async def start_contact_relay(callback: CallbackQuery, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
        """Entry point for both the initial cold-contact tap (deep-linked from the group
        announcement, see passenger/common.py) and the reply button on each subsequent
        message — never exposes either side's raw Telegram account, everything is
        relayed through the bots."""
        _, trip_id, target_id = callback.data.split(":")
        trip_id = int(trip_id)
        target_id = int(target_id)
        trip = await trips_repo.get_trip(session, trip_id)
        if not trip or target_id == db_user.id:
            await callback.answer(t(lang, "generic_error"), show_alert=True)
            return
        if db_user.id != trip.driver_id and target_id != trip.driver_id:
            await callback.answer(t(lang, "generic_error"), show_alert=True)
            return
        await state.update_data(contact_trip_id=trip_id, contact_target_id=target_id)
        await state.set_state(ColdContact.typing)
        await callback.message.answer(t(lang, "ask_relay_message"))
        await callback.answer()

    @router.message(ColdContact.typing, F.text)
    async def send_contact_relay(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, other_bot: Bot) -> None:
        data = await state.get_data()
        trip_id = data["contact_trip_id"]
        target_id = data["contact_target_id"]
        await state.clear()

        from app.keyboards.passenger import contact_reply_kb

        trip = await trips_repo.get_trip(session, trip_id)
        if not trip or trip.status not in (TripStatus.OPEN, TripStatus.STARTED):
            await message.answer(t(lang, "trip_no_longer_available"))
            return
        target = await users_repo.get_or_create_user(session, target_id, "")
        try:
            await other_bot.send_message(
                target_id,
                t(target.language.value, "cold_contact_incoming", name=db_user.full_name, text=message.text),
                reply_markup=contact_reply_kb(target.language.value, trip_id, db_user.id),
            )
            await message.answer(t(lang, "relay_sent"))
        except Exception:
            await message.answer(t(lang, "generic_error"))

    return router
