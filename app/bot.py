from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.handlers import common as common_handlers
from app.handlers import webapp_data
from app.handlers.admin import panel as admin_panel
from app.handlers.cargo import flow as cargo_flow
from app.handlers.driver import registration as driver_registration
from app.handlers.driver import requests as driver_requests
from app.handlers.driver import tracking as driver_tracking
from app.handlers.driver import trips as driver_trips
from app.handlers import messaging
from app.handlers.passenger import my_trips as passenger_my_trips
from app.handlers.passenger import rating as passenger_rating
from app.handlers.passenger import search as passenger_search
from app.middlewares.db import DbSessionMiddleware
from app.middlewares.throttling import ThrottlingMiddleware
from app.middlewares.user_context import UserContextMiddleware


def create_bot(token: str) -> Bot:
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def create_dispatcher(admin_bot: Bot) -> Dispatcher:
    """Dispatcher for the passenger/driver-facing 'Viloyat Taxi' bot. No admin panel here anymore —
    that lives on its own bot (see create_admin_dispatcher). `admin_bot` is stashed in
    workflow_data because some notifications (e.g. new driver applications with
    approve/block buttons) must be sent FROM the admin bot, so the resulting button
    taps route back to the admin dispatcher where those callback handlers live."""
    dp = Dispatcher(storage=MemoryStorage())
    dp["admin_bot"] = admin_bot

    dp.update.outer_middleware(DbSessionMiddleware())
    dp.update.outer_middleware(UserContextMiddleware())
    dp.update.outer_middleware(ThrottlingMiddleware())

    dp.include_router(driver_registration.router)
    dp.include_router(driver_trips.router)
    dp.include_router(driver_requests.router)
    dp.include_router(driver_tracking.router)
    dp.include_router(passenger_search.router)
    dp.include_router(passenger_my_trips.router)
    dp.include_router(passenger_rating.router)
    dp.include_router(cargo_flow.router)
    dp.include_router(messaging.router)
    dp.include_router(webapp_data.router)
    dp.include_router(common_handlers.router)

    return dp


def create_admin_dispatcher(main_bot: Bot) -> Dispatcher:
    """Dispatcher for the separate admin-only bot. Broadcasts and driver approval
    notifications must reach passengers/drivers who only ever talked to the main
    bot, so `main_bot` is stashed in workflow_data for those handlers to use."""
    dp = Dispatcher(storage=MemoryStorage())
    dp["main_bot"] = main_bot

    dp.update.outer_middleware(DbSessionMiddleware())
    dp.update.outer_middleware(UserContextMiddleware())
    dp.update.outer_middleware(ThrottlingMiddleware())

    dp.include_router(admin_panel.router)
    dp.include_router(admin_panel.unauthorized_router)

    return dp
