import logging
from datetime import datetime, timedelta

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database.engine import async_session
from app.database.models import BookingStatus, DriverStatus
from app.i18n import t
from app.keyboards.passenger import cancel_warning_kb
from app.repositories import bookings as bookings_repo
from app.repositories import drivers as drivers_repo
from app.repositories import group_leads as group_leads_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.repositories import users as users_repo
from app.services import group_announcements

logger = logging.getLogger(__name__)

# Unclaimed group leads stop being useful for matching after
# group_leads.PENDING_LEAD_WINDOW (2h) — kept a while longer than that in case
# someone wants to look at them, then swept up so the table doesn't grow forever.
STALE_GROUP_LEAD_AGE = timedelta(hours=6)


async def _lang_for(session, user_id: int) -> str:
    user = await users_repo.get_or_create_user(session, user_id, "")
    return user.language.value


async def send_departure_reminders(passenger_bot: Bot) -> None:
    """Remind passengers 1 hour before departure (checked every 5 minutes)."""
    async with async_session() as session:
        now = datetime.now()
        window_start = now + timedelta(minutes=55)
        window_end = now + timedelta(minutes=65)
        for booking in await bookings_repo.bookings_needing_reminder(session, window_start, window_end):
            lang = await _lang_for(session, booking.passenger_id)
            try:
                await passenger_bot.send_message(booking.passenger_id, t(lang, "reminder_1h"))
            except Exception:
                logger.exception("Failed to send reminder for booking %s", booking.id)
            await bookings_repo.mark_reminder_sent(session, booking.id)


async def check_driver_delays(passenger_bot: Bot) -> None:
    """Notify passengers when their driver is 15+ minutes late (checked every 5 minutes)."""
    async with async_session() as session:
        cutoff = datetime.now() - timedelta(minutes=15)
        for trip in await trips_repo.open_trips_departed_by(session, cutoff):
            accepted = await bookings_repo.bookings_for_trip(session, trip.id, BookingStatus.ACCEPTED)
            for booking in accepted:
                if booking.driver_late_notified:
                    continue
                lang = await _lang_for(session, booking.passenger_id)
                try:
                    await passenger_bot.send_message(
                        booking.passenger_id,
                        t(lang, "driver_late_offer_cancel"),
                        reply_markup=cancel_warning_kb(lang, booking.id),
                    )
                except Exception:
                    logger.exception("Failed to notify passenger %s of delay", booking.passenger_id)
                await bookings_repo.mark_driver_late_notified(session, booking.id)


async def cancel_stale_trips(passenger_bot: Bot) -> None:
    """Auto-cancel open trips whose departure passed 30+ minutes ago (checked every 10 minutes)."""
    async with async_session() as session:
        older_than = datetime.now() - timedelta(minutes=30)
        for trip in await trips_repo.stale_open_trips(session, older_than):
            bookings = await bookings_repo.bookings_for_trip(session, trip.id)
            await trips_repo.cancel_trip(session, trip.id)
            trip = await trips_repo.get_trip(session, trip.id)
            await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
            for booking in bookings:
                if booking.status in (BookingStatus.PENDING, BookingStatus.ACCEPTED):
                    lang = await _lang_for(session, booking.passenger_id)
                    try:
                        await passenger_bot.send_message(booking.passenger_id, t(lang, "trip_cancelled_notify_passengers"))
                    except Exception:
                        logger.exception("Failed to notify passenger %s of stale-trip cancellation", booking.passenger_id)
                    await bookings_repo.set_booking_status(session, booking.id, BookingStatus.CANCELLED)


async def revert_expired_surge_prices() -> None:
    """Revert surge multipliers back to 1.0 once their window expires (checked every 15 minutes)."""
    async with async_session() as session:
        await pricing_repo.revert_expired_surges(session)


async def reject_stale_requests(passenger_bot: Bot) -> None:
    """Auto-reject booking requests a driver hasn't answered within 15 minutes (checked every 5 minutes)."""
    async with async_session() as session:
        # Booking.created_at is DB-side func.now(), which SQLite evaluates in UTC —
        # compare against UTC here, or a non-UTC server clock makes every pending
        # booking look older than it really is and it gets rejected almost instantly.
        older_than = datetime.utcnow() - timedelta(minutes=15)
        for booking in await bookings_repo.stale_pending_bookings(session, older_than):
            await bookings_repo.set_booking_status(session, booking.id, BookingStatus.REJECTED)
            from app.database.models import SeatLocation

            await trips_repo.release_seats(
                session, booking.trip_id, booking.seats_count, booking.seat_location == SeatLocation.FRONT
            )
            trip = await trips_repo.get_trip(session, booking.trip_id)
            await group_announcements.sync_trip_announcement(passenger_bot, session, trip)
            lang = await _lang_for(session, booking.passenger_id)
            try:
                await passenger_bot.send_message(booking.passenger_id, t(lang, "booking_rejected_passenger"))
            except Exception:
                logger.exception("Failed to notify passenger %s of auto-rejected booking", booking.passenger_id)


async def notify_departing_now(driver_bot: Bot) -> None:
    """Nudge drivers whose scheduled departure time just passed (checked every 2 minutes)."""
    async with async_session() as session:
        now = datetime.now()
        window_start = now - timedelta(minutes=2)
        for trip in await trips_repo.open_trips_in_now_window(session, window_start, now):
            lang = await _lang_for(session, trip.driver_id)
            try:
                await driver_bot.send_message(trip.driver_id, t(lang, "btn_start_trip"))
            except Exception:
                logger.exception("Failed to notify driver %s about departure window", trip.driver_id)
            await trips_repo.mark_now_notified(session, trip.id)


async def check_expired_subscriptions(driver_bot: Bot) -> None:
    """Block drivers whose monthly subscription has lapsed (checked every 6 hours)."""
    async with async_session() as session:
        for driver in await drivers_repo.expired_subscription_drivers(session, datetime.now()):
            await drivers_repo.set_driver_status(session, driver.user_id, DriverStatus.BLOCKED)
            lang = await _lang_for(session, driver.user_id)
            try:
                await driver_bot.send_message(driver.user_id, t(lang, "driver_subscription_expired_notice"))
            except Exception:
                logger.exception("Failed to notify driver %s of subscription expiry", driver.user_id)


async def bump_trip_announcements(passenger_bot: Bot) -> None:
    """Re-posts every open trip's group announcement so it resurfaces at the bottom of
    the group chat instead of getting buried under other messages (every 30 minutes)."""
    async with async_session() as session:
        await group_announcements.bump_all_announcements(passenger_bot, session)


async def cleanup_stale_group_leads() -> None:
    """Sweeps up group-chat leads nobody claimed within STALE_GROUP_LEAD_AGE (checked
    every hour) — otherwise group_leads/group_lead_notifications grow forever."""
    async with async_session() as session:
        # GroupLead.created_at is DB-side func.now() (UTC) — see reject_stale_requests.
        deleted = await group_leads_repo.delete_stale_unclaimed(session, datetime.utcnow() - STALE_GROUP_LEAD_AGE)
        if deleted:
            logger.info("Cleaned up %d stale unclaimed group lead(s)", deleted)


def setup_scheduler(passenger_bot: Bot, driver_bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(send_departure_reminders, "interval", minutes=5, args=[passenger_bot], id="departure_reminders")
    scheduler.add_job(check_driver_delays, "interval", minutes=5, args=[passenger_bot], id="driver_delays")
    scheduler.add_job(cancel_stale_trips, "interval", minutes=10, args=[passenger_bot], id="stale_trips")
    scheduler.add_job(revert_expired_surge_prices, "interval", minutes=15, args=[], id="revert_surge")
    scheduler.add_job(reject_stale_requests, "interval", minutes=5, args=[passenger_bot], id="stale_requests")
    scheduler.add_job(notify_departing_now, "interval", minutes=2, args=[driver_bot], id="departing_now")
    scheduler.add_job(check_expired_subscriptions, "interval", hours=6, args=[driver_bot], id="expired_subscriptions")
    scheduler.add_job(bump_trip_announcements, "interval", minutes=30, args=[passenger_bot], id="bump_announcements")
    scheduler.add_job(cleanup_stale_group_leads, "interval", hours=1, args=[], id="cleanup_group_leads")
    return scheduler
