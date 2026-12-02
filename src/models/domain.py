# src/models/domain.py
from sqlalchemy import Column, Integer, String, Text, DateTime, Numeric, ForeignKey, Float, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.postgresql import ENUM as pg_ENUM, JSONB

Base = declarative_base()

# Definim toate tipurile ENUM din baza de date a colegului tău
rol_enum = pg_ENUM(
    'STUDENT', 'CADRU_DIDACTIC', 'UTILIZATOR_EXTERN', 'SEF_SEMIGRUPA', 'ADMINISTRATOR', 
    name='rol_utilizator', create_type=False
)

stare_facilitate_enum = pg_ENUM(
    'DISPONIBILA', 'INDISPONIBILA_INTRETINERE', 'OCUPATA', 
    name='stare_facilitate', create_type=False
)

tip_rezervare_enum = pg_ENUM(
    'ORE_DIDACTICE', 'CONCURS', 'UTILIZATOR_EXTERN', 
    name='tip_rezervare', create_type=False
)

stare_rezervare_enum = pg_ENUM(
    'IN_CURS', 'NECONFIRMATA', 'CONFIRMATA', 'IN_LISTA_ASTEPTARE', 'ANULATA', 'REVOCATA', 'FINALIZATA', 
    name='stare_rezervare', create_type=False
)

class FacilityDB(Base):
    __tablename__ = "facilitati_sportive"

    id = Column(Integer, primary_key=True, index=True)
    denumire = Column(String(100), nullable=False)
    tip = Column(String(50), nullable=False)
    locatie = Column(String(150), nullable=False)
    capacitate = Column(Integer, nullable=False)
    dotari = Column(Text)
    descriere = Column(Text)
    conditii_utilizare = Column(Text)
    tarif_orar = Column(Float, nullable=False, default=0.0)
    opening_hours = Column(JSONB)
    priority_order = Column(JSONB, nullable=False, default=list)
    stare = Column(stare_facilitate_enum, nullable=False, default="DISPONIBILA") 

class UserDB(Base):
    __tablename__ = "utilizatori"

    id = Column(Integer, primary_key=True, index=True)
    nume = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, nullable=False)
    parola_hash = Column(String(255), nullable=False)
    rol = Column(rol_enum, nullable=False, default="STUDENT")
    nr_matricol = Column(String(50), nullable=True)

class BookingDB(Base):
    __tablename__ = "rezervari"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column("utilizator_id", Integer, ForeignKey("utilizatori.id"), nullable=False)
    facility_id = Column("facilitate_id", Integer, ForeignKey("facilitati_sportive.id"), nullable=False)
    start_time = Column("data_inceput", DateTime, nullable=False)
    end_time = Column("data_sfarsit", DateTime, nullable=False)
    tip_rezervare = Column("tip_rezervare", tip_rezervare_enum, nullable=False)
    status = Column("stare", stare_rezervare_enum, nullable=False, default="CONFIRMATA")
    offer_expires_at = Column(DateTime)
    cost_baza = Column("cost_baza", Numeric, default=0.00)
    cost_echipamente = Column("cost_echipamente", Numeric, default=0.00)
    reducere_aplicata = Column("reducere_aplicata", Numeric, default=0.00)
    cost_total = Column("cost_total", Numeric, default=0.00)

class EquipmentDB(Base):
    __tablename__ = "echipamente_inchiriere"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    costPerHour = Column("tarif_orar", Numeric, nullable=False)
    stock = Column(Integer, nullable=False)


class BookingEquipmentDB(Base):
    __tablename__ = "echipamente_rezervare"

    booking_id = Column(ForeignKey("rezervari.id"), primary_key=True)
    equipment_id = Column(ForeignKey("echipamente_inchiriere.id"), primary_key=True)
    quantity = Column(Integer, nullable=False)


class SubscriptionDB(Base):
    __tablename__ = "planuri_abonament"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    conditions = Column(Text, nullable=False)
    price = Column(Numeric, nullable=False)

    durationDays = Column("duration_days", Integer, nullable=False, default=30)
    discountPercent = Column("discount_percent", Numeric, nullable=False, default=0)
    active = Column(Boolean, nullable=False, default=True)


class MembershipDB(Base):
    __tablename__ = "campus_booking_memberships"

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("utilizatori.id"), nullable=False)
    plan_id = Column(ForeignKey("planuri_abonament.id"), nullable=False)
    plan_name = Column(String(100), nullable=False)
    conditions = Column(Text, nullable=False)
    price = Column(Numeric, nullable=False)
    discount_percent = Column(Numeric, nullable=False)
    started_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    cancelled_at = Column(DateTime)


class NotificationDB(Base):
    __tablename__ = "campus_booking_notifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("utilizatori.id"), nullable=False)
    booking_id = Column(ForeignKey("rezervari.id"))
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False)
    read_at = Column(DateTime)
