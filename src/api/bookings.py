from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from src.db.database import get_db
from src.models.schemas import BookingCreate, BookingResponse
from src.services import booking_service
from typing import List

router = APIRouter(prefix="/api/v1/bookings", tags=["Bookings"])

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(booking_in: BookingCreate, db: Session = Depends(get_db)):
    current_user_id = 1 
    return booking_service.create_booking(db, booking_in, current_user_id)

@router.get("", response_model=List[BookingResponse])
def get_bookings(db: Session = Depends(get_db)):
    return booking_service.get_all_bookings(db)