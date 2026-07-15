import logging

from aiogram import Bot, F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.keyboards.driver import group_passenger_lead_kb
from app.repositories import cities as cities_repo
from app.repositories import group_leads as group_leads_repo
from app.repositories import trips as trips_repo
from app.services import group_intent
from app.services.group_leads import build_lead_text

logger = logging.getLogger(__name__)

router = Router(name="group_listener")

_MIN_LEN = 4
_MAX_LEN = 500


def _group_message_url(message: Message) -> str | None:
    chat = message.chat
    if chat.username:
        return f"https://t.me/{chat.username}/{message.message_id}"
    chat_id = str(chat.id)
    if chat_id.startswith("-100"):
        return f"https://t.me/c/{chat_id[4:]}/{message.message_id}"
    return None


@router.message(F.chat.type.in_({"group", "supergroup"}), F.text, ~F.text.startswith("/"))
async def scan_group_message(message: Message, session: AsyncSession, driver_bot: Bot) -> None:
    """Watches every group the passenger bot is a member of for someone announcing
    travel intent ("Toshkentga ketaman") and pings drivers already headed that way.
    Works via free keyword matching by default; set ANTHROPIC_API_KEY (see config.py)
    for AI-based detection instead. Either way, the bot's BotFather Privacy Mode must
    be disabled — otherwise Telegram never delivers plain group text to this handler."""
    text = message.text or ""
    if message.from_user is None or message.from_user.is_bot:
        return
    if not (_MIN_LEN <= len(text) <= _MAX_LEN):
        return

    cities = await cities_repo.list_cities(session)
    if not cities:
        return
    if not group_intent.mentions_known_city(text, cities):
        logger.info("group_listener: no known city mentioned, skipping %r", text)
        return

    to_city_id = await group_intent.detect_destination_city(text, cities)
    if not to_city_id:
        logger.info("group_listener: city mentioned but no travel intent detected in %r", text)
        return

    trips = await trips_repo.open_trips_to_city(session, to_city_id)
    if not trips:
        logger.info("group_listener: destination city_id=%s detected but no open trips there for %r", to_city_id, text)
        return
    to_city = await cities_repo.get_city(session, to_city_id)
    if not to_city:
        return
    logger.info("group_listener: matched %d trip(s) to city_id=%s for %r", len(trips), to_city_id, text)

    passenger = message.from_user
    group_url = _group_message_url(message)
    lead = await group_leads_repo.create_lead(
        session, to_city_id, passenger.full_name, passenger.username, text, group_url
    )

    seen_drivers: set[int] = set()
    for trip in trips:
        if trip.driver_id in seen_drivers:
            continue
        seen_drivers.add(trip.driver_id)
        result = await trips_repo.driver_with_user(session, trip.driver_id)
        if not result:
            continue
        _driver, driver_user = result
        lang = driver_user.language.value
        try:
            sent = await driver_bot.send_message(
                trip.driver_id,
                build_lead_text(lang, to_city.name(lang), passenger.full_name, text),
                reply_markup=group_passenger_lead_kb(lang, lead.id, group_url, passenger.username),
            )
            await group_leads_repo.add_notification(session, lead.id, trip.driver_id, sent.message_id)
            logger.info("group_listener: notified driver %s (lead_id=%s)", trip.driver_id, lead.id)
        except Exception:
            logger.exception("Failed to notify driver %s about a group passenger lead", trip.driver_id)
