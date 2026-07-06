import asyncio
import logging

import uvicorn

from app.bot import create_admin_dispatcher, create_bot, create_dispatcher
from app.config import settings
from app.database.engine import init_db
from app.database.seed import seed_defaults
from app.scheduler.jobs import setup_scheduler
from app.webapp.server import app as webapp

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def run_webapp() -> None:
    config = uvicorn.Config(webapp, host="0.0.0.0", port=settings.PORT, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()


async def main() -> None:
    await init_db()
    await seed_defaults()

    main_bot = create_bot(settings.BOT_TOKEN)
    admin_bot = create_bot(settings.ADMIN_BOT_TOKEN)

    main_dp = create_dispatcher(admin_bot)
    admin_dp = create_admin_dispatcher(main_bot)

    scheduler = setup_scheduler(main_bot)
    scheduler.start()

    await main_bot.delete_webhook(drop_pending_updates=True)
    await admin_bot.delete_webhook(drop_pending_updates=True)

    try:
        await asyncio.gather(
            main_dp.start_polling(main_bot),
            admin_dp.start_polling(admin_bot),
            run_webapp(),
        )
    finally:
        scheduler.shutdown(wait=False)
        await main_bot.session.close()
        await admin_bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down.")
