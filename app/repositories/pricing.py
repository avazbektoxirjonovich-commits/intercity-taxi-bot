from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import PriceSetting, TimeSlotSetting


async def get_price_setting(session: AsyncSession, from_city_id: int, to_city_id: int) -> PriceSetting:
    setting = await session.scalar(
        select(PriceSetting)
        .where(PriceSetting.from_city_id == from_city_id)
        .where(PriceSetting.to_city_id == to_city_id)
    )
    if setting is None:
        setting = PriceSetting(from_city_id=from_city_id, to_city_id=to_city_id, base_price=100_000, surge_multiplier=1.0)
        session.add(setting)
        await session.commit()
        await session.refresh(setting)
    return setting


async def set_base_price(session: AsyncSession, from_city_id: int, to_city_id: int, price: int) -> None:
    setting = await get_price_setting(session, from_city_id, to_city_id)
    setting.base_price = price
    await session.commit()


async def set_surge(session: AsyncSession, from_city_id: int, to_city_id: int, multiplier: float, minutes: int) -> None:
    setting = await get_price_setting(session, from_city_id, to_city_id)
    setting.surge_multiplier = multiplier
    setting.surge_until = datetime.utcnow() + timedelta(minutes=minutes)
    await session.commit()


async def current_price(session: AsyncSession, from_city_id: int, to_city_id: int) -> int:
    setting = await get_price_setting(session, from_city_id, to_city_id)
    if setting.surge_until and setting.surge_until > datetime.utcnow():
        return round(setting.base_price * setting.surge_multiplier)
    return setting.base_price


async def revert_expired_surges(session: AsyncSession) -> None:
    result = await session.execute(select(PriceSetting).where(PriceSetting.surge_until.is_not(None)))
    now = datetime.utcnow()
    for setting in result.scalars().all():
        if setting.surge_until and setting.surge_until <= now:
            setting.surge_multiplier = 1.0
            setting.surge_until = None
    await session.commit()


async def enabled_slot_hours(session: AsyncSession) -> list[int]:
    result = await session.execute(
        select(TimeSlotSetting.slot_start_hour)
        .where(TimeSlotSetting.enabled.is_(True))
        .order_by(TimeSlotSetting.slot_start_hour)
    )
    return [r[0] for r in result.all()]


async def all_slots(session: AsyncSession) -> list[TimeSlotSetting]:
    result = await session.execute(select(TimeSlotSetting).order_by(TimeSlotSetting.slot_start_hour))
    return list(result.scalars().all())


async def toggle_slot(session: AsyncSession, hour: int) -> None:
    setting = await session.scalar(select(TimeSlotSetting).where(TimeSlotSetting.slot_start_hour == hour))
    if setting:
        setting.enabled = not setting.enabled
        await session.commit()
