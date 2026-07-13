from aiogram.filters import Filter
from aiogram.types import CallbackQuery, Message

from app.config import settings
from app.database.models import User


class IsAdmin(Filter):
    async def __call__(self, event: Message | CallbackQuery, db_user: User | None = None) -> bool:
        return bool(db_user) and db_user.id in settings.admin_ids
