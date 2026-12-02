from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.domain import MembershipDB, SubscriptionDB, UserDB
from src.models.schemas import Membership
from src.services.availability import as_utc, stored_time
from src.services.notifications import notify


def active_memberships(db: Session, user_id: int, start: datetime, end: datetime):
    return db.query(MembershipDB).filter(
        MembershipDB.user_id == user_id, MembershipDB.cancelled_at.is_(None),
        MembershipDB.started_at <= stored_time(start),
        MembershipDB.ends_at >= stored_time(end),
    )


def serialize_membership(row: MembershipDB):
    status = "active"
    if row.cancelled_at:
        status = "cancelled"
    elif as_utc(row.ends_at) <= datetime.now(UTC):
        status = "expired"
    return Membership(
        id=row.id, planId=row.plan_id, name=row.plan_name, conditions=row.conditions,
        price=row.price, discountPercent=row.discount_percent, startedAt=as_utc(row.started_at),
        endsAt=as_utc(row.ends_at), status=status,
    )


def change_membership(db: Session, user_id: int, plan_id: int | None, membership_id: int | None = None):
    db.execute(select(UserDB.id).where(UserDB.id == user_id).with_for_update()).scalar_one()
    now = datetime.now(UTC)
    if membership_id is not None:
        row = db.query(MembershipDB).filter_by(id=membership_id, user_id=user_id).first()
        if row is None:
            raise HTTPException(404, "Abonamentul nu există.")
        if serialize_membership(row).status == "active":
            row.cancelled_at = stored_time(now)
            notify(db, user_id, f"Abonamentul {row.plan_name} a fost anulat.")
    else:
        plan = db.get(SubscriptionDB, plan_id, with_for_update=True)
        if plan is None or not plan.active:
            raise HTTPException(404, "Planul de abonament nu este disponibil.")
        row = active_memberships(db, user_id, now, now).filter_by(plan_id=plan.id).first()
        if row is None:
            row = MembershipDB(
                user_id=user_id, plan_id=plan.id, plan_name=plan.name, conditions=plan.conditions,
                price=plan.price, discount_percent=plan.discountPercent, started_at=stored_time(now),
                ends_at=stored_time(now + timedelta(days=plan.durationDays)),
            )
            db.add(row)
            notify(db, user_id, f"Abonamentul {plan.name} este activ.")
    db.flush()
    result = serialize_membership(row)
    db.commit()
    return result
