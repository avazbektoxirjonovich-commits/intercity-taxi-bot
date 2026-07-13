from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.repositories.users import get_or_create_user


class UserContextMiddleware(BaseMiddleware):
    """Ensures a User row exists for the sender and injects `db_user` + `lang` into handler data."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        session = data.get("session")
        if tg_user is not None and session is not None:
            db_user = await get_or_create_user(session, tg_user.id, tg_user.full_name or "", tg_user.username)
            data["db_user"] = db_user
            data["lang"] = db_user.language.value
        return await handler(event, data)
