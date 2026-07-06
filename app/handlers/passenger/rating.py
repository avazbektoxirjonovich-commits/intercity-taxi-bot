from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import t
from app.repositories import ratings as ratings_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo

router = Router(name="passenger_rating")


@router.callback_query(F.data.startswith("rate:"))
async def rate_trip(callback: CallbackQuery, session: AsyncSession, db_user, lang: str) -> None:
    _, trip_id_s, stars_s = callback.data.split(":")
    trip_id, stars = int(trip_id_s), int(stars_s)
    trip = await trips_repo.get_trip(session, trip_id)
    if not trip:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return
    saved = await ratings_repo.add_rating(session, trip_id, db_user.id, trip.driver_id, stars)
    if saved:
        await users_repo.add_rating(session, trip.driver_id, stars)
    await callback.message.edit_text(t(lang, "rating_thanks"))
    await callback.answer()
