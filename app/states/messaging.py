from aiogram.fsm.state import State, StatesGroup


class RelayMessage(StatesGroup):
    typing = State()
