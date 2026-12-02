import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from src.core.config import settings
from src.core.security import create_access_token
from src.db.database import get_db
from src.main import app
from src.models.domain import Base, UserDB
from src.models.schemas import FacilityRules


def test_rejects_invalid_weekly_hours():
    with pytest.raises(ValueError):
        FacilityRules(openingHours=[{"weekday": 0, "opens": "12:00", "closes": "11:00"}])


@pytest.fixture
def client(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL integration tests")
    schema = f"test_{uuid4().hex}"
    server = create_engine(url)
    with server.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    db = create_engine(url, connect_args={"options": f"-c search_path={schema}"})
    session = sessionmaker(bind=db)
    try:
        with db.begin() as connection:
            for name in ("rol_enum", "stare_facilitate_enum", "tip_rezervare_enum", "stare_rezervare_enum"):
                from src.models import domain
                getattr(domain, name).create(connection)
            for name in ("facilitati_sportive", "utilizatori", "rezervari"):
                Base.metadata.tables[name].create(connection)
            connection.exec_driver_sql("ALTER TABLE facilitati_sportive DROP COLUMN opening_hours, DROP COLUMN priority_order")
            connection.exec_driver_sql("""
                INSERT INTO facilitati_sportive(denumire, tip, locatie, capacitate, stare, tarif_orar)
                VALUES ('Sală existentă', 'Sală', 'Campus', 30, 'DISPONIBILA', 20)
            """)
        with db.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            migration = Path(__file__).resolve().parents[1] / "migrations/002_booking_rules.sql"
            connection.exec_driver_sql(migration.read_text())
        with session.begin() as connection:
            for role in ("ADMINISTRATOR", "STUDENT", "SEF_SEMIGRUPA", "CADRU_DIDACTIC", "UTILIZATOR_EXTERN"):
                connection.add(UserDB(nume=role, email=f"{role.lower()}@campus.ro", rol=role, parola_hash="unused"))

        def get_test_db():
            with session() as connection:
                yield connection

        monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
        with TestClient(app) as test_client:
            yield test_client
    finally:
        db.dispose()
        with server.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        server.dispose()


def bearer(user_id):
    return {"Authorization": f"Bearer {create_access_token({'sub': str(user_id)})}"}


def interval():
    monday = datetime.now(UTC) + timedelta(days=7)
    monday -= timedelta(days=monday.weekday())
    start = monday.replace(hour=8, minute=0, second=0, microsecond=0)
    return {
        "facilityId": 1,
        "startTime": start.isoformat(),
        "endTime": (start + timedelta(hours=2)).isoformat(),
    }


def test_schedule_and_roles(client):
    original = client.get("/api/v1/facilities/1").json()
    assert original["openingHours"] is None
    assert original["priorityOrder"] == []
    updated = {
        **original, "openingHours": [{"weekday": 0, "opens": "08:00", "closes": "20:00"}],
    }
    assert client.put("/api/v1/facilities/1", json=updated, headers=bearer(3)).status_code == 403
    assert client.put("/api/v1/facilities/1", json=updated, headers=bearer(1)).status_code == 200
    booking = interval()
    types = client.get("/api/v1/bookings/types", headers=bearer(4)).json()
    assert "ORE_DIDACTICE" in types
    assert client.get("/api/v1/bookings/types", headers=bearer(3)).json() == []
    teaching = {**booking, "tip_rezervare": "ORE_DIDACTICE"}
    assert client.post("/api/v1/bookings", json=teaching, headers=bearer(3)).status_code == 403
    assert client.post("/api/v1/bookings", json=teaching, headers=bearer(2)).status_code == 403
    created = client.post("/api/v1/bookings", json=teaching, headers=bearer(4))
    assert created.status_code == 201, created.text
    assert created.json()["tip_rezervare"] == "ORE_DIDACTICE"

    slots = client.get("/api/v1/facilities/1/availability", params={"week": booking["startTime"][:10]}, headers=bearer(3)).json()
    assert {slot["status"] for slot in slots} == {"free", "occupied", "unavailable"}
    assert all("userId" not in slot for slot in slots)
    future_start = datetime.fromisoformat(booking["startTime"]) + timedelta(days=1)
    closed = {**booking, "startTime": future_start.isoformat(), "endTime": (future_start + timedelta(hours=1)).isoformat()}
    assert client.post("/api/v1/bookings/quote", json=closed, headers=bearer(2)).status_code == 409


def test_quote_and_priority(client, monkeypatch):
    monkeypatch.setattr(settings, "student_discount_percent", 10)
    facility = client.get("/api/v1/facilities/1").json()
    facility["priorityOrder"] = ["ORE_DIDACTICE", "CONCURS", "UTILIZATOR_EXTERN"]
    assert client.put("/api/v1/facilities/1", json=facility, headers=bearer(1)).status_code == 200
    rental = {"name": "Minge", "costPerHour": 3.5, "stock": 1}
    assert client.post("/api/v1/equipment", json=rental, headers=bearer(2)).status_code == 403
    item = client.post("/api/v1/equipment", json=rental, headers=bearer(1))
    assert item.status_code == 201, item.text
    booking = {**interval(), "equipment": {str(item.json()["id"]): 1}}
    response = client.post("/api/v1/bookings/quote", json=booking, headers=bearer(2))
    assert response.status_code == 200, response.text
    quote = response.json()
    assert (quote["base"], quote["equipment"], quote["discount"], quote["total"]) == (40, 7, 4, 43)
    assert quote["priorityWarning"]
    assert client.post("/api/v1/bookings", json=booking, headers=bearer(2)).status_code == 409
    booking["acceptPriority"] = True
    assert client.post("/api/v1/bookings", json={**booking, "expectedQuote": {**quote, "total": 1}}, headers=bearer(2)).status_code == 409
    result = client.post("/api/v1/bookings", json={**booking, "expectedQuote": quote}, headers=bearer(2))
    assert result.status_code == 201, result.text
    assert result.json()["cost_total"] == 43
    second = client.post("/api/v1/facilities", json=facility, headers=bearer(1))
    assert second.status_code == 201, second.text
    assert client.post("/api/v1/bookings/quote", json={**booking, "facilityId": second.json()["id"]}, headers=bearer(5)).status_code == 409


def test_concurrent_bookings_and_waitlist(client):
    barrier = Barrier(2)
    booking = interval()

    def reserve(user):
        barrier.wait(timeout=5)
        return client.post("/api/v1/bookings", json=booking, headers=bearer(user))

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(reserve, [2, 5]))
    assert sorted(response.status_code for response in responses) == [201, 409]
    assert next(response for response in responses if response.status_code == 409).headers["X-Booking-Conflict"] == "occupied"
    waiter = 2 if responses[0].status_code == 409 else 5
    result = client.post("/api/v1/waitlist", json=booking, headers=bearer(waiter))
    assert result.status_code == 201, result.text
    again = client.post("/api/v1/waitlist", json=booking, headers=bearer(waiter))
    assert again.json()["id"] == result.json()["id"]
    assert len(client.get("/api/v1/waitlist", headers=bearer(waiter)).json()) == 1
    assert client.get("/api/v1/waitlist", headers=bearer(1)).json() == []


def test_maintenance_and_subscription_permissions(client):
    facility = client.get("/api/v1/facilities/1").json()
    facility["status"] = "INDISPONIBILA_INTRETINERE"
    assert client.put("/api/v1/facilities/1", json=facility, headers=bearer(1)).status_code == 200
    assert client.post("/api/v1/bookings", json=interval(), headers=bearer(2)).status_code == 409
    plan = {"name": "Acces lunar", "conditions": "Acces în timpul programului.", "price": 50}
    assert client.post("/api/v1/subscriptions", json=plan, headers=bearer(2)).status_code == 403
    created = client.post("/api/v1/subscriptions", json=plan, headers=bearer(1))
    assert created.status_code == 201, created.text
    updated = client.put(f"/api/v1/subscriptions/{created.json()['id']}", json={**plan, "price": 40}, headers=bearer(1))
    assert updated.status_code == 200, updated.text
    assert client.get("/api/v1/subscriptions").json()[0]["price"] == 40
