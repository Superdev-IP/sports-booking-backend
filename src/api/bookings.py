from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from src.db.database import get_db
from src.models.schemas import BookingCreate, BookingResponse, BookingQuote, BookingType
from src.services import booking_service
from typing import List
from src.api.auth import admin_user, user_from_token
from src.models.domain import BookingDB, UserDB

from src.services.availability import stored_time
from src.services.waitlist import refresh_user_waitlist

router = APIRouter(prefix="/api/v1/bookings", tags=["Bookings"])

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(booking_in: BookingCreate, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return booking_service.create_booking(db, booking_in, user)

@router.get("", response_model=List[BookingResponse])
def get_bookings(db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    refresh_user_waitlist(db, user.id)
    return booking_service.get_all_bookings(db, user.id)

@router.get("/types", response_model=list[BookingType])
def get_booking_types(user: UserDB = Depends(user_from_token)):
    return booking_service.BOOKING_TYPES.get(user.rol, [])


@router.post("/quote", response_model=BookingQuote)
def get_quote(data: BookingCreate, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return booking_service.quote_booking(db, data, user)

@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel(booking_id: int, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return booking_service.cancel_booking(db, booking_id, user)


@router.post("/admin/{booking_id}/cancel", response_model=BookingResponse)
def admin_cancel(booking_id: int, db: Session = Depends(get_db), user: UserDB = Depends(admin_user)):
    return booking_service.cancel_booking(db, booking_id, user, admin=True)

@router.get("/admin", response_model=list[BookingResponse], dependencies=[Depends(admin_user)])
def admin_bookings(db: Session = Depends(get_db)):
    rows = db.query(BookingDB).filter(BookingDB.status.in_(["CONFIRMATA", "IN_LISTA_ASTEPTARE"]),
        BookingDB.start_time > stored_time(datetime.now(UTC)),
    )
    return [booking_service.serialize_booking(row) for row in rows.order_by(BookingDB.start_time)]
