import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from app.i18n import t

logger = logging.getLogger(__name__)


def build_router() -> Router:
    """Last-resort router. Must be the final `include_router()` call in a dispatcher —
    it only fires for updates nothing earlier in the chain matched (a stale inline
    button from an old/cleared FSM state, or a message sent in an unexpected state),
    so the user gets a clear hint instead of a silently unresponsive bot."""
    router = Router(name="fallback")

    @router.callback_query()
    async def stale_callback(callback: CallbackQuery, lang: str = "uz") -> None:
        logger.info("Unmatched callback_query data=%r from user %s", callback.data, callback.from_user.id)
        await callback.answer(t(lang, "stale_button"), show_alert=True)

    @router.message(F.chat.type == "private")
    async def unmatched_message(message: Message, lang: str = "uz") -> None:
        # Group chats deliberately get no reply here: group_listener (see
        # app/handlers/group_listener.py) needs to silently read every group message
        # to spot travel intent, and a "tushunmadim" for every unrelated line in the
        # group would spam every member for something the bot didn't even try to act on.
        logger.info("Unmatched message from user %s", message.from_user.id if message.from_user else None)
        await message.answer(t(lang, "unhandled_message"))

    return router
