import hashlib
import hmac
import math
import time

from app.config import settings

NEARBY_RADIUS_KM = 2.0
TOKEN_TTL_SECONDS = 6 * 3600


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def is_near_city(lat: float, lng: float, city_lat: float, city_lng: float, radius_km: float = 15.0) -> bool:
    return haversine_km(lat, lng, city_lat, city_lng) <= radius_km


def make_tracking_token(trip_id: int, expires_at: int | None = None) -> str:
    """HMAC-signed token so tracking links can't be forged or guessed for another trip."""
    exp = expires_at or int(time.time()) + TOKEN_TTL_SECONDS
    payload = f"{trip_id}:{exp}"
    sig = hmac.new(settings.GEO_HMAC_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_tracking_token(token: str) -> int | None:
    """Returns the trip_id if the token is valid and not expired, else None."""
    try:
        trip_id_s, exp_s, sig = token.split(":")
        payload = f"{trip_id_s}:{exp_s}"
        expected = hmac.new(settings.GEO_HMAC_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        if int(exp_s) < int(time.time()):
            return None
        return int(trip_id_s)
    except (ValueError, AttributeError):
        return None
