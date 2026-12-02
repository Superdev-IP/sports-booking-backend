# src/api/facilities.py
from fastapi import APIRouter, Depends, Query, HTTPException, Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from src.db.database import get_db
from src.models.schemas import Facility, FacilityInput
from src.services import facility_service
from src.api.auth import admin_user
from src.models.domain import FacilityDB
from typing import List, Optional
from datetime import date
from src.models.schemas import AvailabilitySlot
from src.services.availability import weekly_availability

router = APIRouter(prefix="/api/v1/facilities", tags=["Facilities"])

@router.get("", response_model=List[Facility])
def get_facilities(
    type: Optional[str] = Query(None, description="Tipul facilității"),
    location: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return facility_service.get_all_facilities(db, tip=type, locatie=location)

@router.get("/{facilityId}", response_model=Facility)
def get_facility_details(facilityId: int, db: Session = Depends(get_db)):
    facility = facility_service.get_facility_by_id(db, facilityId)
    if not facility:
        raise HTTPException(status_code=404, detail="Facilitatea nu există")
    return facility

@router.post("", response_model=Facility, status_code=201)
def add_facility(facility_in: FacilityInput, db: Session = Depends(get_db), _admin=Depends(admin_user)):
    return facility_service.save_facility(db, facility_in, FacilityDB())

@router.put("/{facilityId}", response_model=Facility)
def update_facility(facilityId: int, facility_in: FacilityInput, db: Session = Depends(get_db), _admin=Depends(admin_user)):
    row = db.query(FacilityDB).filter(FacilityDB.id == facilityId).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Facilitatea nu există")
    return facility_service.save_facility(db, facility_in, row)

@router.delete("/{facilityId}", status_code=204)
def delete_facility(facilityId: int, db: Session = Depends(get_db), _admin=Depends(admin_user)):
    row = db.query(FacilityDB).filter(FacilityDB.id == facilityId).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Facilitatea nu există")
    db.delete(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Facilitatea are rezervări asociate și nu poate fi ștearsă")
    return Response(status_code=204)


@router.get("/{facilityId}/availability", response_model=list[AvailabilitySlot])
def get_availability(facilityId: int, week: date, db: Session = Depends(get_db)):
    return weekly_availability(db, facilityId, week)
