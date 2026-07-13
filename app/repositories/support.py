from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import SupportPersona, SupportStatus, SupportTicket


async def create_ticket(session: AsyncSession, user_id: int, persona: SupportPersona, message: str) -> SupportTicket:
    ticket = SupportTicket(user_id=user_id, persona=persona, message=message)
    session.add(ticket)
    await session.commit()
    await session.refresh(ticket)
    return ticket


async def get_ticket(session: AsyncSession, ticket_id: int) -> SupportTicket | None:
    return await session.get(SupportTicket, ticket_id)


async def mark_answered(session: AsyncSession, ticket_id: int, admin_id: int) -> None:
    from datetime import datetime

    ticket = await session.get(SupportTicket, ticket_id)
    if ticket:
        ticket.status = SupportStatus.ANSWERED
        ticket.answered_by_admin_id = admin_id
        ticket.answered_at = datetime.now()
        await session.commit()


async def open_tickets(session: AsyncSession) -> list[SupportTicket]:
    rows = await session.execute(
        select(SupportTicket).where(SupportTicket.status == SupportStatus.OPEN).order_by(SupportTicket.created_at)
    )
    return list(rows.scalars().all())
