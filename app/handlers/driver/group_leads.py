import logging

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import GroupLead
from app.i18n import t
from app.keyboards.driver import group_lead_resolved_kb
from app.repositories import cities as cities_repo
from app.repositories import group_leads as group_leads_repo
from app.repositories import trips as trips_repo
from app.services.group_leads import build_lead_text

logger = logging.getLogger(__name__)

router = Router(name="driver_group_leads")


async def _resolved_text(session: AsyncSession, lang: str, lead: GroupLead, suffix_key: str) -> str:
    """Rebuilds the original notification (passenger name, city, quoted message) and
    appends a status line — so a resolved lead still shows who/where it was about,
    instead of collapsing to a bare "you took it" with no context (see
    build_lead_text)."""
    to_city = await cities_repo.get_city(session, lead.to_city_id)
    to_city_name = to_city.name(lang) if to_city else ""
    base = build_lead_text(lang, to_city_name, lead.passenger_name, lead.text)
    return f"{base}\n\n{t(lang, suffix_key)}"


@router.callback_query(F.data.startswith("grouplead_claim:"))
async def claim_group_lead(callback: CallbackQuery, session: AsyncSession, lang: str, driver_bot: Bot) -> None:
    lead_id = int(callback.data.split(":", 1)[1])
    driver_id = callback.from_user.id

    lead = await group_leads_repo.get_lead(session, lead_id)
    if not lead:
        await callback.answer(t(lang, "generic_error"), show_alert=True)
        return

    won = await group_leads_repo.claim_lead(session, lead_id, driver_id)
    if not won:
        try:
            await callback.message.edit_text(
                await _resolved_text(session, lang, lead, "group_lead_taken_by_other"),
                reply_markup=group_lead_resolved_kb(lang, lead.group_message_url, lead.passenger_username),
            )
        except Exception:
            pass
        await callback.answer(t(lang, "group_lead_claim_too_late"), show_alert=True)
        return

    try:
        await callback.message.edit_text(
            await _resolved_text(session, lang, lead, "group_lead_claimed_by_you"),
            reply_markup=group_lead_resolved_kb(lang, lead.group_message_url, lead.passenger_username),
        )
    except Exception:
        pass
    await callback.answer(t(lang, "group_lead_claim_success"))

    for notification in await group_leads_repo.other_notifications(session, lead_id, driver_id):
        result = await trips_repo.driver_with_user(session, notification.driver_id)
        other_lang = result[1].language.value if result else lang
        try:
            await driver_bot.edit_message_text(
                await _resolved_text(session, other_lang, lead, "group_lead_taken_by_other"),
                chat_id=notification.driver_id,
                message_id=notification.message_id,
                reply_markup=group_lead_resolved_kb(other_lang, lead.group_message_url, lead.passenger_username),
            )
        except Exception:
            logger.warning(
                "Failed to mark group lead %s as taken for driver %s", lead_id, notification.driver_id
            )
