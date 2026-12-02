from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.domain import BookingDB, FacilityDB
from src.services.availability import as_utc, is_open, overlapping_bookings, stored_time
from src.services.notifications import notify

WAITING = "IN_LISTA_ASTEPTARE"


def active_offers(db: Session, facility_id: int, start: datetime, end: datetime):
    return db.query(BookingDB).filter(
        BookingDB.facility_id == facility_id,
        BookingDB.status == WAITING,
        BookingDB.offer_expires_at > stored_time(datetime.now(UTC)),
        BookingDB.start_time < stored_time(end),
        BookingDB.end_time > stored_time(start),
    )


def advance_waitlist(db: Session, facility: FacilityDB):
    """Allocate offers while holding the facility lock used by booking writes."""
    now = datetime.now(UTC)
    queue = db.scalars(select(BookingDB).where(
        BookingDB.facility_id == facility.id, BookingDB.status == WAITING,
    ).order_by(BookingDB.id)).all()
    priority = {kind: index for index, kind in enumerate(facility.priority_order)}
    queue.sort(key=lambda row: (priority.get(row.tip_rezervare, len(priority)), row.id))
    pending = []
    for row in queue:
        elapsed = row.start_time <= stored_time(now)
        expired_offer = row.offer_expires_at and row.offer_expires_at <= stored_time(now)
        if elapsed or expired_offer:
            row.status, row.offer_expires_at = "FINALIZATA", None
            notify(db, row.user_id, "Cererea de pe lista de așteptare a expirat.", row.id)
        elif row.offer_expires_at and not is_open(facility, as_utc(row.start_time), as_utc(row.end_time)):
            row.offer_expires_at = None
            notify(db, row.user_id, "Oferta a fost retrasă deoarece programul facilității s-a schimbat.", row.id)
        elif row.offer_expires_at is None:
            pending.append(row)

    db.flush()
    for row in pending:
        start, end = as_utc(row.start_time), as_utc(row.end_time)
        if not is_open(facility, start, end):
            continue
        if overlapping_bookings(db, start, end).filter_by(facility_id=facility.id).first():
            continue
        if active_offers(db, facility.id, start, end).first():
            continue
        deadline = min(start, now + timedelta(minutes=settings.waitlist_offer_minutes))
        row.offer_expires_at = stored_time(deadline)
        notify(db, row.user_id, "Intervalul este liber. Ai o ofertă de rezervare în lista de așteptare.", row.id)
        db.flush()


def refresh_user_waitlist(db: Session, user_id: int):
    facility_ids = db.scalars(select(BookingDB.facility_id).where(
        BookingDB.user_id == user_id, BookingDB.status == WAITING,
    ).distinct().order_by(BookingDB.facility_id)).all()
    for facility_id in facility_ids:
        facility = db.get(FacilityDB, facility_id, with_for_update=True)
        advance_waitlist(db, facility)
    db.commit()


def process_waitlists():
    from src.db.database import SessionLocal

    with SessionLocal() as db:
        facility_ids = db.scalars(select(BookingDB.facility_id).where(
            BookingDB.status == WAITING,
        ).distinct().order_by(BookingDB.facility_id)).all()
        db.commit()
        for facility_id in facility_ids:
            facility = db.get(FacilityDB, facility_id, with_for_update={"skip_locked": True})
            if facility is not None:
                advance_waitlist(db, facility)
            db.commit()
