from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DriverStatus, Language, User
from app.filters.admin import IsAdmin
from app.i18n import t
from app.keyboards.admin import driver_admin_menu
from app.keyboards.common import driver_main_menu, language_keyboard, phone_request_keyboard, remove_keyboard, settings_menu_kb
from app.repositories import driver_whitelist as whitelist_repo
from app.repositories import drivers as drivers_repo
from app.repositories import users as users_repo
from app.states.driver import DriverRegistration, RegisterPhone

router = Router(name="driver_common")

SETTINGS_TEXTS = {t("uz", "btn_settings"), t("ru", "btn_settings")}
SETTINGS_LANGUAGE_TEXTS = {t("uz", "btn_settings_language"), t("ru", "btn_settings_language")}
YORIQNOMA_TEXTS = {t("uz", "btn_yoriqnoma"), t("ru", "btn_yoriqnoma")}
BACK_TEXTS = {t("uz", "btn_back"), t("ru", "btn_back")}


def _looks_like_phone(text: str) -> bool:
    return len("".join(ch for ch in text if ch.isdigit())) >= 7


async def _ask_for_phone(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(RegisterPhone.waiting_for_phone)
    await message.answer(t(lang, "share_phone_prompt"), reply_markup=phone_request_keyboard(lang))


async def show_main_menu(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    driver = await drivers_repo.get_driver(session, db_user.id)
    if driver is None:
        whitelisted = await whitelist_repo.find_match(session, db_user.phone, db_user.username)
        if not whitelisted:
            await message.answer(t(lang, "driver_not_whitelisted"))
            return
        await state.set_state(DriverRegistration.car_brand)
        await message.answer(t(lang, "driver_registration_start"))
        await message.answer(t(lang, "ask_car_brand"))
        return
    if driver.status == DriverStatus.PENDING:
        await message.answer(t(lang, "driver_pending"))
        return
    if driver.status == DriverStatus.BLOCKED:
        await message.answer(t(lang, "driver_blocked"))
        return
    await message.answer(t(lang, "main_menu_driver"), reply_markup=driver_main_menu(lang))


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
    await show_main_menu(message, session, db_user, lang, state)


@router.message(Command("admin"), IsAdmin())
async def open_driver_admin_panel(message: Message, lang: str) -> None:
    await message.answer(t(lang, "driver_admin_menu_title"), reply_markup=driver_admin_menu(lang))


@router.message(Command("admin"))
async def admin_command_denied(message: Message, lang: str) -> None:
    await message.answer(t(lang, "admin_only"))


@router.message(F.text.in_({"🇺🇿 O'zbekcha", "🇷🇺 Русский"}))
async def choose_language(message: Message, session: AsyncSession, db_user: User, state: FSMContext) -> None:
    language = Language.UZ if "zbek" in message.text else Language.RU
    await users_repo.set_language(session, db_user.id, language)
    lang = language.value
    await message.answer(t(lang, "language_set"), reply_markup=remove_keyboard())
    if not db_user.phone:
        await _ask_for_phone(message, lang, state)
        return
    await show_main_menu(message, session, db_user, lang, state)


@router.message(F.contact)
async def receive_phone(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    if not message.contact or message.contact.user_id != message.from_user.id:
        return
    await users_repo.set_phone(session, db_user.id, message.contact.phone_number)
    await state.set_state(None)
    await message.answer(t(lang, "phone_saved"), reply_markup=remove_keyboard())
    await show_main_menu(message, session, db_user, lang, state)


@router.message(RegisterPhone.waiting_for_phone, F.text)
async def receive_phone_as_text(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    """A first-time driver very naturally may type their number instead of tapping the
    'share contact' button — this used to be a dead end with zero response."""
    if not _looks_like_phone(message.text):
        await message.answer(t(lang, "share_phone_prompt"), reply_markup=phone_request_keyboard(lang))
        return
    await users_repo.set_phone(session, db_user.id, message.text.strip())
    await state.set_state(None)
    await message.answer(t(lang, "phone_saved"), reply_markup=remove_keyboard())
    await show_main_menu(message, session, db_user, lang, state)


@router.message(F.text.in_(SETTINGS_TEXTS))
async def open_settings(message: Message, lang: str) -> None:
    await message.answer(t(lang, "settings_menu_title"), reply_markup=settings_menu_kb(lang))


@router.message(F.text.in_(SETTINGS_LANGUAGE_TEXTS))
async def open_language_settings(message: Message, lang: str) -> None:
    await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())


@router.message(F.text.in_(YORIQNOMA_TEXTS))
async def show_instructions(message: Message, lang: str) -> None:
    await message.answer(t(lang, "yoriqnoma_driver_text"), reply_markup=settings_menu_kb(lang))


@router.message(F.text.in_(BACK_TEXTS))
async def settings_back(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    await state.clear()
    await show_main_menu(message, session, db_user, lang, state)
