from aiogram.fsm.state import State, StatesGroup


class RegisterPhone(StatesGroup):
    waiting_for_phone = State()


class DriverRegistration(StatesGroup):
    car_brand = State()
    car_model = State()
    car_color = State()
    plate_number = State()
    car_year = State()
    seats_total = State()
    has_trunk = State()
    has_ac = State()
    has_child_seat = State()
    gender = State()
    car_photo = State()
    license_photo = State()


class CreateTrip(StatesGroup):
    choosing_from_city = State()
    choosing_to_city = State()
    choosing_date = State()
    choosing_slot = State()
    entering_price = State()
    entering_seats = State()
    reviewing = State()
