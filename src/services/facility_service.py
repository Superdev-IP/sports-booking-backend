from datetime import UTC, datetime

from sqlalchemy.orm import Session

from src.models.domain import BookingDB, FacilityDB
from src.models.schemas import Facility, FacilityInput
from src.services.availability import as_utc, is_open, stored_time
from src.services.notifications import notify
from src.services.waitlist import advance_waitlist


def serialize_facility(row: FacilityDB) -> Facility:
    return Facility(
        id=row.id,
        name=row.denumire,
        type=row.tip,
        location=row.locatie,
        capacity=row.capacitate,
        amenities=[item.strip() for item in row.dotari.split(",")] if row.dotari else [],
        status=row.stare,
        description=row.descriere,
        usageConditions=row.conditii_utilizare,
        hourlyPrice=row.tarif_orar,
        openingHours=row.opening_hours,
        priorityOrder=row.priority_order,
    )


def get_all_facilities(db: Session, tip: str | None = None, locatie: str | None = None):
    query = db.query(FacilityDB)
    if tip:
        query = query.filter(FacilityDB.tip == tip)
    if locatie:
        query = query.filter(FacilityDB.locatie == locatie)
    return [serialize_facility(row) for row in query.all()]


def get_facility_by_id(db: Session, facility_id: int):
    row = db.get(FacilityDB, facility_id)
    return serialize_facility(row) if row else None


def save_facility(db: Session, data: FacilityInput, row: FacilityDB):
    updating = row.id is not None
    previous_schedule = (row.stare, row.opening_hours)
    row.denumire = data.name
    row.tip = data.type
    row.locatie = data.location
    row.capacitate = data.capacity
    row.dotari = ", ".join(data.amenities)
    row.stare = data.status
    row.descriere = data.description
    row.conditii_utilizare = data.usageConditions
    row.tarif_orar = data.hourlyPrice or 0
    rules = data.model_dump(mode="json", include={"openingHours", "priorityOrder"}, exclude_unset=True)
    if "openingHours" in rules:
        row.opening_hours = rules["openingHours"]
    if "priorityOrder" in rules:
        row.priority_order = rules["priorityOrder"]
    db.add(row)
    db.flush()
    if updating:
        if previous_schedule != (row.stare, row.opening_hours):
            rows = db.query(BookingDB).filter_by(facility_id=row.id, status="CONFIRMATA").filter(
                BookingDB.end_time > stored_time(datetime.now(UTC)),
            )
            for booking in rows:
                if not is_open(row, as_utc(booking.start_time), as_utc(booking.end_time)):
                    notify(db, booking.user_id, "Programul facilității s-a schimbat. Verifică rezervarea cu administratorul.", booking.id)
        advance_waitlist(db, row)
    result = serialize_facility(row)
    db.commit()
    return result
