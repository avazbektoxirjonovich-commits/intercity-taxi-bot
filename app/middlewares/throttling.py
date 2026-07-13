import logging
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.i18n import t

logger = logging.getLogger(__name__)

RATE_LIMIT_SECONDS = 0.5
NOTICE_COOLDOWN_SECONDS = 3.0


class ThrottlingMiddleware(BaseMiddleware):
    """Limits each Telegram user to one request per RATE_LIMIT_SECONDS, per spec section 7.

    A throttled update used to be dropped in total silence — a double-tapped button on a
    slow connection looked exactly like a broken bot. Now the user gets a one-line notice,
    throttled itself (NOTICE_COOLDOWN_SECONDS) so a burst of taps doesn't turn into a burst
    of "slow down" replies.
    """

    def __init__(self) -> None:
        self._last_seen: dict[int, float] = {}
        self._last_notice: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is not None:
            now = time.monotonic()
            last = self._last_seen.get(user.id, 0.0)
            if now - last < RATE_LIMIT_SECONDS:
                last_notice = self._last_notice.get(user.id, 0.0)
                if now - last_notice >= NOTICE_COOLDOWN_SECONDS:
                    self._last_notice[user.id] = now
                    await self._notify(event, data.get("lang", "uz"))
                return None
            self._last_seen[user.id] = now
        return await handler(event, data)

    @staticmethod
    async def _notify(update: Any, lang: str) -> None:
        try:
            if getattr(update, "callback_query", None):
                await update.callback_query.answer(t(lang, "rate_limited"))
            elif getattr(update, "message", None):
                await update.message.answer(t(lang, "rate_limited"))
        except Exception:
            logger.exception("Failed to send rate-limit notice")
