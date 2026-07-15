import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import ErrorEvent

from app.fsm_storage import JsonFileStorage
from app.handlers import fallback, group_listener, messaging, support
from app.handlers.admin import driver_management
from app.handlers.admin import panel as admin_panel
from app.handlers.admin import support as admin_support
from app.handlers.cargo import driver as cargo_driver
from app.handlers.cargo import sender as cargo_sender
from app.handlers.driver import common as driver_common
from app.handlers.driver import group_leads as driver_group_leads
from app.handlers.driver import registration as driver_registration
from app.handlers.driver import requests as driver_requests
from app.handlers.driver import tracking as driver_tracking
from app.handlers.driver import trips as driver_trips
from app.handlers.driver import webapp_data as driver_webapp_data
from app.handlers.passenger import common as passenger_common
from app.handlers.passenger import my_trips as passenger_my_trips
from app.handlers.passenger import rating as passenger_rating
from app.handlers.passenger import search as passenger_search
from app.handlers.passenger import webapp_data as passenger_webapp_data
from app.i18n import t
from app.middlewares.db import DbSessionMiddleware
from app.middlewares.throttling import ThrottlingMiddleware
from app.middlewares.user_context import UserContextMiddleware

logger = logging.getLogger(__name__)


def create_bot(token: str) -> Bot:
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def _add_common_middlewares(dp: Dispatcher) -> None:
    dp.update.outer_middleware(DbSessionMiddleware())
    dp.update.outer_middleware(UserContextMiddleware())
    dp.update.outer_middleware(ThrottlingMiddleware())


def _register_error_handler(dp: Dispatcher, persona: str) -> None:
    """Without this, any unhandled exception in a handler left the user staring at a
    dead button/chat with zero feedback and nothing in the logs pointing at why."""

    @dp.errors()
    async def on_error(event: ErrorEvent, bot: Bot, lang: str = "uz") -> bool:
        logger.exception("Unhandled error in %s dispatcher while processing update %s", persona, event.update, exc_info=event.exception)
        update = event.update
        chat_id = None
        if update.message:
            chat_id = update.message.chat.id
        elif update.callback_query and update.callback_query.message:
            chat_id = update.callback_query.message.chat.id
        if chat_id:
            try:
                await bot.send_message(chat_id, t(lang, "generic_error"))
            except Exception:
                logger.exception("Failed to notify user %s about handled error", chat_id)
        return True


def create_passenger_dispatcher(driver_bot: Bot, admin_bot: Bot) -> Dispatcher:
    """Dispatcher for the passenger-facing 'Viloyat Taxi' bot. `driver_bot`/`admin_bot`
    are stashed in workflow_data so handlers can notify the driver or admin bots —
    e.g. a new booking must reach the driver on their own bot, and a support
    message must reach the admin bot."""
    dp = Dispatcher(storage=JsonFileStorage("./fsm_state_passenger.json"))
    dp["driver_bot"] = driver_bot
    dp["admin_bot"] = admin_bot
    dp["other_bot"] = driver_bot
    dp["persona"] = "passenger"

    _add_common_middlewares(dp)
    _register_error_handler(dp, "passenger")

    dp.include_router(passenger_common.router)
    dp.include_router(passenger_search.router)
    dp.include_router(passenger_my_trips.router)
    dp.include_router(passenger_rating.router)
    dp.include_router(cargo_sender.router)
    dp.include_router(passenger_webapp_data.router)
    dp.include_router(messaging.build_router())
    dp.include_router(support.build_router())
    dp.include_router(group_listener.router)
    dp.include_router(fallback.build_router())

    return dp


def create_driver_dispatcher(driver_bot: Bot, passenger_bot: Bot, admin_bot: Bot) -> Dispatcher:
    """Dispatcher for the separate driver-only bot. `passenger_bot`/`admin_bot`
    are stashed in workflow_data so handlers can notify the passenger or admin
    bots — e.g. a booking response must reach the passenger on their own bot.
    `driver_bot` is stashed as a self-reference so the driver_management router
    (shared with the admin bot, where `driver_bot` is a different instance) can
    always message a driver through the same parameter name regardless of which
    bot's /admin panel triggered it."""
    dp = Dispatcher(storage=JsonFileStorage("./fsm_state_driver.json"))
    dp["driver_bot"] = driver_bot
    dp["passenger_bot"] = passenger_bot
    dp["admin_bot"] = admin_bot
    dp["other_bot"] = passenger_bot
    dp["persona"] = "driver"

    _add_common_middlewares(dp)
    _register_error_handler(dp, "driver")

    dp.include_router(driver_common.router)
    dp.include_router(driver_management.build_router())
    dp.include_router(driver_registration.router)
    dp.include_router(driver_trips.router)
    dp.include_router(driver_requests.router)
    dp.include_router(driver_group_leads.router)
    dp.include_router(driver_tracking.router)
    dp.include_router(cargo_driver.router)
    dp.include_router(driver_webapp_data.router)
    dp.include_router(messaging.build_router())
    dp.include_router(support.build_router())
    dp.include_router(fallback.build_router())

    return dp


def create_admin_dispatcher(passenger_bot: Bot, driver_bot: Bot) -> Dispatcher:
    """Dispatcher for the separate admin-only bot. `passenger_bot`/`driver_bot`
    are stashed in workflow_data for broadcasts, driver management, and
    support-ticket replies that must reach users on their own bot."""
    dp = Dispatcher(storage=JsonFileStorage("./fsm_state_admin.json"))
    dp["passenger_bot"] = passenger_bot
    dp["driver_bot"] = driver_bot

    _add_common_middlewares(dp)
    _register_error_handler(dp, "admin")

    dp.include_router(admin_panel.router)
    dp.include_router(driver_management.build_router())
    dp.include_router(admin_support.router)
    dp.include_router(admin_panel.unauthorized_router)

    return dp
