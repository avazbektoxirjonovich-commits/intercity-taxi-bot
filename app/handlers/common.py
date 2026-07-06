from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DriverStatus, Language, User
from app.i18n import t
from app.keyboards.common import (
    driver_main_menu,
    language_keyboard,
    passenger_main_menu,
    phone_request_keyboard,
    remove_keyboard,
)
from app.repositories import drivers as drivers_repo
from app.repositories import users as users_repo
from app.states.driver import DriverRegistration

router = Router(name="common")


def _both_langs(key: str) -> set[str]:
    return {t("uz", key), t("ru", key)}


SETTINGS_TEXTS = _both_langs("btn_settings")
SWITCH_PASSENGER_TEXTS = _both_langs("btn_switch_passenger")
BECOME_DRIVER_TEXTS = _both_langs("btn_become_driver")
SWITCH_DRIVER_TEXTS = _both_langs("btn_switch_driver")


async def show_main_menu(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    if db_user.is_driver_mode:
        driver = await drivers_repo.get_driver(session, db_user.id)
        if driver and driver.status == DriverStatus.APPROVED:
            await message.answer(t(lang, "main_menu_driver"), reply_markup=driver_main_menu(lang))
            return
        # Fell out of driver eligibility somehow; default back to passenger.
        await users_repo.set_driver_mode(session, db_user.id, False)

    await message.answer(t(lang, "main_menu_passenger"), reply_markup=passenger_main_menu(lang))


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    await state.clear()
    if not db_user.language_chosen:
        await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())
        return
    if not db_user.phone:
        await message.answer(t(lang, "share_phone_prompt"), reply_markup=phone_request_keyboard(lang))
        return
    await message.answer(t(lang, "welcome", name=db_user.full_name or message.from_user.full_name))
    await show_main_menu(message, session, db_user, lang)


@router.message(Command("admin"))
async def admin_command_denied(message: Message, lang: str) -> None:
    # Only reached for non-admins: the admin router (registered first, gated by
    # IsAdmin) already handles this command for actual admins.
    await message.answer(t(lang, "admin_only"))


@router.message(F.text.in_({"🇺🇿 O'zbekcha", "🇷🇺 Русский"}))
async def choose_language(message: Message, session: AsyncSession, db_user: User) -> None:
    language = Language.UZ if "zbek" in message.text else Language.RU
    await users_repo.set_language(session, db_user.id, language)
    lang = language.value
    await message.answer(t(lang, "language_set"), reply_markup=remove_keyboard())
    if not db_user.phone:
        await message.answer(t(lang, "share_phone_prompt"), reply_markup=phone_request_keyboard(lang))
        return
    await show_main_menu(message, session, db_user, lang)


@router.message(F.contact)
async def receive_phone(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    if not message.contact or message.contact.user_id != message.from_user.id:
        return
    await users_repo.set_phone(session, db_user.id, message.contact.phone_number)
    await message.answer(t(lang, "phone_saved"), reply_markup=remove_keyboard())
    db_user.phone = message.contact.phone_number
    await show_main_menu(message, session, db_user, lang)


@router.message(F.text.in_(SETTINGS_TEXTS))
async def open_settings(message: Message, lang: str) -> None:
    await message.answer(t(lang, "choose_language"), reply_markup=language_keyboard())


@router.message(F.text.in_(SWITCH_PASSENGER_TEXTS))
async def switch_to_passenger(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    await users_repo.set_driver_mode(session, db_user.id, False)
    db_user.is_driver_mode = False
    await show_main_menu(message, session, db_user, lang)


@router.message(F.text.in_(BECOME_DRIVER_TEXTS))
async def become_driver(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
    driver = await drivers_repo.get_driver(session, db_user.id)
    if driver is None:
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
    await users_repo.set_driver_mode(session, db_user.id, True)
    db_user.is_driver_mode = True
    await show_main_menu(message, session, db_user, lang)


@router.message(F.text.in_(SWITCH_DRIVER_TEXTS))
async def switch_to_driver(message: Message, session: AsyncSession, db_user: User, lang: str) -> None:
    driver = await drivers_repo.get_driver(session, db_user.id)
    if not driver or driver.status != DriverStatus.APPROVED:
        await message.answer(t(lang, "not_a_driver_yet"))
        return
    await users_repo.set_driver_mode(session, db_user.id, True)
    db_user.is_driver_mode = True
    await show_main_menu(message, session, db_user, lang)
