from pydantic import BaseModel, EmailStr, Field, model_validator
from typing import Optional, List, Literal, Annotated
from enum import Enum
from datetime import datetime

class RoleEnum(str, Enum):
    STUDENT = "STUDENT"
    CADRU_DIDACTIC = "CADRU_DIDACTIC"
    UTILIZATOR_EXTERN = "UTILIZATOR_EXTERN"
    SEF_SEMIGRUPA = "SEF_SEMIGRUPA"
    ADMINISTRATOR = "ADMINISTRATOR"

class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str = Field(min_length=12)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class AuthToken(BaseModel):
    accessToken: str
    expiresIn: int
    tokenType: str = "bearer"

class User(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: RoleEnum

class BookingType(str, Enum):
    ORE_DIDACTICE = "ORE_DIDACTICE"
    CONCURS = "CONCURS"
    UTILIZATOR_EXTERN = "UTILIZATOR_EXTERN"


class OpeningHours(BaseModel):
    weekday: int = Field(ge=0, le=6)
    opens: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    closes: str = Field(pattern=r"^(([01][0-9]|2[0-3]):[0-5][0-9]|24:00)$")


class FacilityRules(BaseModel):
    openingHours: list[OpeningHours] | None = None
    priorityOrder: list[BookingType] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_rules(self):
        days = set()
        for hours in self.openingHours or []:
            if hours.weekday in days or hours.opens >= hours.closes:
                raise ValueError("Fiecare zi trebuie să aibă un singur interval valid.")
            days.add(hours.weekday)
        if self.priorityOrder and set(self.priorityOrder) != set(BookingType):
            raise ValueError("Ordinea trebuie să includă toate tipurile de rezervare.")
        if len(self.priorityOrder) > len(BookingType):
            raise ValueError("Tipurile de rezervare trebuie să fie distincte.")
        return self


class FacilityInput(FacilityRules):
    name: str
    type: str
    location: str
    capacity: int
    amenities: List[str] = Field(default_factory=list)
    status: str = "DISPONIBILA"
    description: Optional[str] = None
    usageConditions: Optional[str] = None
    hourlyPrice: Optional[float] = Field(default=0.0, ge=0, allow_inf_nan=False)

class Facility(FacilityRules):
    id: int
    name: str
    type: str
    location: str
    capacity: int
    amenities: List[str] = Field(default_factory=list)
    status: str
    description: Optional[str] = None
    usageConditions: Optional[str] = None
    hourlyPrice: float

class BookingQuote(BaseModel):
    base: float
    equipment: float
    discount: float
    total: float
    priorityWarning: str | None = None


class BookingCreate(BaseModel):
    facilityId: int
    startTime: datetime
    endTime: datetime
    tip_rezervare: BookingType = BookingType.UTILIZATOR_EXTERN
    equipment: dict[Annotated[int, Field(gt=0)], Annotated[int, Field(gt=0)]] = Field(default_factory=dict)
    acceptPriority: bool = False
    expectedQuote: BookingQuote | None = None

class BookingResponse(BaseModel):
    id: int
    facilityId: int
    userId: int
    startTime: datetime
    endTime: datetime
    status: str
    tip_rezervare: str
    cost_total: float
    offerExpiresAt: datetime | None = None

    class Config:
        from_attributes = True


class AvailabilitySlot(BaseModel):
    start: datetime
    end: datetime
    status: Literal["free", "occupied", "unavailable"]


class EquipmentInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    costPerHour: float = Field(ge=0, allow_inf_nan=False)
    stock: int = Field(ge=0)


class Equipment(EquipmentInput):
    id: int


class SubscriptionInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    conditions: str = Field(min_length=1)
    price: float = Field(ge=0, allow_inf_nan=False)
    durationDays: int = Field(default=30, ge=1, le=3650)
    discountPercent: float = Field(default=0, ge=0, le=100)
    active: bool = True


class Subscription(SubscriptionInput):
    id: int

class WaitlistAccept(BaseModel):
    expectedQuote: BookingQuote
    acceptPriority: bool = False


class Membership(BaseModel):
    id: int
    planId: int
    name: str
    conditions: str
    price: float
    discountPercent: float
    startedAt: datetime
    endsAt: datetime
    status: Literal["active", "expired", "cancelled"]


class Notification(BaseModel):
    id: int
    bookingId: int | None
    message: str
    createdAt: datetime
    readAt: datetime | None
