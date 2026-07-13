from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DriverStatus, User
from app.filters.admin import IsAdmin
from app.i18n import t
from app.keyboards.admin import driver_admin_actions_kb, whitelist_entry_kb
from app.repositories import driver_whitelist as whitelist_repo
from app.repositories import drivers as drivers_repo
from app.repositories import users as users_repo
from app.states.admin import AddDriverFlow

ADD_DRIVER_TEXTS = {t("uz", "admin_btn_add_driver"), t("ru", "admin_btn_add_driver")}
DRIVER_LIST_TEXTS = {t("uz", "admin_btn_drivers"), t("ru", "admin_btn_drivers")}
WHITELIST_TEXTS = {t("uz", "admin_btn_whitelist"), t("ru", "admin_btn_whitelist")}


def build_router() -> Router:
    """Driver management (whitelist by phone/username, list, block toggle) — shared by
    the admin bot's full panel and the driver bot's own /admin panel. A fresh Router is
    built per call because aiogram routers can only be attached to one parent dispatcher
    at a time."""
    router = Router(name="driver_management")
    router.message.filter(IsAdmin())
    router.callback_query.filter(IsAdmin())

    @router.message(F.text.in_(ADD_DRIVER_TEXTS))
    async def start_add_driver(message: Message, lang: str, state: FSMContext) -> None:
        await state.set_state(AddDriverFlow.entering_contact)
        await message.answer(t(lang, "ask_driver_contact"))

    @router.message(AddDriverFlow.entering_contact, F.text)
    async def add_driver_contact(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext) -> None:
        raw = message.text.strip()
        digits_only = raw.replace(" ", "").replace("+", "")
        phone = raw if digits_only.isdigit() else None
        username = raw if raw.startswith("@") else None
        if not phone and not username:
            await message.answer(t(lang, "invalid_driver_contact"))
            return
        await whitelist_repo.add_entry(session, db_user.id, phone, username)
        await state.clear()
        await message.answer(t(lang, "driver_whitelist_added"))

    status_keys = {
        DriverStatus.APPROVED: "driver_status_approved",
        DriverStatus.BLOCKED: "driver_status_blocked",
        DriverStatus.PENDING: "driver_status_pending",
    }

    async def _driver_entry_text(session: AsyncSession, lang: str, driver) -> str:
        user = await users_repo.get_or_create_user(session, driver.user_id, "")
        status_key = status_keys[driver.status]
        subscription = driver.subscription_until.strftime("%d.%m.%Y") if driver.subscription_until else "-"
        return t(
            lang,
            "admin_driver_entry",
            name=user.full_name,
            phone=user.phone or "-",
            car_brand=driver.car_brand,
            car_model=driver.car_model,
            car_color=driver.car_color,
            plate=driver.plate_number,
            status=t(lang, status_key),
            subscription=subscription,
        )

    @router.message(F.text.in_(DRIVER_LIST_TEXTS))
    async def show_drivers(message: Message, session: AsyncSession, lang: str) -> None:
        all_drivers = await drivers_repo.all_drivers(session)
        if not all_drivers:
            await message.answer(t(lang, "admin_driver_list_empty"))
            return
        for driver in all_drivers:
            text = await _driver_entry_text(session, lang, driver)
            is_blocked = driver.status == DriverStatus.BLOCKED
            await message.answer(text, reply_markup=driver_admin_actions_kb(lang, driver.user_id, is_blocked))

    @router.callback_query(F.data.startswith("admin_driver_toggle_block:"))
    async def toggle_block(callback: CallbackQuery, session: AsyncSession, lang: str, driver_bot: Bot) -> None:
        driver_id = int(callback.data.split(":", 1)[1])
        driver = await drivers_repo.get_driver(session, driver_id)
        if not driver:
            await callback.answer(t(lang, "generic_error"), show_alert=True)
            return
        is_blocked = driver.status == DriverStatus.BLOCKED
        new_status = DriverStatus.APPROVED if is_blocked else DriverStatus.BLOCKED
        driver = await drivers_repo.set_driver_status(session, driver_id, new_status)
        driver_user = await users_repo.get_or_create_user(session, driver_id, "")
        notice_key = "admin_driver_unblocked" if is_blocked else "admin_driver_blocked"
        try:
            await driver_bot.send_message(driver_id, t(driver_user.language.value, notice_key))
        except Exception:
            pass
        text = await _driver_entry_text(session, lang, driver)
        await callback.message.edit_text(text, reply_markup=driver_admin_actions_kb(lang, driver_id, not is_blocked))
        await callback.answer()

    @router.message(F.text.in_(WHITELIST_TEXTS))
    async def show_whitelist(message: Message, session: AsyncSession, lang: str) -> None:
        entries = await whitelist_repo.list_entries(session)
        if not entries:
            await message.answer(t(lang, "admin_whitelist_empty"))
            return
        for entry in entries:
            is_consumed = entry.consumed_by_user_id is not None
            status = t(lang, "admin_whitelist_consumed") if is_consumed else t(lang, "admin_whitelist_free")
            text = t(lang, "admin_whitelist_entry", phone=entry.phone or "-", username=entry.username or "-", status=status)
            await message.answer(text, reply_markup=whitelist_entry_kb(lang, entry.id, is_consumed))

    @router.callback_query(F.data.startswith("admin_whitelist_delete:"))
    async def delete_whitelist_entry(callback: CallbackQuery, session: AsyncSession, lang: str) -> None:
        entry_id = int(callback.data.split(":", 1)[1])
        await whitelist_repo.delete_entry(session, entry_id)
        await callback.message.edit_text(t(lang, "admin_whitelist_deleted"))
        await callback.answer()

    @router.callback_query(F.data.startswith("admin_whitelist_release:"))
    async def release_whitelist_entry(callback: CallbackQuery, session: AsyncSession, lang: str) -> None:
        entry_id = int(callback.data.split(":", 1)[1])
        await whitelist_repo.release_entry(session, entry_id)
        await callback.message.edit_text(t(lang, "admin_whitelist_released"))
        await callback.answer()

    @router.callback_query(F.data.startswith("admin_driver_mark_paid:"))
    async def mark_paid(callback: CallbackQuery, session: AsyncSession, lang: str, driver_bot: Bot) -> None:
        driver_id = int(callback.data.split(":", 1)[1])
        driver = await drivers_repo.mark_paid(session, driver_id)
        if not driver:
            await callback.answer(t(lang, "generic_error"), show_alert=True)
            return
        driver_user = await users_repo.get_or_create_user(session, driver_id, "")
        until = driver.subscription_until.strftime("%d.%m.%Y")
        try:
            await driver_bot.send_message(driver_id, t(driver_user.language.value, "driver_payment_recorded", date=until))
        except Exception:
            pass
        text = await _driver_entry_text(session, lang, driver)
        is_blocked = driver.status == DriverStatus.BLOCKED
        await callback.message.edit_text(text, reply_markup=driver_admin_actions_kb(lang, driver_id, is_blocked))
        await callback.answer(t(lang, "admin_btn_mark_paid"))

    return router
