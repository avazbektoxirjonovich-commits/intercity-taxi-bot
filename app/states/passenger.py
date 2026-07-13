from aiogram.fsm.state import State, StatesGroup


class SearchTrip(StatesGroup):
    choosing_from_city = State()
    choosing_to_city = State()
    choosing_date = State()
    choosing_slot = State()
    choosing_trip = State()
    choosing_seats = State()
    choosing_pickup = State()
    typing_pickup = State()
    choosing_dropoff = State()
    typing_dropoff = State()
    choosing_payment = State()
    confirming = State()


class RegisterPhone(StatesGroup):
    waiting_for_phone = State()
