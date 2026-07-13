import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import SupportPersona, User
from app.i18n import t
from app.keyboards.admin import support_reply_kb
from app.repositories import support as support_repo
from app.repositories import users as users_repo
from app.states.support import SupportRequest

logger = logging.getLogger(__name__)

CONTACT_SUPPORT_TEXTS = {t("uz", "btn_contact_support"), t("ru", "btn_contact_support")}


def build_router() -> Router:
    """Contact-support flow, shared by the passenger and driver dispatchers. A fresh
    Router is built per call because aiogram routers can only be attached to one
    parent dispatcher at a time."""
    router = Router(name="support")

    @router.message(F.text.in_(CONTACT_SUPPORT_TEXTS))
    async def start_support(message: Message, lang: str, state: FSMContext) -> None:
        await state.set_state(SupportRequest.typing)
        await message.answer(t(lang, "ask_support_message"))

    @router.message(SupportRequest.typing, F.text)
    async def send_support_message(
        message: Message, session: AsyncSession, db_user: User, lang: str, state: FSMContext, admin_bot: Bot, persona: str
    ) -> None:
        await state.clear()
        ticket = await support_repo.create_ticket(session, db_user.id, SupportPersona(persona), message.text)
        await message.answer(t(lang, "support_sent"))

        reached_any = False
        for admin_id in settings.admin_ids:
            admin_user = await users_repo.get_or_create_user(session, admin_id, "")
            admin_lang = admin_user.language.value
            text = t(
                admin_lang,
                "admin_new_support_message",
                name=db_user.full_name,
                persona=t(admin_lang, f"persona_{persona}"),
                text=message.text,
            )
            try:
                await admin_bot.send_message(admin_id, text, reply_markup=support_reply_kb(admin_lang, ticket.id))
                reached_any = True
            except Exception:
                logger.exception("Failed to notify admin %s about support ticket %s", admin_id, ticket.id)
        if not reached_any:
            logger.warning("Support ticket %s created but NO admin could be notified — check ADMIN_IDS and admin bot access", ticket.id)

    return router
