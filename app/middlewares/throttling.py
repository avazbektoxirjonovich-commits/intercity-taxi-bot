import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

RATE_LIMIT_SECONDS = 0.5


class ThrottlingMiddleware(BaseMiddleware):
    """Limits each Telegram user to one request per RATE_LIMIT_SECONDS, per spec section 7."""

    def __init__(self) -> None:
        self._last_seen: dict[int, float] = {}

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
                return None
            self._last_seen[user.id] = now
        return await handler(event, data)
