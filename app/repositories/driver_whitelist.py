from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DriverWhitelistEntry


def normalize_phone(raw: str) -> str:
    """Reduces a phone number to its bare 9-digit Uzbek local form, regardless of
    whether it was typed with a `998` country code, a leading `0`, or neither — so an
    admin-entered number matches whatever format Telegram hands back from the driver's
    shared contact."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits.startswith("998") and len(digits) == 12:
        digits = digits[3:]
    elif digits.startswith("0") and len(digits) == 10:
        digits = digits[1:]
    return digits


def normalize_username(raw: str) -> str:
    return raw.lstrip("@").strip().lower()


async def add_entry(session: AsyncSession, admin_id: int, phone: str | None, username: str | None) -> DriverWhitelistEntry:
    entry = DriverWhitelistEntry(
        phone=normalize_phone(phone) if phone else None,
        username=normalize_username(username) if username else None,
        added_by_admin_id=admin_id,
    )
    session.add(entry)
    await session.commit()
    await session.refresh(entry)
    return entry


async def find_match(session: AsyncSession, phone: str | None, username: str | None) -> DriverWhitelistEntry | None:
    conditions = []
    if phone:
        conditions.append(DriverWhitelistEntry.phone == normalize_phone(phone))
    if username:
        conditions.append(DriverWhitelistEntry.username == normalize_username(username))
    if not conditions:
        return None
    result = await session.execute(
        select(DriverWhitelistEntry)
        .where(DriverWhitelistEntry.consumed_by_user_id.is_(None))
        .where(or_(*conditions))
        .order_by(DriverWhitelistEntry.created_at)
    )
    return result.scalars().first()


async def mark_consumed(session: AsyncSession, entry_id: int, user_id: int) -> None:
    entry = await session.get(DriverWhitelistEntry, entry_id)
    if entry:
        entry.consumed_by_user_id = user_id
        await session.commit()


async def list_entries(session: AsyncSession) -> list[DriverWhitelistEntry]:
    result = await session.execute(select(DriverWhitelistEntry).order_by(DriverWhitelistEntry.created_at.desc()))
    return list(result.scalars().all())


async def delete_entry(session: AsyncSession, entry_id: int) -> None:
    entry = await session.get(DriverWhitelistEntry, entry_id)
    if entry:
        await session.delete(entry)
        await session.commit()


async def release_entry(session: AsyncSession, entry_id: int) -> None:
    """Un-consumes a whitelist entry — e.g. the wrong Telegram account (a family
    member sharing the phone number, a lookalike username) matched it first, locking
    out the intended driver with no way back in until this exists."""
    entry = await session.get(DriverWhitelistEntry, entry_id)
    if entry:
        entry.consumed_by_user_id = None
        await session.commit()
