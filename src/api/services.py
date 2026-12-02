from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.api.auth import admin_user, user_from_token
from src.db.database import get_db
from src.models.domain import BookingDB, EquipmentDB, SubscriptionDB, UserDB
from src.models.schemas import (
    BookingCreate, BookingResponse, Equipment, EquipmentInput, Subscription, SubscriptionInput,
)
from src.services.availability import is_open, overlapping_bookings, stored_time
from src.services.booking_service import booking_interval, get_facility, serialize_booking

router = APIRouter(prefix="/api/v1", tags=["Services"])


@router.get("/equipment", response_model=list[Equipment])
def list_equipment(db: Session = Depends(get_db)):
    return db.query(EquipmentDB).order_by(EquipmentDB.name).all()


@router.post("/equipment", response_model=Equipment, status_code=201, dependencies=[Depends(admin_user)])
def add_equipment(data: EquipmentInput, db: Session = Depends(get_db)):
    row = EquipmentDB(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/subscriptions", response_model=list[Subscription])
def list_subscription_plans(db: Session = Depends(get_db)):
    return db.query(SubscriptionDB).order_by(SubscriptionDB.name).all()


@router.post("/subscriptions", response_model=Subscription, status_code=201, dependencies=[Depends(admin_user)])
def add_subscription_plan(data: SubscriptionInput, db: Session = Depends(get_db)):
    row = SubscriptionDB(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/subscriptions/{plan_id}", response_model=Subscription, dependencies=[Depends(admin_user)])
def update_subscription_plan(plan_id: int, data: SubscriptionInput, db: Session = Depends(get_db)):
    row = db.get(SubscriptionDB, plan_id)
    if row is None:
        raise HTTPException(404, "Abonamentul nu există.")
    row.name, row.conditions, row.price = data.name, data.conditions, data.price
    db.commit()
    db.refresh(row)
    return row


@router.get("/waitlist", response_model=list[BookingResponse])
def list_waitlist(db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    rows = db.query(BookingDB).filter_by(user_id=user.id, status="IN_LISTA_ASTEPTARE").order_by(BookingDB.start_time)
    return [serialize_booking(row) for row in rows]


@router.post("/waitlist", response_model=BookingResponse, status_code=201)
def join_waitlist(data: BookingCreate, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    start, end = booking_interval(data, user)
    facility = get_facility(db, data.facilityId, lock=True)
    if not is_open(facility, start, end):
        raise HTTPException(409, "Facilitatea nu este disponibilă în acest interval.")
    if not overlapping_bookings(db, start, end).filter_by(facility_id=facility.id).first():
        raise HTTPException(409, "Intervalul este liber. Poți crea o rezervare.")
    fields = dict(
        user_id=user.id, facility_id=facility.id, start_time=stored_time(start), end_time=stored_time(end),
        status="IN_LISTA_ASTEPTARE", tip_rezervare=data.tip_rezervare.value,
    )
    existing = db.query(BookingDB).filter_by(**fields).first()
    if existing:
        return serialize_booking(existing)
    row = BookingDB(**fields)
    db.add(row)
    db.flush()
    result = serialize_booking(row)
    db.commit()
    return result
