from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Driver, DriverStatus, Gender

SUBSCRIPTION_PERIOD_DAYS = 30


def normalize_plate(raw: str) -> str:
    return "".join(ch for ch in raw if ch.isalnum()).upper()


async def plate_in_use(session: AsyncSession, plate_number: str, exclude_user_id: int | None = None) -> bool:
    """Two different drivers registering with the same plate is a real trust/safety
    gap for passengers — they'd see two "different" cars in search results that are
    actually indistinguishable by plate."""
    normalized = normalize_plate(plate_number)
    result = await session.execute(select(Driver))
    for driver in result.scalars().all():
        if driver.user_id == exclude_user_id:
            continue
        if normalize_plate(driver.plate_number) == normalized:
            return True
    return False


async def create_driver_application(
    session: AsyncSession,
    user_id: int,
    car_brand: str,
    car_model: str,
    car_color: str,
    plate_number: str,
    car_year: int,
    seats_total: int,
    has_trunk: bool,
    has_ac: bool,
    has_child_seat: bool,
    gender: Gender,
    car_photo_file_id: str,
    license_photo_file_id: str,
) -> Driver:
    driver = await session.get(Driver, user_id)
    if driver is None:
        driver = Driver(user_id=user_id)
        session.add(driver)
    driver.car_brand = car_brand
    driver.car_model = car_model
    driver.car_color = car_color
    driver.plate_number = plate_number
    driver.car_year = car_year
    driver.seats_total = seats_total
    driver.has_trunk = has_trunk
    driver.has_ac = has_ac
    driver.has_child_seat = has_child_seat
    driver.gender = gender
    driver.car_photo_file_id = car_photo_file_id
    driver.license_photo_file_id = license_photo_file_id
    driver.status = DriverStatus.PENDING
    await session.commit()
    await session.refresh(driver)
    return driver


async def get_driver(session: AsyncSession, user_id: int) -> Driver | None:
    return await session.get(Driver, user_id)


async def set_driver_status(session: AsyncSession, user_id: int, status: DriverStatus) -> Driver | None:
    driver = await session.get(Driver, user_id)
    if driver:
        driver.status = status
        await session.commit()
    return driver


async def all_drivers(session: AsyncSession) -> list[Driver]:
    result = await session.execute(select(Driver).order_by(Driver.created_at.desc()))
    return list(result.scalars().all())


async def count_drivers(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Driver)) or 0


async def mark_paid(session: AsyncSession, user_id: int) -> Driver | None:
    """Extends the driver's subscription by SUBSCRIPTION_PERIOD_DAYS from whichever is
    later — now, or their current expiry (so early renewals stack instead of being lost).

    Also lifts a BLOCKED status, since blocking in this system is driven by unpaid
    subscriptions (see scheduler.jobs.check_expired_subscriptions) — an admin marking a
    driver paid always means to let them back in, not just extend an inert timestamp."""
    driver = await session.get(Driver, user_id)
    if driver:
        base = driver.subscription_until if driver.subscription_until and driver.subscription_until > datetime.now() else datetime.now()
        driver.subscription_until = base + timedelta(days=SUBSCRIPTION_PERIOD_DAYS)
        if driver.status == DriverStatus.BLOCKED:
            driver.status = DriverStatus.APPROVED
        await session.commit()
    return driver


async def expired_subscription_drivers(session: AsyncSession, now: datetime) -> list[Driver]:
    result = await session.execute(
        select(Driver)
        .where(Driver.status == DriverStatus.APPROVED)
        .where(Driver.subscription_until.is_not(None))
        .where(Driver.subscription_until < now)
    )
    return list(result.scalars().all())
