import hashlib
import hmac
from typing import AsyncIterator
from urllib.parse import parse_qsl

from fastapi import Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.engine import async_session


async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session() as session:
        yield session


def _check_init_data(init_data: str, bot_token: str) -> bool:
    try:
        pairs = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError:
        return False
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return False
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(computed_hash, received_hash)


async def verify_webapp_auth(x_telegram_init_data: str | None = Header(default=None)) -> None:
    """Every Mini App page sends Telegram's signed `initData` on each API call (see
    common.js). Without checking it, these endpoints were fully public — anyone with
    the URL could scrape live trip listings, driver names, plate numbers, and ratings
    with no Telegram session at all. Accepts either bot's token since the same API
    serves the passenger and driver Mini Apps."""
    if not x_telegram_init_data:
        raise HTTPException(status_code=401, detail="missing Telegram WebApp auth")
    for token in (settings.PASSENGER_BOT_TOKEN, settings.DRIVER_BOT_TOKEN):
        if _check_init_data(x_telegram_init_data, token):
            return
    raise HTTPException(status_code=401, detail="invalid Telegram WebApp auth")
