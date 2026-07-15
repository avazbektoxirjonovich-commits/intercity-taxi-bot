import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Language(str, enum.Enum):
    UZ = "uz"
    RU = "ru"


class Gender(str, enum.Enum):
    MALE = "male"
    FEMALE = "female"


class DriverStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    BLOCKED = "blocked"


class TripStatus(str, enum.Enum):
    OPEN = "open"
    STARTED = "started"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class BookingStatus(str, enum.Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class SeatLocation(str, enum.Enum):
    FRONT = "front"
    BACK = "back"
    ANY = "any"


class LuggageType(str, enum.Enum):
    NORMAL = "normal"
    LARGE = "large"
    NEEDS_TRUNK = "needs_trunk"


class GenderPreference(str, enum.Enum):
    FEMALE_DRIVER = "female_driver"
    NOT_OPPOSITE = "not_opposite"
    ANY = "any"


class PaymentMethod(str, enum.Enum):
    CASH = "cash"
    CARD = "card"


class CargoStatus(str, enum.Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class SupportPersona(str, enum.Enum):
    PASSENGER = "passenger"
    DRIVER = "driver"


class SupportStatus(str, enum.Enum):
    OPEN = "open"
    ANSWERED = "answered"


class City(Base):
    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name_uz: Mapped[str] = mapped_column(String(64))
    name_ru: Mapped[str] = mapped_column(String(64))
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def name(self, lang: str) -> str:
        return self.name_ru if lang == "ru" else self.name_uz


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # telegram user id
    full_name: Mapped[str] = mapped_column(String(255), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    language: Mapped[Language] = mapped_column(Enum(Language), default=Language.UZ)
    language_chosen: Mapped[bool] = mapped_column(Boolean, default=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    rating_sum: Mapped[int] = mapped_column(Integer, default=0)
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    driver: Mapped["Driver | None"] = relationship(back_populates="user", uselist=False)

    @property
    def rating_avg(self) -> float:
        if not self.rating_count:
            return 0.0
        return round(self.rating_sum / self.rating_count, 1)


class Driver(Base):
    __tablename__ = "drivers"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), primary_key=True)
    car_brand: Mapped[str] = mapped_column(String(64))
    car_model: Mapped[str] = mapped_column(String(64))
    car_color: Mapped[str] = mapped_column(String(32))
    plate_number: Mapped[str] = mapped_column(String(20))
    car_year: Mapped[int] = mapped_column(Integer)
    seats_total: Mapped[int] = mapped_column(Integer)
    has_trunk: Mapped[bool] = mapped_column(Boolean, default=False)
    has_ac: Mapped[bool] = mapped_column(Boolean, default=False)
    has_child_seat: Mapped[bool] = mapped_column(Boolean, default=False)
    gender: Mapped[Gender] = mapped_column(Enum(Gender))
    car_photo_file_id: Mapped[str] = mapped_column(String(255))
    license_photo_file_id: Mapped[str] = mapped_column(String(255))
    status: Mapped[DriverStatus] = mapped_column(Enum(DriverStatus), default=DriverStatus.PENDING)
    subscription_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="driver")


class PriceSetting(Base):
    """Base/surge price for one directional route (from_city -> to_city)."""

    __tablename__ = "price_settings"
    __table_args__ = (UniqueConstraint("from_city_id", "to_city_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    to_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    base_price: Mapped[int] = mapped_column(Integer, default=100_000)
    surge_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    surge_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class TimeSlotSetting(Base):
    """Global 2-hour departure windows, shared across every route."""

    __tablename__ = "time_slot_settings"
    __table_args__ = (UniqueConstraint("slot_start_hour"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slot_start_hour: Mapped[int] = mapped_column(Integer)  # 0,2,4,...,22
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    driver_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("drivers.user_id"))
    from_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    to_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    departure_time: Mapped[datetime] = mapped_column(DateTime)
    price_per_seat: Mapped[int] = mapped_column(Integer)
    seats_total: Mapped[int] = mapped_column(Integer)
    seats_available: Mapped[int] = mapped_column(Integer)
    front_seat_taken: Mapped[bool] = mapped_column(Boolean, default=False)
    now_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[TripStatus] = mapped_column(Enum(TripStatus), default=TripStatus.OPEN)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    driver: Mapped["Driver"] = relationship()
    from_city: Mapped["City"] = relationship(foreign_keys=[from_city_id])
    to_city: Mapped["City"] = relationship(foreign_keys=[to_city_id])
    bookings: Mapped[list["Booking"]] = relationship(back_populates="trip")


class TripGroupMessage(Base):
    """One trip's announcement message in one group — a trip posted to N configured
    groups (settings.group_chat_ids) has N rows here, so each can be edited/deleted
    independently as seats/status change (see services/group_announcements.py)."""

    __tablename__ = "trip_group_messages"
    __table_args__ = (UniqueConstraint("trip_id", "chat_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(Integer, ForeignKey("trips.id"))
    chat_id: Mapped[int] = mapped_column(BigInteger)
    message_id: Mapped[int] = mapped_column(Integer)


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(Integer, ForeignKey("trips.id"))
    passenger_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    seats_count: Mapped[int] = mapped_column(Integer, default=1)
    seat_location: Mapped[SeatLocation] = mapped_column(Enum(SeatLocation), default=SeatLocation.ANY)
    luggage_type: Mapped[LuggageType] = mapped_column(Enum(LuggageType), default=LuggageType.NORMAL)
    gender_preference: Mapped[GenderPreference] = mapped_column(Enum(GenderPreference), default=GenderPreference.ANY)
    payment_method: Mapped[PaymentMethod] = mapped_column(Enum(PaymentMethod), default=PaymentMethod.CASH)
    pickup_address: Mapped[str] = mapped_column(Text, default="")
    pickup_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_address: Mapped[str] = mapped_column(Text, default="")
    dropoff_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[BookingStatus] = mapped_column(Enum(BookingStatus), default=BookingStatus.PENDING)
    driver_late_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    nearby_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    trip: Mapped["Trip"] = relationship(back_populates="bookings")


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (UniqueConstraint("trip_id", "from_user_id", "to_user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(Integer, ForeignKey("trips.id"))
    from_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    to_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    stars: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class CargoRequest(Base):
    __tablename__ = "cargo_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    from_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    to_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    description: Mapped[str] = mapped_column(String(255))
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    photo_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pickup_address: Mapped[str] = mapped_column(Text, default="")
    pickup_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_address: Mapped[str] = mapped_column(Text, default="")
    dropoff_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    sender_phone: Mapped[str] = mapped_column(String(32))
    receiver_phone: Mapped[str] = mapped_column(String(32))
    price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    driver_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("drivers.user_id"), nullable=True)
    trip_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("trips.id"), nullable=True)
    status: Mapped[CargoStatus] = mapped_column(Enum(CargoStatus), default=CargoStatus.PENDING)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    from_city: Mapped["City"] = relationship(foreign_keys=[from_city_id])
    to_city: Mapped["City"] = relationship(foreign_keys=[to_city_id])


class LiveLocation(Base):
    __tablename__ = "live_locations"

    trip_id: Mapped[int] = mapped_column(Integer, ForeignKey("trips.id"), primary_key=True)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class DriverWhitelistEntry(Base):
    """A phone number or Telegram @username an admin has pre-authorized to become a
    driver, entered via the admin panel instead of reviewing self-submitted applications.
    Consumed once the matching person completes driver registration."""

    __tablename__ = "driver_whitelist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    added_by_admin_id: Mapped[int] = mapped_column(BigInteger)
    consumed_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    persona: Mapped[SupportPersona] = mapped_column(Enum(SupportPersona))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[SupportStatus] = mapped_column(Enum(SupportStatus), default=SupportStatus.OPEN)
    answered_by_admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class GroupLead(Base):
    """A passenger spotted by group_listener announcing travel intent in a group
    chat. One row per detected message; fanned out to every matching driver via
    GroupLeadNotification. `claimed_by_driver_id` is set with an atomic
    UPDATE...WHERE claimed_by_driver_id IS NULL (see repositories/group_leads.py)
    so concurrent "Men olaman" taps can only ever produce one winner."""

    __tablename__ = "group_leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    to_city_id: Mapped[int] = mapped_column(Integer, ForeignKey("cities.id"))
    passenger_name: Mapped[str] = mapped_column(String(255))
    passenger_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    group_message_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    claimed_by_driver_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class GroupLeadNotification(Base):
    """One driver's copy of a GroupLead notification — keeps the chat_id/message_id
    needed to edit that specific message once the lead is claimed (by this driver
    or another one)."""

    __tablename__ = "group_lead_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("group_leads.id"))
    driver_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("drivers.user_id"))
    message_id: Mapped[int] = mapped_column(Integer)
