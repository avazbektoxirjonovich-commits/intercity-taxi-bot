import asyncio
import logging
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.database.engine import async_session
from app.database.models import TripStatus
from app.repositories import live_location as live_repo
from app.repositories import trips as trips_repo
from app.services.geo import verify_tracking_token
from app.webapp.api import LOCATION_STALE_SECONDS

logger = logging.getLogger(__name__)
router = APIRouter()

POLL_INTERVAL_SECONDS = 2.0


@router.websocket("/ws/tracking/{trip_id}")
async def tracking_ws(websocket: WebSocket, trip_id: int, token: str) -> None:
    if verify_tracking_token(token) != trip_id:
        await websocket.close(code=4403)
        return

    await websocket.accept()
    last_payload = None
    try:
        while True:
            async with async_session() as session:
                trip = await trips_repo.get_trip(session, trip_id)
                if not trip:
                    await websocket.close(code=4404)
                    return
                loc = await live_repo.get_location(session, trip_id)

            stale = bool(loc) and (datetime.now() - loc.updated_at).total_seconds() > LOCATION_STALE_SECONDS
            payload = {
                "trip_status": trip.status.value,
                "lat": loc.lat if loc else None,
                "lng": loc.lng if loc else None,
                "updated_at": loc.updated_at.isoformat() if loc else None,
                "stale": stale,
            }
            if payload != last_payload:
                await websocket.send_json(payload)
                last_payload = payload

            if trip.status in (TripStatus.COMPLETED, TripStatus.CANCELLED):
                await websocket.close(code=1000)
                return

            await asyncio.sleep(POLL_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        logger.debug("Tracking client disconnected from trip %s", trip_id)
