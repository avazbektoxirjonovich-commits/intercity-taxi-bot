from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import GroupLead, GroupLeadNotification


async def create_lead(
    session: AsyncSession,
    to_city_id: int,
    passenger_name: str,
    passenger_username: str | None,
    text: str,
    group_message_url: str | None,
) -> GroupLead:
    lead = GroupLead(
        to_city_id=to_city_id,
        passenger_name=passenger_name,
        passenger_username=passenger_username,
        text=text,
        group_message_url=group_message_url,
    )
    session.add(lead)
    await session.commit()
    await session.refresh(lead)
    return lead


async def add_notification(session: AsyncSession, lead_id: int, driver_id: int, message_id: int) -> None:
    session.add(GroupLeadNotification(lead_id=lead_id, driver_id=driver_id, message_id=message_id))
    await session.commit()


async def get_lead(session: AsyncSession, lead_id: int) -> GroupLead | None:
    return await session.get(GroupLead, lead_id)


async def claim_lead(session: AsyncSession, lead_id: int, driver_id: int) -> bool:
    """Atomically marks `lead_id` as claimed by `driver_id` — the WHERE clause means
    only the first caller among any number of concurrent taps actually flips the
    row, so `rowcount` alone tells the caller whether they won the race."""
    result = await session.execute(
        update(GroupLead)
        .where(GroupLead.id == lead_id)
        .where(GroupLead.claimed_by_driver_id.is_(None))
        # created_at is DB-side func.now(), which SQLite evaluates in UTC — use the
        # same clock here (see unclaimed_leads_to_city) so claimed_at stays comparable.
        .values(claimed_by_driver_id=driver_id, claimed_at=datetime.utcnow())
    )
    await session.commit()
    return result.rowcount > 0


async def other_notifications(session: AsyncSession, lead_id: int, exclude_driver_id: int) -> list[GroupLeadNotification]:
    result = await session.execute(
        select(GroupLeadNotification)
        .where(GroupLeadNotification.lead_id == lead_id)
        .where(GroupLeadNotification.driver_id != exclude_driver_id)
    )
    return list(result.scalars().all())


async def unclaimed_leads_to_city(
    session: AsyncSession, to_city_id: int, since: datetime, exclude_driver_id: int, limit: int = 10
) -> list[GroupLead]:
    """Still-open leads for `to_city_id` from the last `since` window that
    `exclude_driver_id` hasn't already been pinged about — used to surface pending
    group-chat passengers the moment a driver opens a matching trip, instead of
    only reacting to brand-new group messages going forward."""
    already_notified = select(GroupLeadNotification.lead_id).where(GroupLeadNotification.driver_id == exclude_driver_id)
    result = await session.execute(
        select(GroupLead)
        .where(GroupLead.to_city_id == to_city_id)
        .where(GroupLead.claimed_by_driver_id.is_(None))
        .where(GroupLead.created_at >= since)
        .where(GroupLead.id.not_in(already_notified))
        .order_by(GroupLead.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def delete_stale_unclaimed(session: AsyncSession, older_than: datetime) -> int:
    """Drops unclaimed leads nobody took within `older_than` — by that point the
    passenger has almost certainly found another ride, so keeping the row only adds
    unbounded clutter (and keeps padding the `already_notified` exclusion list every
    matching driver query has to scan). Claimed leads are left alone as a record of
    what actually got matched."""
    stale_ids = select(GroupLead.id).where(GroupLead.claimed_by_driver_id.is_(None)).where(GroupLead.created_at < older_than)
    await session.execute(delete(GroupLeadNotification).where(GroupLeadNotification.lead_id.in_(stale_ids)))
    result = await session.execute(delete(GroupLead).where(GroupLead.id.in_(stale_ids)))
    await session.commit()
    return result.rowcount
