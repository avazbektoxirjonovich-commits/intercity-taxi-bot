import asyncio
import logging

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import Driver, Trip, TripStatus, User
from app.i18n import t
from app.repositories import cities as cities_repo
from app.repositories import trips as trips_repo

logger = logging.getLogger(__name__)


async def _route_label(session: AsyncSession, from_city_id: int, to_city_id: int) -> str:
    from_city = await cities_repo.get_city(session, from_city_id)
    to_city = await cities_repo.get_city(session, to_city_id)
    return f"{from_city.name('uz')} → {to_city.name('uz')}"


async def _build_announcement(passenger_bot: Bot, session: AsyncSession, trip: Trip, driver: Driver, driver_user: User) -> tuple[str, InlineKeyboardMarkup]:
    route = await _route_label(session, trip.from_city_id, trip.to_city_id)
    text = t(
        "uz",
        "group_trip_announcement",
        driver_name=driver_user.full_name,
        rating=driver_user.rating_avg if driver_user.rating_avg is not None else "—",
        phone=driver_user.phone or "—",
        car_brand=driver.car_brand,
        car_model=driver.car_model,
        car_color=driver.car_color,
        plate=driver.plate_number,
        route=route,
        time=trip.departure_time.strftime("%d.%m %H:%M"),
        price=f"{trip.price_per_seat:,}".replace(",", " "),
        seats=trip.seats_available,
    )
    kb = InlineKeyboardBuilder()
    if driver_user.username:
        kb.button(text=t("uz", "btn_contact_driver"), url=f"https://t.me/{driver_user.username}")
    me = await passenger_bot.get_me()
    kb.button(text=t("uz", "btn_book_trip"), url=f"https://t.me/{me.username}?start=trip_{trip.id}")
    kb.adjust(1)
    return text, kb.as_markup()


async def announce_trip(passenger_bot: Bot, session: AsyncSession, trip: Trip, driver: Driver, driver_user: User) -> None:
    """Posts a new group announcement for a freshly created trip and remembers its
    message id so later seat/status changes can update it in place."""
    if not settings.GROUP_CHAT_ID:
        return
    text, kb = await _build_announcement(passenger_bot, session, trip, driver, driver_user)
    try:
        msg = await passenger_bot.send_message(settings.GROUP_CHAT_ID, text, reply_markup=kb)
        await trips_repo.set_group_message_id(session, trip.id, msg.message_id)
    except Exception:
        logger.exception("Failed to post group announcement for trip %s to chat %s", trip.id, settings.GROUP_CHAT_ID)


async def sync_trip_announcement(passenger_bot: Bot, session: AsyncSession, trip: Trip) -> None:
    """Reflects the trip's current seat count on its existing group message, or removes
    the message once the trip is no longer bookable (started/cancelled/completed/full).
    Call this after anything changes `trip.seats_available` or `trip.status`."""
    if not settings.GROUP_CHAT_ID or not trip.group_message_id:
        return
    if trip.status != TripStatus.OPEN or trip.seats_available <= 0:
        try:
            await passenger_bot.delete_message(settings.GROUP_CHAT_ID, trip.group_message_id)
        except Exception:
            logger.warning("Failed to delete group message %s for trip %s", trip.group_message_id, trip.id)
        await trips_repo.set_group_message_id(session, trip.id, None)
        return

    result = await trips_repo.driver_with_user(session, trip.driver_id)
    if not result:
        return
    driver, driver_user = result
    text, kb = await _build_announcement(passenger_bot, session, trip, driver, driver_user)
    try:
        await passenger_bot.edit_message_text(text, chat_id=settings.GROUP_CHAT_ID, message_id=trip.group_message_id, reply_markup=kb)
    except Exception:
        logger.exception("Failed to edit group announcement for trip %s", trip.id)


async def bump_all_announcements(passenger_bot: Bot, session: AsyncSession) -> None:
    """Re-posts every open trip's group announcement so it resurfaces at the bottom of
    the chat instead of getting buried under other messages (called on an interval)."""
    if not settings.GROUP_CHAT_ID:
        return
    for trip in await trips_repo.open_trips_with_group_message(session):
        result = await trips_repo.driver_with_user(session, trip.driver_id)
        if not result:
            continue
        driver, driver_user = result
        text, kb = await _build_announcement(passenger_bot, session, trip, driver, driver_user)
        try:
            await passenger_bot.delete_message(settings.GROUP_CHAT_ID, trip.group_message_id)
        except Exception:
            logger.warning("Failed to delete group message %s for trip %s during bump", trip.group_message_id, trip.id)
        try:
            msg = await passenger_bot.send_message(settings.GROUP_CHAT_ID, text, reply_markup=kb)
            await trips_repo.set_group_message_id(session, trip.id, msg.message_id)
        except Exception:
            logger.exception("Failed to re-post group announcement for trip %s during bump", trip.id)
        await asyncio.sleep(1)  # Telegram allows ~1 msg/sec to the same group chat
