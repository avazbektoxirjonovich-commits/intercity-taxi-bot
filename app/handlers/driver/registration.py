from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import Gender, User
from app.i18n import t
from app.keyboards.driver import gender_kb, yes_no_kb
from app.repositories import drivers as drivers_repo
from app.states.driver import DriverRegistration

router = Router(name="driver_registration")


@router.message(DriverRegistration.car_brand, F.text)
async def set_car_brand(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(car_brand=message.text)
    await state.set_state(DriverRegistration.car_model)
    await message.answer(t(lang, "ask_car_model"))


@router.message(DriverRegistration.car_model, F.text)
async def set_car_model(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(car_model=message.text)
    await state.set_state(DriverRegistration.car_color)
    await message.answer(t(lang, "ask_car_color"))


@router.message(DriverRegistration.car_color, F.text)
async def set_car_color(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(car_color=message.text)
    await state.set_state(DriverRegistration.plate_number)
    await message.answer(t(lang, "ask_plate_number"))


@router.message(DriverRegistration.plate_number, F.text)
async def set_plate_number(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(plate_number=message.text)
    await state.set_state(DriverRegistration.car_year)
    await message.answer(t(lang, "ask_car_year"))


@router.message(DriverRegistration.car_year, F.text)
async def set_car_year(message: Message, lang: str, state: FSMContext) -> None:
    if not message.text.isdigit():
        await message.answer(t(lang, "ask_car_year"))
        return
    await state.update_data(car_year=int(message.text))
    await state.set_state(DriverRegistration.seats_total)
    await message.answer(t(lang, "ask_seats_total"))


@router.message(DriverRegistration.seats_total, F.text)
async def set_seats_total(message: Message, lang: str, state: FSMContext) -> None:
    if not message.text.isdigit() or not (1 <= int(message.text) <= 8):
        await message.answer(t(lang, "ask_seats_total"))
        return
    await state.update_data(seats_total=int(message.text))
    await state.set_state(DriverRegistration.has_trunk)
    await message.answer(t(lang, "ask_has_trunk"), reply_markup=yes_no_kb(lang, "trunk"))


@router.callback_query(DriverRegistration.has_trunk, F.data.startswith("trunk:"))
async def set_has_trunk(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.update_data(has_trunk=callback.data.endswith("yes"))
    await state.set_state(DriverRegistration.has_ac)
    await callback.message.edit_text(t(lang, "ask_has_ac"), reply_markup=yes_no_kb(lang, "ac"))
    await callback.answer()


@router.callback_query(DriverRegistration.has_ac, F.data.startswith("ac:"))
async def set_has_ac(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.update_data(has_ac=callback.data.endswith("yes"))
    await state.set_state(DriverRegistration.has_child_seat)
    await callback.message.edit_text(t(lang, "ask_has_child_seat"), reply_markup=yes_no_kb(lang, "childseat"))
    await callback.answer()


@router.callback_query(DriverRegistration.has_child_seat, F.data.startswith("childseat:"))
async def set_has_child_seat(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.update_data(has_child_seat=callback.data.endswith("yes"))
    await state.set_state(DriverRegistration.gender)
    await callback.message.edit_text(t(lang, "ask_driver_gender"), reply_markup=gender_kb(lang))
    await callback.answer()


@router.callback_query(DriverRegistration.gender, F.data.startswith("gender:"))
async def set_gender(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    gender = callback.data.split(":", 1)[1]
    await state.update_data(gender=gender)
    await state.set_state(DriverRegistration.car_photo)
    await callback.message.edit_text(t(lang, "ask_car_photo"))
    await callback.answer()


@router.message(DriverRegistration.car_photo, F.photo)
async def set_car_photo(message: Message, lang: str, state: FSMContext) -> None:
    await state.update_data(car_photo_file_id=message.photo[-1].file_id)
    await state.set_state(DriverRegistration.license_photo)
    await message.answer(t(lang, "ask_license_photo"))


@router.message(DriverRegistration.license_photo, F.photo)
async def set_license_photo(message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, admin_bot: Bot) -> None:
    data = await state.get_data()
    driver = await drivers_repo.create_driver_application(
        session,
        user_id=db_user.id,
        car_brand=data["car_brand"],
        car_model=data["car_model"],
        car_color=data["car_color"],
        plate_number=data["plate_number"],
        car_year=data["car_year"],
        seats_total=data["seats_total"],
        has_trunk=data["has_trunk"],
        has_ac=data["has_ac"],
        has_child_seat=data["has_child_seat"],
        gender=Gender(data["gender"]),
        car_photo_file_id=data["car_photo_file_id"],
        license_photo_file_id=message.photo[-1].file_id,
    )
    await state.clear()
    await message.answer(t(lang, "driver_registration_done"))

    from app.keyboards.admin import driver_approval_kb
    from app.repositories import users as users_repo

    for admin_id in settings.admin_ids:
        admin_user = await users_repo.get_or_create_user(session, admin_id, "")
        admin_lang = admin_user.language.value
        admin_text = t(
            admin_lang,
            "admin_new_driver_application",
            name=db_user.full_name,
            car_brand=driver.car_brand,
            car_model=driver.car_model,
            car_color=driver.car_color,
            plate=driver.plate_number,
            year=driver.car_year,
            seats=driver.seats_total,
        )
        try:
            await admin_bot.send_photo(
                admin_id,
                driver.car_photo_file_id,
                caption=admin_text,
                reply_markup=driver_approval_kb(admin_lang, driver.user_id),
            )
        except Exception:
            continue
