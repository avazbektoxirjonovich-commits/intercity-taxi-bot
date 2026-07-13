from aiogram.fsm.state import State, StatesGroup


class AddCityFlow(StatesGroup):
    entering_name_uz = State()
    entering_name_ru = State()
    entering_lat = State()
    entering_lng = State()


class PricingFlow(StatesGroup):
    entering_base_price = State()
    entering_surge_multiplier = State()
    entering_surge_minutes = State()


class BroadcastFlow(StatesGroup):
    entering_text = State()


class AdminSupportReply(StatesGroup):
    typing = State()


class AddDriverFlow(StatesGroup):
    entering_contact = State()
