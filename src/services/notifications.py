from datetime import UTC, datetime

from src.models.domain import NotificationDB
from src.models.schemas import Notification
from src.services.availability import as_utc, stored_time


def notify(db, user_id: int, message: str, booking_id: int | None = None):
    db.add(NotificationDB(
        user_id=user_id, booking_id=booking_id, message=message,
        created_at=stored_time(datetime.now(UTC)),
    ))


def serialize_notification(row: NotificationDB):
    return Notification(
        id=row.id, bookingId=row.booking_id, message=row.message,
        createdAt=as_utc(row.created_at), readAt=as_utc(row.read_at) if row.read_at else None,
    )
