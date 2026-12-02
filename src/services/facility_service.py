# src/services/facility_service.py
from sqlalchemy.orm import Session
from src.models.domain import FacilityDB
from src.models.schemas import Facility, FacilityInput

def get_all_facilities(db: Session, tip: str = None, locatie: str = None):
    query = db.query(FacilityDB)
    
    if tip:
        query = query.filter(FacilityDB.tip == tip)
    if locatie:
        query = query.filter(FacilityDB.locatie == locatie)
        
    db_facilities = query.all()
    
    result = []
    for f in db_facilities:
        dotari_list = f.dotari.split(",") if f.dotari else []
        result.append(Facility(
            id=f.id,
            name=f.denumire,
            type=f.tip,
            location=f.locatie,
            capacity=f.capacitate,
            amenities=[d.strip() for d in dotari_list],
            status=f.stare,
            description=f.descriere,
            usageConditions=f.conditii_utilizare,
            hourlyPrice=float(f.tarif_orar or 0)
        ))
    return result

def get_facility_by_id(db: Session, facility_id: int):
    f = db.query(FacilityDB).filter(FacilityDB.id == facility_id).first()
    if not f:
        return None
    dotari_list = f.dotari.split(",") if f.dotari else []
    return Facility(
        id=f.id,
        name=f.denumire,
        type=f.tip,
        location=f.locatie,
        capacity=f.capacitate,
        amenities=[d.strip() for d in dotari_list],
        status=f.stare,
        description=f.descriere,
        usageConditions=f.conditii_utilizare,
        hourlyPrice=float(f.tarif_orar or 0)
    )

def create_facility(db: Session, facility_in: FacilityInput):
    amenities_str = ", ".join(facility_in.amenities) if facility_in.amenities else ""
    
    db_facility = FacilityDB(
        denumire=facility_in.name,
        tip=facility_in.type,
        locatie=facility_in.location,
        capacitate=facility_in.capacity,
        dotari=amenities_str,
        stare=facility_in.status,
        descriere=facility_in.description,
        conditii_utilizare=facility_in.usageConditions,
        tarif_orar=facility_in.hourlyPrice or 0.0,
    )
    db.add(db_facility)
    db.commit()
    db.refresh(db_facility)
    
    return Facility(
        id=db_facility.id,
        name=db_facility.denumire,
        type=db_facility.tip,
        location=db_facility.locatie,
        capacity=db_facility.capacitate,
        amenities=facility_in.amenities,
        status=db_facility.stare,
        description=facility_in.description,
        usageConditions=facility_in.usageConditions,
        hourlyPrice=facility_in.hourlyPrice or 0.0
    )
