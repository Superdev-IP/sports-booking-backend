from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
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
    role: str

class FacilityInput(BaseModel):
    name: str
    type: str
    location: str
    capacity: int
    amenities: List[str] = Field(default_factory=list)
    status: str = "DISPONIBILA"
    description: Optional[str] = None
    usageConditions: Optional[str] = None
    hourlyPrice: Optional[float] = 0.0

class Facility(BaseModel):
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

class BookingCreate(BaseModel):
    facilityId: int
    startTime: datetime
    endTime: datetime
    tip_rezervare: str = "UTILIZATOR_EXTERN"

class BookingResponse(BaseModel):
    id: int
    facilityId: int
    userId: int
    startTime: datetime
    endTime: datetime
    status: str
    tip_rezervare: str
    cost_total: float

    class Config:
        from_attributes = True
