from aiogram.fsm.state import State, StatesGroup


class SendCargo(StatesGroup):
    choosing_from_city = State()
    choosing_to_city = State()
    entering_description = State()
    entering_weight = State()
    uploading_photo = State()
    choosing_pickup = State()
    typing_pickup = State()
    choosing_dropoff = State()
    typing_dropoff = State()
    entering_sender_phone = State()
    entering_receiver_phone = State()
    confirming = State()


class OfferCargoPrice(StatesGroup):
    entering_price = State()
