from aiogram.fsm.state import State, StatesGroup


class RelayMessage(StatesGroup):
    typing = State()


class ColdContact(StatesGroup):
    """A stranger (not yet a booked passenger) reaching out about a trip from the group
    announcement. Kept separate from RelayMessage/booking-scoped relay because there is
    no booking row to validate against — trip.driver_id is the only anchor."""

    typing = State()
