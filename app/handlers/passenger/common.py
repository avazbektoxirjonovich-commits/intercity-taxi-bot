from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import Language, TripStatus, User
from app.i18n import t
from app.keyboards.common import language_keyboard, passenger_main_menu, phone_request_keyboard, remove_keyboard, settings_menu_kb
from app.keyboards.passenger import seats_count_kb
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.states.messaging import ColdContact
from app.states.passenger import RegisterPhone, SearchTrip

router = Router(name="passenger_common")

SETTINGS_TEXTS = {t("uz", "btn_settings"), t("ru", "btn_settings")}
SETTINGS_LANGUAGE_TEXTS = {t("uz", "btn_settings_language"), t("ru", "btn_settings_language")}
YORIQNOMA_TEXTS = {t("uz", "btn_yoriqnoma"), t("ru", "btn_yoriqnoma")}
BACK_TEXTS = {t("uz", "btn_back"), t("ru", "btn_back")}
BECOME_DRIVER_TEXTS = {t("uz", "btn_become_driver"), t("ru", "btn_become_driver")}


def _looks_like_phone(text: str) -> bool:
    return len("".join(ch for ch in text if ch.isdigit())) >= 7


async def show_main_menu(message: Message, lang: str) -> None:
    await message.answer(t(lang, "main_menu_passenger"), reply_markup=passenger_main_menu(lang))


async def _ask_for_phone(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(RegisterPhone.waiting_for_phone)
    await message.answer(t(lang, "share_phone_prompt"), reply_markup=phone_request_keyboard(lang))


async def _open_trip_booking(message: Message, session: AsyncSession, lang: str, state: FSMContext, trip_id: int) -> bool:
    """Jumps straight into seat selection for a trip opened via a group-announcement
    deep link. Returns False (falls back to the main menu) if the trip is gone."""
    trip = await trips_repo.get_trip(session, trip_id)
    if not trip or trip.seats_available < 1:
        return False
    await state.update_data(trip_id=trip_id)
    await state.set_state(SearchTrip.choosing_seats)
    await message.answer(t(lang, "ask_seats_count"), reply_markup=seats_count_kb(trip.seats_available))
    return True


async def _open_contact(message: Message, session: AsyncSession, lang: str, state: FSMContext, trip_id: int) -> bool:
    """Opens the bot-mediated cold-contact flow for a trip opened via the group
    announcement's 'contact driver' deep link. Never exposes the driver's raw Telegram
    account — the typed message is relayed by the bot, see handlers/messaging.py."""
    trip = await trips_repo.get_trip(session, trip_id)
    if not trip or trip.status not in (TripStatus.OPEN, TripStatus.STARTED):
        return False
    await state.update_data(contact_trip_id=trip_id, contact_target_id=trip.driver_id)
    await state.set_state(ColdContact.typing)
    await message.answer(t(lang, "ask_relay_message"))
    return True


async def _continue_after_phone(message: Message, session: AsyncSession, lang: str, state: FSMContext) -> None:
    data = await state.get_data()
    trip_id = data.get("pending_trip_id")
    contact_trip_id = data.get("pending_contact_trip_id")
    if trip_id:
        if await _open_trip_booking(message, session, lang, state, trip_id):
            return
        await message.answer(t(lang, "trip_no_longer_available"))
    elif contact_trip_id:
        if await _open_contact(message, session, lang, state, contact_trip_id):
            return
        await message.answer(t(lang, "trip_no_longer_available"))
    await show_main_menu(message, lang)


@router.message(CommandStart(deep_link=True))
async def cmd_start_deep_link(
    message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, command: CommandObject
) -> None:
    await state.clear()
    payload = command.args or ""
    trip_id = int(payload[5:]) if payload.startswith("trip_") and payload[5:].isdigit() else None
    contact_trip_id = int(payload[8:]) if payload.startswith("contact_") and payload[8:].isdigit() else None

    if not db_user.language_chosen:
        if trip_id is not None:
            await state.update_data(pending_trip_id=trip_id)
        elif contact_trip_id is not None:
            await state.update_data(pending_contact_trip_id=contact_trip_id)
        await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())
        return
    if not db_user.phone:
        if trip_id is not None:
            await state.update_data(pending_trip_id=trip_id)
        elif contact_trip_id is not None:
            await state.update_data(pending_contact_trip_id=contact_trip_id)
        await _ask_for_phone(message, lang, state)
        return

    if trip_id is not None:
        if await _open_trip_booking(message, session, lang, state, trip_id):
            return
        await message.answer(t(lang, "trip_no_longer_available"))
        await show_main_menu(message, lang)
        return
    if contact_trip_id is not None:
        if await _open_contact(message, session, lang, state, contact_trip_id):
            return
        await message.answer(t(lang, "trip_no_longer_available"))
        await show_main_menu(message, lang)
        return
    await message.answer(t(lang, "welcome", name=db_user.full_name or message.from_user.full_name))
    await show_main_menu(message, lang)


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    await state.clear()
    if not db_user.language_chosen:
        await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())
        return
    if not db_user.phone:
        await _ask_for_phone(message, lang, state)
        return
    await message.answer(t(lang, "welcome", name=db_user.full_name or message.from_user.full_name))
    await show_main_menu(message, lang)


@router.message(Command("admin"))
async def admin_command_denied(message: Message, lang: str) -> None:
    await message.answer(t(lang, "admin_only"))


@router.message(Command("groupid"), F.chat.type.in_({"group", "supergroup"}))
async def show_group_id(message: Message, lang: str) -> None:
    await message.answer(t(lang, "groupid_reply", chat_id=message.chat.id))


@router.message(F.text.in_({"🇺🇿 O'zbekcha", "🇷🇺 Русский"}))
async def choose_language(message: Message, session: AsyncSession, db_user: User, state: FSMContext) -> None:
    language = Language.UZ if "zbek" in message.text else Language.RU
    await users_repo.set_language(session, db_user.id, language)
    lang = language.value
    await message.answer(t(lang, "language_set"), reply_markup=remove_keyboard())
    if not db_user.phone:
        await _ask_for_phone(message, lang, state)
        return
    await _continue_after_phone(message, session, lang, state)


@router.message(F.contact)
async def receive_phone(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    if not message.contact or message.contact.user_id != message.from_user.id:
        return
    await users_repo.set_phone(session, db_user.id, message.contact.phone_number)
    await state.set_state(None)
    await message.answer(t(lang, "phone_saved"), reply_markup=remove_keyboard())
    await _continue_after_phone(message, session, lang, state)


@router.message(RegisterPhone.waiting_for_phone, F.text)
async def receive_phone_as_text(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    """A first-time user very naturally may type their number instead of tapping the
    'share contact' button — this used to be a dead end with zero response."""
    if not _looks_like_phone(message.text):
        await message.answer(t(lang, "share_phone_prompt"), reply_markup=phone_request_keyboard(lang))
        return
    await users_repo.set_phone(session, db_user.id, message.text.strip())
    await state.set_state(None)
    await message.answer(t(lang, "phone_saved"), reply_markup=remove_keyboard())
    await _continue_after_phone(message, session, lang, state)


@router.message(F.text.in_(SETTINGS_TEXTS))
async def open_settings(message: Message, lang: str) -> None:
    await message.answer(t(lang, "settings_menu_title"), reply_markup=settings_menu_kb(lang))


@router.message(F.text.in_(SETTINGS_LANGUAGE_TEXTS))
async def open_language_settings(message: Message, lang: str) -> None:
    await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())


@router.message(F.text.in_(YORIQNOMA_TEXTS))
async def show_instructions(message: Message, lang: str) -> None:
    await message.answer(t(lang, "yoriqnoma_passenger_text"), reply_markup=settings_menu_kb(lang))


@router.message(F.text.in_(BACK_TEXTS))
async def settings_back(message: Message, lang: str, state: FSMContext) -> None:
    await state.clear()
    await show_main_menu(message, lang)


@router.message(F.text.in_(BECOME_DRIVER_TEXTS))
async def become_driver_link(message: Message, lang: str) -> None:
    url = f"https://t.me/{settings.DRIVER_BOT_USERNAME}"
    await message.answer(t(lang, "become_driver_link", url=url))
