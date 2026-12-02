from pydantic import BaseModel, EmailStr
from typing import Optional, List
from enum import Enum
from datetime import datetime

class RoleEnum(str, Enum):
    STUDENT = "STUDENT"
    TEACHER = "TEACHER"
    EXTERNAL = "EXTERNAL"
    GROUP_LEADER = "GROUP_LEADER"
    ADMIN = "ADMIN"

class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class AuthToken(BaseModel):
    accessToken: str
    expiresIn: int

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
    amenities: List[str] = []
    description: Optional[str] = None
    usageConditions: Optional[str] = None
    hourlyPrice: Optional[float] = 0.0

class Facility(BaseModel):
    id: int
    name: str
    type: str
    location: str
    capacity: int
    amenities: List[str] = []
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