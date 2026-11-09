from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.models.domain import BookingDB
from app.models.schemas import BookingCreate, BookingResponse
from fastapi import HTTPException

def create_booking(db: Session, booking_in: BookingCreate, user_id: int):
    if booking_in.startTime >= booking_in.endTime:
        raise HTTPException(status_code=400, detail="Ora de start trebuie să fie anterioară orei de sfârșit.")

    # Verificare suprapunere orară
    conflict = db.query(BookingDB).filter(
        and_(
            BookingDB.facility_id == booking_in.facilityId,
            BookingDB.status == "CONFIRMATA",
            BookingDB.start_time < booking_in.endTime,
            BookingDB.end_time > booking_in.startTime
        )
    ).first()

    if conflict:
        raise HTTPException(
            status_code=409, 
            detail="Facilitatea este deja rezervată în acest interval orar!"
        )

    db_booking = BookingDB(
        facility_id=booking_in.facilityId,
        user_id=user_id,
        start_time=booking_in.startTime,
        end_time=booking_in.endTime,
        tip_rezervare=booking_in.tip_rezervare,
        status="CONFIRMATA",
        cost_baza=50.00,
        cost_echipamente=0.00,
        reducere_aplicata=0.00,
        cost_total=50.00
    )
    db.add(db_booking)
    db.commit()
    db.refresh(db_booking)

    return BookingResponse(
        id=db_booking.id,
        facilityId=db_booking.facility_id,
        userId=db_booking.user_id,
        startTime=db_booking.start_time,
        endTime=db_booking.end_time,
        status=str(db_booking.status),
        tip_rezervare=str(db_booking.tip_rezervare),
        cost_total=float(db_booking.cost_total)
    )
def get_all_bookings(db: Session):
    db_bookings = db.query(BookingDB).all()
    result = []
    for b in db_bookings:
        result.append(BookingResponse(
            id=b.id,
            facilityId=b.facility_id,
            userId=b.user_id,
            startTime=b.start_time,
            endTime=b.end_time,
            status=str(b.status),
            tip_rezervare=str(b.tip_rezervare),
            cost_total=float(b.cost_total)
        ))
    return result