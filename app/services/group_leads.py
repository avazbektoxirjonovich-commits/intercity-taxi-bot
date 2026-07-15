import logging
from datetime import datetime, timedelta

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Trip, User
from app.i18n import t
from app.keyboards.driver import group_passenger_lead_kb
from app.repositories import cities as cities_repo
from app.repositories import group_leads as group_leads_repo

logger = logging.getLogger(__name__)

# How far back to look for still-open group leads when a driver opens a new trip.
# Longer than this and the passenger has most likely already found another ride.
PENDING_LEAD_WINDOW = timedelta(hours=2)


def build_lead_text(lang: str, to_city_name: str, passenger_name: str, message_text: str) -> str:
    """The notification body shown to every matching driver — shared by the initial
    send (group_listener.py) and the claim-resolution edit (driver/group_leads.py)
    so a driver's message keeps its passenger/city/quote context even after it's
    updated to show who claimed it."""
    return t(lang, "group_passenger_lead", to_city=to_city_name, name=passenger_name, text=message_text)


async def notify_driver_of_pending_leads(driver_bot: Bot, session: AsyncSession, trip: Trip, driver_user: User) -> None:
    """Called right after a trip is created/announced: surfaces any still-unclaimed
    group-chat leads for that destination from the last PENDING_LEAD_WINDOW, so a
    driver can start filling seats within minutes instead of waiting for a brand new
    group message to happen to match their route."""
    # GroupLead.created_at is DB-side func.now(), which SQLite evaluates in UTC —
    # compare against UTC here too, or a non-UTC server clock makes every lead look
    # older (or younger) than it really is and silently misses real matches.
    leads = await group_leads_repo.unclaimed_leads_to_city(
        session, trip.to_city_id, datetime.utcnow() - PENDING_LEAD_WINDOW, trip.driver_id
    )
    if not leads:
        return
    lang = driver_user.language.value
    to_city = await cities_repo.get_city(session, trip.to_city_id)
    to_city_name = to_city.name(lang) if to_city else ""
    for lead in leads:
        try:
            sent = await driver_bot.send_message(
                trip.driver_id,
                build_lead_text(lang, to_city_name, lead.passenger_name, lead.text),
                reply_markup=group_passenger_lead_kb(lang, lead.id, lead.group_message_url, lead.passenger_username),
            )
            await group_leads_repo.add_notification(session, lead.id, trip.driver_id, sent.message_id)
        except Exception:
            logger.warning("Failed to notify driver %s about pending lead %s on trip creation", trip.driver_id, lead.id)
