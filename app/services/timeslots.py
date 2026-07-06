from datetime import date, datetime, time, timedelta

SLOT_HOURS = list(range(0, 24, 2))  # 12 windows: 00-02, 02-04, ..., 22-00


def slot_bounds(day: date, hour: int) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(hour=hour))
    end = start + timedelta(hours=2)
    return start, end


def slot_label(hour: int) -> str:
    end_hour = (hour + 2) % 24
    return f"{hour:02d}:00-{end_hour:02d}:00"


def available_slots_for_day(day: date, enabled_hours: list[int], now: datetime | None = None) -> list[int]:
    """Enabled slot hours for a given day, hiding windows that have already fully passed."""
    now = now or datetime.now()
    result = []
    for hour in enabled_hours:
        _, end = slot_bounds(day, hour)
        if day > now.date() or end > now:
            result.append(hour)
    return result


def is_departing_now(departure_time: datetime, now: datetime | None = None, grace_minutes: int = 30) -> bool:
    """'Hozir' bucket: departure time has passed but within grace_minutes."""
    now = now or datetime.now()
    return departure_time <= now <= departure_time + timedelta(minutes=grace_minutes)
