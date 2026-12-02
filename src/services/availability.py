from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.models.domain import BookingDB, FacilityDB
from src.models.schemas import AvailabilitySlot

CAMPUS_ZONE = ZoneInfo("Europe/Bucharest")
ONE_DAY = timedelta(days=1)


def as_utc(value: datetime) -> datetime:
    # Existing timestamp columns store UTC without an offset.
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def stored_time(value: datetime) -> datetime:
    return as_utc(value).replace(tzinfo=None)


def day_boundary(day: date, clock: str = "00:00") -> datetime:
    if clock == "24:00":
        day += ONE_DAY
        clock = "00:00"
    return datetime.combine(day, time.fromisoformat(clock), CAMPUS_ZONE).astimezone(UTC)


def opening_window(facility: FacilityDB, day: date) -> tuple[datetime, datetime] | None:
    if facility.opening_hours is None:
        return day_boundary(day), day_boundary(day + ONE_DAY)
    for hours in facility.opening_hours:
        if hours["weekday"] == day.weekday():
            return day_boundary(day, hours["opens"]), day_boundary(day, hours["closes"])
    return None


def is_open(facility: FacilityDB, start: datetime, end: datetime) -> bool:
    if facility.stare != "DISPONIBILA":
        return False
    if facility.opening_hours is None:
        return True
    while start < end:
        day = start.astimezone(CAMPUS_ZONE).date()
        window = opening_window(facility, day)
        if window is None or not window[0] <= start < window[1]:
            return False
        day_end = min(end, day_boundary(day + ONE_DAY))
        if day_end > window[1]:
            return False
        start = day_end
    return True


def overlapping_bookings(db: Session, start: datetime, end: datetime):
    return db.query(BookingDB).filter(
        BookingDB.status == "CONFIRMATA",
        BookingDB.start_time < stored_time(end),
        BookingDB.end_time > stored_time(start),
    )


def weekly_availability(db: Session, facility_id: int, week: date) -> list[AvailabilitySlot]:
    facility = db.get(FacilityDB, facility_id)
    if facility is None:
        raise HTTPException(404, "Facilitatea nu există")
    monday = week - timedelta(days=week.weekday())
    rows = overlapping_bookings(db, day_boundary(monday), day_boundary(monday + 7 * ONE_DAY))
    occupied = [(as_utc(row.start_time), as_utc(row.end_time)) for row in rows.filter_by(facility_id=facility_id)]
    holds = db.query(BookingDB).filter_by(facility_id=facility_id, status="IN_LISTA_ASTEPTARE").filter(
        BookingDB.offer_expires_at > stored_time(datetime.now(UTC)),
        BookingDB.start_time < stored_time(day_boundary(monday + 7 * ONE_DAY)),
        BookingDB.end_time > stored_time(day_boundary(monday)),
    )
    occupied.extend((as_utc(row.start_time), as_utc(row.end_time)) for row in holds)
    slots = []
    for offset in range(7):
        day = monday + offset * ONE_DAY
        start, end = day_boundary(day), day_boundary(day + ONE_DAY)
        boundaries = {start, end}
        for interval in [opening_window(facility, day), *occupied]:
            if interval:
                boundaries.update(point for point in interval if start < point < end)
        points = sorted(boundaries)
        for left, right in zip(points, points[1:]):
            status = "unavailable"
            if is_open(facility, left, right):
                status = "occupied" if any(a < right and b > left for a, b in occupied) else "free"
            slots.append(AvailabilitySlot(start=left, end=right, status=status))
    return slots
