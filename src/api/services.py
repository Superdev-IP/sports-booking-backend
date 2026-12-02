from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.api.auth import admin_user, user_from_token
from src.db.database import get_db
from src.models.domain import BookingDB, BookingEquipmentDB, EquipmentDB, SubscriptionDB, MembershipDB, NotificationDB, UserDB
from src.models.schemas import (
    BookingCreate, BookingResponse, Equipment, EquipmentInput, Subscription, SubscriptionInput, Membership, Notification, WaitlistAccept, BookingQuote,
)
from src.services.availability import is_open, overlapping_bookings, stored_time
from src.services.booking_service import booking_interval, cancel_booking, get_facility, serialize_booking, waitlist_offer

from src.services.memberships import change_membership, serialize_membership
from src.services.notifications import notify, serialize_notification
from src.services.waitlist import active_offers, advance_waitlist, refresh_user_waitlist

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


@router.put("/equipment/{item_id}", response_model=Equipment, dependencies=[Depends(admin_user)])
def update_equipment(item_id: int, data: EquipmentInput, db: Session = Depends(get_db)):
    row = db.get(EquipmentDB, item_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Echipamentul nu există.")
    if data.stock < row.stock:
        now = stored_time(datetime.now(UTC))
        reservations = db.query(BookingDB.start_time, BookingDB.end_time, BookingEquipmentDB.quantity).join(
            BookingEquipmentDB, BookingEquipmentDB.booking_id == BookingDB.id,
        ).filter(BookingEquipmentDB.equipment_id == item_id, BookingDB.status == "CONFIRMATA", BookingDB.end_time > now)
        changes = []
        for start, end, quantity in reservations:
            changes.extend([(max(start, now), quantity), (end, -quantity)])
        in_use = 0
        for _, change in sorted(changes):
            in_use += change
            if in_use > data.stock:
                raise HTTPException(409, "Stocul trebuie să acopere rezervările confirmate.")
    row.name, row.costPerHour, row.stock = data.name, data.costPerHour, data.stock
    db.commit()
    db.refresh(row)
    return row


@router.get("/subscriptions", response_model=list[Subscription])
def list_subscription_plans(db: Session = Depends(get_db)):
    return db.query(SubscriptionDB).filter_by(active=True).order_by(SubscriptionDB.name).all()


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
    for field, value in data.model_dump().items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return row


@router.get("/waitlist", response_model=list[BookingResponse])
def list_waitlist(db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    refresh_user_waitlist(db, user.id)
    rows = db.query(BookingDB).filter_by(user_id=user.id, status="IN_LISTA_ASTEPTARE").order_by(BookingDB.start_time)
    return [serialize_booking(row) for row in rows]


@router.post("/waitlist", response_model=BookingResponse, status_code=201)
def join_waitlist(data: BookingCreate, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    start, end = booking_interval(data, user)
    facility = get_facility(db, data.facilityId, lock=True)
    if not is_open(facility, start, end):
        raise HTTPException(409, "Facilitatea nu este disponibilă în acest interval.")
    advance_waitlist(db, facility)
    confirmed = overlapping_bookings(db, start, end).filter_by(facility_id=facility.id).first()
    if not confirmed and not active_offers(db, facility.id, start, end).first():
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
    notify(db, user.id, "Cererea a fost adăugată pe lista de așteptare.", row.id)
    result = serialize_booking(row)
    db.commit()
    return result

@router.post("/waitlist/{booking_id}/withdraw", response_model=BookingResponse)
def withdraw(booking_id: int, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return cancel_booking(db, booking_id, user, waitlist=True)


@router.get("/waitlist/{booking_id}/quote", response_model=BookingQuote)
def offer_quote(booking_id: int, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return waitlist_offer(db, booking_id, user)


@router.post("/waitlist/{booking_id}/accept", response_model=BookingResponse)
def accept_offer(booking_id: int, data: WaitlistAccept, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return waitlist_offer(db, booking_id, user, data)


@router.get("/subscriptions/admin/plans", response_model=list[Subscription], dependencies=[Depends(admin_user)])
def admin_plans(db: Session = Depends(get_db)):
    return db.query(SubscriptionDB).order_by(SubscriptionDB.name).all()


@router.get("/subscriptions/mine", response_model=list[Membership])
def my_memberships(db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    rows = db.query(MembershipDB).filter_by(user_id=user.id).order_by(MembershipDB.id.desc())
    return [serialize_membership(row) for row in rows]


@router.post("/subscriptions/{plan_id}/subscribe", response_model=Membership)
def subscribe(plan_id: int, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return change_membership(db, user.id, plan_id)


@router.post("/subscriptions/mine/{membership_id}/cancel", response_model=Membership)
def unsubscribe(membership_id: int, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    return change_membership(db, user.id, None, membership_id)


@router.get("/notifications", response_model=list[Notification])
def notifications(db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    refresh_user_waitlist(db, user.id)
    rows = db.query(NotificationDB).filter_by(user_id=user.id).order_by(NotificationDB.id.desc()).limit(100)
    return [serialize_notification(row) for row in rows]


@router.post("/notifications/{notification_id}/read", response_model=Notification)
def mark_read(notification_id: int, db: Session = Depends(get_db), user: UserDB = Depends(user_from_token)):
    row = db.query(NotificationDB).filter_by(id=notification_id, user_id=user.id).with_for_update().first()
    if row is None:
        raise HTTPException(404, "Notificarea nu există.")
    if row.read_at is None:
        row.read_at = stored_time(datetime.now(UTC))
    result = serialize_notification(row)
    db.commit()
    return result
