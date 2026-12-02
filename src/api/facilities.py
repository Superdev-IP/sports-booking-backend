# src/api/facilities.py
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from src.db.database import get_db
from src.models.schemas import Facility, FacilityInput
from src.services import facility_service
from typing import List, Optional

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
def add_facility(facility_in: FacilityInput, db: Session = Depends(get_db)):
    # Aici în mod normal am verifica dacă utilizatorul este ADMIN, 
    # dar pentru moment lăsăm crearea deschisă pentru a o putea testa ușor.
    return facility_service.create_facility(db, facility_in)