from aiogram.fsm.state import State, StatesGroup


class SupportRequest(StatesGroup):
    typing = State()
