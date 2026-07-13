import asyncio
import logging

import uvicorn

from app.bot import create_admin_dispatcher, create_bot, create_driver_dispatcher, create_passenger_dispatcher
from app.config import settings
from app.database.engine import init_db
from app.database.seed import seed_defaults
from app.scheduler.jobs import setup_scheduler
from app.webapp.server import app as webapp

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def main() -> None:
    await init_db()
    await seed_defaults()

    passenger_bot = create_bot(settings.PASSENGER_BOT_TOKEN)
    driver_bot = create_bot(settings.DRIVER_BOT_TOKEN)
    admin_bot = create_bot(settings.ADMIN_BOT_TOKEN)

    passenger_dp = create_passenger_dispatcher(driver_bot, admin_bot)
    driver_dp = create_driver_dispatcher(driver_bot, passenger_bot, admin_bot)
    admin_dp = create_admin_dispatcher(passenger_bot, driver_bot)

    scheduler = setup_scheduler(passenger_bot, driver_bot)
    scheduler.start()

    for bot in (passenger_bot, driver_bot, admin_bot):
        await bot.delete_webhook(drop_pending_updates=True)

    # aiogram's Dispatcher.start_polling() installs its own SIGINT/SIGTERM handler via
    # loop.add_signal_handler, and only one handler can be registered per signal at a
    # time — with three dispatchers running concurrently, each registration silently
    # clobbers the previous one, so at most one bot would actually stop on shutdown.
    # Let uvicorn own OS signal handling (it already does this correctly) and stop
    # every dispatcher once it exits.
    server = uvicorn.Server(uvicorn.Config(webapp, host="0.0.0.0", port=settings.PORT, log_level="info"))
    polling_tasks = [
        asyncio.create_task(passenger_dp.start_polling(passenger_bot, handle_signals=False)),
        asyncio.create_task(driver_dp.start_polling(driver_bot, handle_signals=False)),
        asyncio.create_task(admin_dp.start_polling(admin_bot, handle_signals=False)),
    ]
    try:
        await server.serve()
    finally:
        await asyncio.gather(passenger_dp.stop_polling(), driver_dp.stop_polling(), admin_dp.stop_polling())
        for task in polling_tasks:
            task.cancel()
        scheduler.shutdown(wait=False)
        for bot in (passenger_bot, driver_bot, admin_bot):
            await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down.")
