from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.repositories import bookings as bookings_repo
from app.repositories import cities as cities_repo
from app.repositories import pricing as pricing_repo
from app.repositories import trips as trips_repo
from app.services.geo import verify_tracking_token
from app.services.timeslots import available_slots_for_day, slot_bounds, slot_label
from app.webapp.deps import get_session, verify_webapp_auth

router = APIRouter(prefix="/api")

LOCATION_STALE_SECONDS = 90


@router.get("/config")
async def get_config(session: AsyncSession = Depends(get_session)) -> dict:
    cities = await cities_repo.list_cities(session)
    return {
        "yandex_maps_api_key": settings.YANDEX_MAPS_API_KEY,
        "cities": [
            {"id": city.id, "name_uz": city.name_uz, "name_ru": city.name_ru, "lat": city.lat, "lng": city.lng}
            for city in cities
        ],
    }


@router.get("/trips", dependencies=[Depends(verify_webapp_auth)])
async def list_trips(
    from_city_id: int,
    to_city_id: int,
    start: str,
    end: str,
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    try:
        window_start = datetime.fromisoformat(start)
        window_end = datetime.fromisoformat(end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid parameters") from exc

    trips = await trips_repo.search_trips(session, from_city_id, to_city_id, window_start, window_end)
    result = []
    for trip in trips:
        pair = await trips_repo.driver_with_user(session, trip.driver_id)
        if not pair:
            continue
        driver, driver_user = pair
        result.append(
            {
                "trip_id": trip.id,
                "driver_name": driver_user.full_name,
                "rating": driver_user.rating_avg,
                "car_brand": driver.car_brand,
                "car_model": driver.car_model,
                "car_color": driver.car_color,
                "plate_number": driver.plate_number,
                "has_ac": driver.has_ac,
                "has_trunk": driver.has_trunk,
                "has_child_seat": driver.has_child_seat,
                "price_per_seat": trip.price_per_seat,
                "seats_available": trip.seats_available,
                "departure_time": trip.departure_time.isoformat(),
            }
        )
    return result


@router.get("/demand", dependencies=[Depends(verify_webapp_auth)])
async def demand(from_city_id: int, to_city_id: int, day: str, session: AsyncSession = Depends(get_session)) -> list[dict]:
    try:
        target_day = date.fromisoformat(day)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid parameters") from exc

    enabled_hours = await pricing_repo.enabled_slot_hours(session)
    hours = available_slots_for_day(target_day, enabled_hours)
    rows = []
    for hour in hours:
        start, end = slot_bounds(target_day, hour)
        trips = await trips_repo.search_trips(session, from_city_id, to_city_id, start, end, min_seats=0)
        supply = len(trips)
        demand_count = 0
        for trip in trips:
            accepted = await bookings_repo.bookings_for_trip(session, trip.id)
            demand_count += sum(b.seats_count for b in accepted)
        rows.append({"hour": hour, "label": slot_label(hour), "supply": supply, "demand": demand_count})
    return rows


@router.get("/tracking/{trip_id}")
async def tracking_snapshot(trip_id: int, token: str, session: AsyncSession = Depends(get_session)) -> dict:
    verified_id = verify_tracking_token(token)
    if verified_id != trip_id:
        raise HTTPException(status_code=403, detail="invalid or expired token")

    from app.repositories import live_location as live_repo

    trip = await trips_repo.get_trip(session, trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail="trip not found")
    loc = await live_repo.get_location(session, trip_id)
    dest_city = await cities_repo.get_city(session, trip.to_city_id)
    dest = (dest_city.lat, dest_city.lng) if dest_city else (None, None)

    eta_minutes = None
    if loc and dest_city:
        from app.services.geo import haversine_km

        distance = haversine_km(loc.lat, loc.lng, dest[0], dest[1])
        eta_minutes = round(distance / 60 * 60)  # assume ~60 km/h average speed

    stale = bool(loc) and (datetime.now() - loc.updated_at).total_seconds() > LOCATION_STALE_SECONDS

    return {
        "trip_status": trip.status.value,
        "lat": loc.lat if loc else None,
        "lng": loc.lng if loc else None,
        "updated_at": loc.updated_at.isoformat() if loc else None,
        "stale": stale,
        "destination": {"lat": dest[0], "lng": dest[1]},
        "eta_minutes": eta_minutes,
    }
