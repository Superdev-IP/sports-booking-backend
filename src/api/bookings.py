from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from src.db.database import get_db
from src.models.schemas import BookingCreate, BookingResponse, BookingQuote, BookingType
from src.services import booking_service
from typing import List
from src.api.auth import user_from_token
from src.models.domain import UserDB

router = APIRouter(prefix="/api/v1/bookings", tags=["Bookings"])

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(booking_in: BookingCreate, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return booking_service.create_booking(db, booking_in, user)

@router.get("", response_model=List[BookingResponse])
def get_bookings(db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return booking_service.get_all_bookings(db, user.id)

@router.get("/types", response_model=list[BookingType])
def get_booking_types(user: UserDB = Depends(user_from_token)):
    return booking_service.BOOKING_TYPES.get(user.rol, [])


@router.post("/quote", response_model=BookingQuote)
def get_quote(data: BookingCreate, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return booking_service.quote_booking(db, data, user)
