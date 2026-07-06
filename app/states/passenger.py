from aiogram.fsm.state import State, StatesGroup


class SearchTrip(StatesGroup):
    choosing_from_city = State()
    choosing_to_city = State()
    choosing_date = State()
    choosing_slot = State()
    choosing_trip = State()
    choosing_seats = State()
    choosing_seat_location = State()
    choosing_luggage = State()
    choosing_gender_pref = State()
    choosing_pickup = State()
    typing_pickup = State()
    choosing_dropoff = State()
    typing_dropoff = State()
    confirming = State()


class RegisterPhone(StatesGroup):
    waiting_for_phone = State()
