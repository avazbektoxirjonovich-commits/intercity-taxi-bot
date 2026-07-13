from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import SupportPersona, SupportStatus, User
from app.i18n import t
from app.keyboards.admin import admin_main_menu, support_reply_kb
from app.repositories import support as support_repo
from app.repositories import users as users_repo
from app.states.admin import AdminSupportReply

router = Router(name="admin_support")

OPEN_TICKETS_TEXTS = {t("uz", "admin_btn_open_tickets"), t("ru", "admin_btn_open_tickets")}


@router.message(F.text.in_(OPEN_TICKETS_TEXTS))
async def show_open_tickets(message: Message, session: AsyncSession, lang: str) -> None:
    tickets = await support_repo.open_tickets(session)
    if not tickets:
        await message.answer(t(lang, "admin_open_tickets_empty"))
        return
    for ticket in tickets:
        user = await users_repo.get_or_create_user(session, ticket.user_id, "")
        text = t(
            lang,
            "admin_new_support_message",
            name=user.full_name,
            persona=t(lang, f"persona_{ticket.persona.value}"),
            text=ticket.message,
        )
        await message.answer(text, reply_markup=support_reply_kb(lang, ticket.id))


@router.callback_query(F.data.startswith("support_reply:"))
async def start_reply(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    ticket_id = int(callback.data.split(":", 1)[1])
    await state.update_data(reply_ticket_id=ticket_id)
    await state.set_state(AdminSupportReply.typing)
    await callback.message.answer(t(lang, "ask_support_reply"))
    await callback.answer()


@router.message(AdminSupportReply.typing, F.text)
async def send_reply(
    message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, passenger_bot: Bot, driver_bot: Bot
) -> None:
    data = await state.get_data()
    ticket_id = data["reply_ticket_id"]
    await state.clear()

    ticket = await support_repo.get_ticket(session, ticket_id)
    if not ticket or ticket.status == SupportStatus.ANSWERED:
        await message.answer(t(lang, "generic_error"))
        return

    await support_repo.mark_answered(session, ticket_id, db_user.id)
    target_bot = driver_bot if ticket.persona == SupportPersona.DRIVER else passenger_bot
    target_user = await users_repo.get_or_create_user(session, ticket.user_id, "")
    try:
        await target_bot.send_message(ticket.user_id, t(target_user.language.value, "support_reply_incoming", text=message.text))
    except Exception:
        pass
    await message.answer(t(lang, "support_reply_sent"), reply_markup=admin_main_menu(lang))
