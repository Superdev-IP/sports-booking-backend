from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.domain import BookingDB, BookingEquipmentDB, EquipmentDB, FacilityDB, MembershipDB, UserDB
from src.models.schemas import BookingCreate, BookingQuote, BookingResponse, BookingType, RoleEnum, WaitlistAccept
from src.services.notifications import notify
from src.services.waitlist import WAITING, active_offers, advance_waitlist
from src.services.memberships import active_memberships
from src.services.availability import as_utc, is_open, overlapping_bookings, stored_time

BOOKING_TYPES = {
    RoleEnum.STUDENT: [BookingType.UTILIZATOR_EXTERN],
    RoleEnum.UTILIZATOR_EXTERN: [BookingType.UTILIZATOR_EXTERN],
    RoleEnum.CADRU_DIDACTIC: [BookingType.ORE_DIDACTICE, BookingType.UTILIZATOR_EXTERN],
    RoleEnum.ADMINISTRATOR: list(BookingType),
    RoleEnum.SEF_SEMIGRUPA: [],
}
BOOKING_TYPE_LABELS = {
    BookingType.ORE_DIDACTICE: "ore didactice",
    BookingType.CONCURS: "concursuri",
    BookingType.UTILIZATOR_EXTERN: "rezervări externe",
}


def booking_interval(data: BookingCreate, user: UserDB):
    if data.tip_rezervare not in BOOKING_TYPES.get(user.rol, []):
        raise HTTPException(403, "Rolul tău nu permite acest tip de rezervare.")
    start, end = as_utc(data.startTime), as_utc(data.endTime)
    if start >= end:
        raise HTTPException(400, "Ora de început trebuie să fie anterioară orei de sfârșit.")
    if start < datetime.now(UTC):
        raise HTTPException(400, "Alege un interval viitor.")
    return start, end


def get_facility(db: Session, facility_id: int, lock: bool):
    query = select(FacilityDB).where(FacilityDB.id == facility_id)
    if lock:
        query = query.with_for_update()
    facility = db.scalar(query)
    if facility is None:
        raise HTTPException(404, "Facilitatea nu există")
    return facility


def equipment_rate(db: Session, data: BookingCreate, start: datetime, end: datetime, lock: bool):
    if not data.equipment:
        return Decimal(0)
    query = select(EquipmentDB).where(EquipmentDB.id.in_(data.equipment)).order_by(EquipmentDB.id)
    if lock:
        query = query.with_for_update()
    equipment = db.scalars(query).all()
    if len(equipment) != len(data.equipment):
        raise HTTPException(404, "Un echipament selectat nu există.")

    rate = Decimal(0)
    for item in equipment:
        reservations = overlapping_bookings(db, start, end).join(
            BookingEquipmentDB, BookingEquipmentDB.booking_id == BookingDB.id,
        ).filter(BookingEquipmentDB.equipment_id == item.id).with_entities(
            BookingDB.start_time, BookingDB.end_time, BookingEquipmentDB.quantity,
        )
        changes = []
        for booked_start, booked_end, quantity in reservations:
            changes.extend([(as_utc(booked_start), quantity), (as_utc(booked_end), -quantity)])
        in_use = 0
        for _, change in sorted(changes):
            in_use += change
            if in_use + data.equipment[item.id] > item.stock:
                raise HTTPException(409, f"Stoc insuficient pentru {item.name}.")
        if data.equipment[item.id] > item.stock:
            raise HTTPException(409, f"Stoc insuficient pentru {item.name}.")
        rate += item.costPerHour * data.equipment[item.id]
    return rate


def quote_booking(db: Session, data: BookingCreate, user: UserDB, lock: bool = False, offer_id: int | None = None) -> BookingQuote:
    start, end = booking_interval(data, user)
    facility = get_facility(db, data.facilityId, lock)
    if not is_open(facility, start, end):
        raise HTTPException(409, "Facilitatea nu este disponibilă în acest interval.")
    if lock:
        advance_waitlist(db, facility)
    held = active_offers(db, facility.id, start, end)
    if offer_id is not None:
        held = held.filter(BookingDB.id != offer_id)
    if overlapping_bookings(db, start, end).filter_by(facility_id=facility.id).first() or held.first():
        raise HTTPException(409, "Facilitatea este deja rezervată în acest interval.", headers={"X-Booking-Conflict": "occupied"})

    hours = Decimal(str((end - start).total_seconds())) / 3600
    cents = Decimal("0.01")
    base = (Decimal(str(facility.tarif_orar)) * hours).quantize(cents, rounding=ROUND_HALF_UP)
    equipment = (equipment_rate(db, data, start, end, lock) * hours).quantize(cents, rounding=ROUND_HALF_UP)
    membership = active_memberships(db, user.id, start, end).order_by(
        MembershipDB.discount_percent.desc(),
    ).first()
    student_rate = Decimal(str(settings.student_discount_percent)) if user.rol == RoleEnum.STUDENT else Decimal(0)
    rate = max(student_rate, membership.discount_percent if membership else Decimal(0))
    discount = (base * rate / 100).quantize(cents, rounding=ROUND_HALF_UP)
    warning = None
    if facility.priority_order and facility.priority_order[0] != data.tip_rezervare:
        higher = facility.priority_order[:facility.priority_order.index(data.tip_rezervare)]
        labels = ", ".join(BOOKING_TYPE_LABELS[item] for item in higher)
        warning = f"Acest tip de rezervare are prioritate mai mică decât: {labels}."
    return BookingQuote(base=base, equipment=equipment, discount=discount, total=base + equipment - discount, priorityWarning=warning)


def serialize_booking(row: BookingDB) -> BookingResponse:
    return BookingResponse(
        id=row.id, facilityId=row.facility_id, userId=row.user_id,
        startTime=as_utc(row.start_time), endTime=as_utc(row.end_time),
        status=row.status, tip_rezervare=row.tip_rezervare, cost_total=row.cost_total or 0,
        offerExpiresAt=as_utc(row.offer_expires_at) if row.offer_expires_at else None,
    )


def create_booking(db: Session, data: BookingCreate, user: UserDB):
    quote = quote_booking(db, data, user, lock=True)
    verify_quote(quote, data.expectedQuote, data.acceptPriority)
    row = BookingDB(
        facility_id=data.facilityId, user_id=user.id,
        start_time=stored_time(data.startTime), end_time=stored_time(data.endTime),
        tip_rezervare=data.tip_rezervare.value,
    )
    db.add(row)
    return confirm_booking(db, row, quote, data.equipment)


def verify_quote(quote: BookingQuote, expected: BookingQuote | None, accepted: bool):
    if expected is not None and quote != expected:
        raise HTTPException(409, "Estimarea s-a schimbat. Calculează din nou costul.")
    if quote.priorityWarning and not accepted:
        raise HTTPException(409, quote.priorityWarning)



def confirm_booking(db: Session, row: BookingDB, quote: BookingQuote, equipment: dict[int, int]):
    row.status, row.offer_expires_at = "CONFIRMATA", None
    row.cost_baza, row.cost_echipamente = quote.base, quote.equipment
    row.reducere_aplicata, row.cost_total = quote.discount, quote.total
    db.flush()
    db.add_all([
        BookingEquipmentDB(booking_id=row.id, equipment_id=item_id, quantity=quantity)
        for item_id, quantity in equipment.items()
    ])
    notify(db, row.user_id, "Rezervarea a fost confirmată.", row.id)
    result = serialize_booking(row)
    db.commit()
    return result


def get_all_bookings(db: Session, user_id: int):
    rows = db.query(BookingDB).filter_by(user_id=user_id).order_by(BookingDB.start_time.desc())
    return [serialize_booking(row) for row in rows]

def locked_booking(db: Session, booking_id: int, user: UserDB, *, admin: bool = False):
    query = select(BookingDB.facility_id).where(BookingDB.id == booking_id)
    if not admin:
        query = query.where(BookingDB.user_id == user.id)
    facility_id = db.scalar(query)
    if facility_id is None:
        raise HTTPException(404, "Rezervarea nu există.")
    facility = get_facility(db, facility_id, lock=True)
    row = db.get(BookingDB, booking_id, populate_existing=True)
    return facility, row


def cancel_booking(db: Session, booking_id: int, user: UserDB, *, waitlist: bool = False, admin: bool = False):
    facility, row = locked_booking(db, booking_id, user, admin=admin)
    if row.status == "ANULATA":
        db.commit()
        return serialize_booking(row)
    expected = WAITING if waitlist else "CONFIRMATA"
    if row.status != expected:
        raise HTTPException(409, "Rezervarea sau cererea nu mai poate fi anulată.")
    deadline = as_utc(row.start_time) - timedelta(minutes=0 if admin else settings.cancellation_notice_minutes)
    if not waitlist and datetime.now(UTC) >= deadline:
        raise HTTPException(409, "Termenul de anulare a rezervării a trecut.")
    row.status, row.offer_expires_at = "ANULATA", None
    message = "Cererea de pe lista de așteptare a fost retrasă." if waitlist else "Rezervarea a fost anulată."
    notify(db, row.user_id, message, row.id)
    advance_waitlist(db, facility)
    result = serialize_booking(row)
    db.commit()
    return result


def waitlist_offer(db: Session, booking_id: int, user: UserDB, accept: WaitlistAccept | None = None):
    _, row = locked_booking(db, booking_id, user)
    if accept and row.status == "CONFIRMATA":
        return serialize_booking(row)
    if row.status != WAITING or not row.offer_expires_at or as_utc(row.offer_expires_at) <= datetime.now(UTC):
        raise HTTPException(409, "Oferta nu mai este disponibilă.")
    data = BookingCreate(
        facilityId=row.facility_id, startTime=as_utc(row.start_time), endTime=as_utc(row.end_time),
        tip_rezervare=row.tip_rezervare,
    )
    quote = quote_booking(db, data, user, offer_id=row.id)
    if accept is None:
        return quote
    verify_quote(quote, accept.expectedQuote, accept.acceptPriority)
    return confirm_booking(db, row, quote, {})
