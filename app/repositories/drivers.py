from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Driver, DriverStatus, Gender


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


async def pending_drivers(session: AsyncSession) -> list[Driver]:
    result = await session.execute(select(Driver).where(Driver.status == DriverStatus.PENDING))
    return list(result.scalars().all())


async def count_drivers(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Driver)) or 0
