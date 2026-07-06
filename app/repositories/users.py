from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Language, User


async def get_or_create_user(session: AsyncSession, tg_id: int, full_name: str) -> User:
    user = await session.get(User, tg_id)
    if user is None:
        user = User(id=tg_id, full_name=full_name)
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user


async def set_language(session: AsyncSession, tg_id: int, language: Language) -> None:
    user = await session.get(User, tg_id)
    if user:
        user.language = language
        user.language_chosen = True
        await session.commit()


async def set_phone(session: AsyncSession, tg_id: int, phone: str) -> None:
    user = await session.get(User, tg_id)
    if user:
        user.phone = phone
        await session.commit()


async def set_driver_mode(session: AsyncSession, tg_id: int, is_driver_mode: bool) -> None:
    user = await session.get(User, tg_id)
    if user:
        user.is_driver_mode = is_driver_mode
        await session.commit()


async def add_rating(session: AsyncSession, tg_id: int, stars: int) -> None:
    user = await session.get(User, tg_id)
    if user:
        user.rating_sum += stars
        user.rating_count += 1
        await session.commit()


async def count_users(session: AsyncSession) -> int:
    from sqlalchemy import func

    return await session.scalar(select(func.count()).select_from(User)) or 0


async def all_user_ids(session: AsyncSession, drivers_only: bool = False, passengers_only: bool = False) -> list[int]:
    from app.database.models import Driver

    if drivers_only:
        rows = await session.execute(select(Driver.user_id))
        return [r[0] for r in rows.all()]
    if passengers_only:
        rows = await session.execute(select(User.id).where(User.id.not_in(select(Driver.user_id))))
        return [r[0] for r in rows.all()]
    rows = await session.execute(select(User.id))
    return [r[0] for r in rows.all()]
