from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import CargoRequest, CargoStatus


async def create_cargo_request(
    session: AsyncSession,
    sender_id: int,
    from_city_id: int,
    to_city_id: int,
    description: str,
    weight_kg: float | None,
    photo_file_id: str | None,
    pickup_address: str,
    pickup_lat: float | None,
    pickup_lng: float | None,
    dropoff_address: str,
    dropoff_lat: float | None,
    dropoff_lng: float | None,
    sender_phone: str,
    receiver_phone: str,
) -> CargoRequest:
    cargo = CargoRequest(
        sender_id=sender_id,
        from_city_id=from_city_id,
        to_city_id=to_city_id,
        description=description,
        weight_kg=weight_kg,
        photo_file_id=photo_file_id,
        pickup_address=pickup_address,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dropoff_address=dropoff_address,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        sender_phone=sender_phone,
        receiver_phone=receiver_phone,
        status=CargoStatus.PENDING,
    )
    session.add(cargo)
    await session.commit()
    await session.refresh(cargo)
    return cargo


async def get_cargo(session: AsyncSession, cargo_id: int) -> CargoRequest | None:
    return await session.get(CargoRequest, cargo_id)


async def pending_cargo_for_route(session: AsyncSession, from_city_id: int, to_city_id: int) -> list[CargoRequest]:
    result = await session.execute(
        select(CargoRequest)
        .where(CargoRequest.from_city_id == from_city_id)
        .where(CargoRequest.to_city_id == to_city_id)
        .where(CargoRequest.status == CargoStatus.PENDING)
    )
    return list(result.scalars().all())


async def offer_cargo_price(session: AsyncSession, cargo_id: int, driver_id: int, price: int) -> None:
    await session.execute(
        update(CargoRequest).where(CargoRequest.id == cargo_id).values(driver_id=driver_id, price=price)
    )
    await session.commit()


async def accept_cargo(session: AsyncSession, cargo_id: int, trip_id: int) -> None:
    await session.execute(
        update(CargoRequest)
        .where(CargoRequest.id == cargo_id)
        .values(status=CargoStatus.ACCEPTED, trip_id=trip_id)
    )
    await session.commit()


async def set_cargo_status(session: AsyncSession, cargo_id: int, status: CargoStatus) -> None:
    await session.execute(update(CargoRequest).where(CargoRequest.id == cargo_id).values(status=status))
    await session.commit()
