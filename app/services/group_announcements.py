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
from app.repositories import trip_group_messages as trip_group_messages_repo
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
        car_brand=driver.car_brand,
        car_model=driver.car_model,
        car_color=driver.car_color,
        plate=driver.plate_number,
        route=route,
        time=trip.departure_time.strftime("%d.%m %H:%M"),
        price=f"{trip.price_per_seat:,}".replace(",", " "),
        seats=trip.seats_available,
    )
    me = await passenger_bot.get_me()
    kb = InlineKeyboardBuilder()
    # Routed through the bot (deep-link, not a raw t.me/<username> link) so a stranger
    # tapping this never opens a first-contact DM straight to the driver's personal
    # account — that pattern is what gets real accounts rate-limited/flagged as spam
    # by Telegram once enough different people start messaging them directly.
    kb.button(text=t("uz", "btn_contact_driver"), url=f"https://t.me/{me.username}?start=contact_{trip.id}")
    kb.button(text=t("uz", "btn_book_trip"), url=f"https://t.me/{me.username}?start=trip_{trip.id}")
    kb.adjust(1)
    return text, kb.as_markup()


async def announce_trip(passenger_bot: Bot, session: AsyncSession, trip: Trip, driver: Driver, driver_user: User) -> None:
    """Posts a new group announcement for a freshly created trip, in every group
    configured via GROUP_CHAT_ID/GROUP_CHAT_IDS, and remembers each message id so
    later seat/status changes can update it in place."""
    chat_ids = settings.group_chat_ids
    if not chat_ids:
        return
    text, kb = await _build_announcement(passenger_bot, session, trip, driver, driver_user)
    for chat_id in chat_ids:
        try:
            if driver.car_photo_file_id:
                msg = await passenger_bot.send_photo(chat_id, driver.car_photo_file_id, caption=text, reply_markup=kb)
            else:
                msg = await passenger_bot.send_message(chat_id, text, reply_markup=kb)
            await trip_group_messages_repo.upsert(session, trip.id, chat_id, msg.message_id)
        except Exception:
            logger.exception("Failed to post group announcement for trip %s to chat %s", trip.id, chat_id)


async def sync_trip_announcement(passenger_bot: Bot, session: AsyncSession, trip: Trip) -> None:
    """Reflects the trip's current seat count on its existing group messages (one per
    configured group), or removes them once the trip is no longer bookable
    (started/cancelled/completed/full). Call this after anything changes
    `trip.seats_available` or `trip.status`."""
    existing = await trip_group_messages_repo.for_trip(session, trip.id)
    if not existing:
        return

    if trip.status != TripStatus.OPEN or trip.seats_available <= 0:
        for row in existing:
            try:
                await passenger_bot.delete_message(row.chat_id, row.message_id)
            except Exception:
                logger.warning("Failed to delete group message %s for trip %s in chat %s", row.message_id, trip.id, row.chat_id)
        await trip_group_messages_repo.delete_all_for_trip(session, trip.id)
        return

    result = await trips_repo.driver_with_user(session, trip.driver_id)
    if not result:
        return
    driver, driver_user = result
    text, kb = await _build_announcement(passenger_bot, session, trip, driver, driver_user)
    for row in existing:
        try:
            if driver.car_photo_file_id:
                await passenger_bot.edit_message_caption(chat_id=row.chat_id, message_id=row.message_id, caption=text, reply_markup=kb)
            else:
                await passenger_bot.edit_message_text(text, chat_id=row.chat_id, message_id=row.message_id, reply_markup=kb)
        except Exception:
            logger.exception("Failed to edit group announcement for trip %s in chat %s", trip.id, row.chat_id)


async def bump_all_announcements(passenger_bot: Bot, session: AsyncSession) -> None:
    """Re-posts every open trip's group announcement (in each configured group) so it
    resurfaces at the bottom of the chat instead of getting buried under other
    messages (called on an interval)."""
    if not settings.group_chat_ids:
        return
    for trip_id in await trip_group_messages_repo.open_trip_ids_with_group_messages(session):
        trip = await trips_repo.get_trip(session, trip_id)
        if not trip:
            continue
        result = await trips_repo.driver_with_user(session, trip.driver_id)
        if not result:
            continue
        driver, driver_user = result
        text, kb = await _build_announcement(passenger_bot, session, trip, driver, driver_user)
        for row in await trip_group_messages_repo.for_trip(session, trip.id):
            try:
                await passenger_bot.delete_message(row.chat_id, row.message_id)
            except Exception:
                logger.warning("Failed to delete group message %s for trip %s during bump", row.message_id, trip.id)
            try:
                if driver.car_photo_file_id:
                    msg = await passenger_bot.send_photo(row.chat_id, driver.car_photo_file_id, caption=text, reply_markup=kb)
                else:
                    msg = await passenger_bot.send_message(row.chat_id, text, reply_markup=kb)
                await trip_group_messages_repo.upsert(session, trip.id, row.chat_id, msg.message_id)
            except Exception:
                logger.exception("Failed to re-post group announcement for trip %s during bump", trip.id)
            await asyncio.sleep(1)  # Telegram allows ~1 msg/sec to the same group chat
