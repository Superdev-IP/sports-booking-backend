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


@pytest.fixture(params=["bootstrap", "upgrade"])
def client(monkeypatch, request):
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
        directory = Path(__file__).resolve().parents[1] / "migrations"
        if request.param == "bootstrap":
            with db.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.exec_driver_sql((directory / "bootstrap.sql").read_text())
        else:
            with db.begin() as connection:
                for name in ("rol_enum", "stare_facilitate_enum", "tip_rezervare_enum", "stare_rezervare_enum"):
                    from src.models import domain
                    getattr(domain, name).create(connection)
                for name in ("facilitati_sportive", "utilizatori", "rezervari"):
                    Base.metadata.tables[name].create(connection)
                connection.exec_driver_sql("ALTER TABLE facilitati_sportive DROP COLUMN opening_hours, DROP COLUMN priority_order")
                connection.exec_driver_sql("CREATE TABLE notificari (id INTEGER PRIMARY KEY, mesaj TEXT)")
                connection.exec_driver_sql("INSERT INTO notificari VALUES (1, 'Notificare veche')")
                connection.exec_driver_sql("CREATE TABLE abonamente_utilizatori (id INTEGER PRIMARY KEY, detalii TEXT)")
                connection.exec_driver_sql("INSERT INTO abonamente_utilizatori VALUES (1, 'Abonament vechi')")
            with db.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                for migration in sorted(directory.glob("00*.sql")):
                    connection.exec_driver_sql(migration.read_text())
                connection.exec_driver_sql((directory / "003_member_workflows.sql").read_text())
                assert connection.exec_driver_sql("SELECT mesaj FROM notificari").scalar_one() == "Notificare veche"
                assert connection.exec_driver_sql("SELECT detalii FROM abonamente_utilizatori").scalar_one() == "Abonament vechi"
        with db.begin() as connection:
            connection.exec_driver_sql("""
                INSERT INTO facilitati_sportive(denumire, tip, locatie, capacitate, stare, tarif_orar)
                VALUES ('Sală existentă', 'Sală', 'Campus', 30, 'DISPONIBILA', 20)
            """)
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


def test_cancellation_waitlist_and_private_notifications(client):
    data = interval()
    created = client.post("/api/v1/bookings", json=data, headers=bearer(2))
    assert created.status_code == 201, created.text
    original = created.json()["id"]
    queue = []
    for user in (5, 4):
        queued = client.post("/api/v1/waitlist", json=data, headers=bearer(user))
        assert queued.status_code == 201, queued.text
        queue.append(queued.json()["id"])
    assert client.post(f"/api/v1/bookings/{original}/cancel", headers=bearer(5)).status_code == 404
    for _ in range(2):
        assert client.post(f"/api/v1/bookings/{original}/cancel", headers=bearer(2)).json()["status"] == "ANULATA"
    first = client.get("/api/v1/waitlist", headers=bearer(5)).json()[0]
    assert first["offerExpiresAt"]
    assert client.get("/api/v1/waitlist", headers=bearer(4)).json()[0]["offerExpiresAt"] is None
    assert client.post("/api/v1/bookings", json=data, headers=bearer(1)).status_code == 409
    assert client.get(f"/api/v1/waitlist/{queue[0]}/quote", headers=bearer(4)).status_code == 404
    assert client.post(f"/api/v1/waitlist/{queue[0]}/withdraw", headers=bearer(5)).status_code == 200
    quote = client.get(f"/api/v1/waitlist/{queue[1]}/quote", headers=bearer(4))
    assert quote.status_code == 200, quote.text
    for _ in range(2):
        accepted = client.post(f"/api/v1/waitlist/{queue[1]}/accept", headers=bearer(4), json={"expectedQuote": quote.json()})
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "CONFIRMATA"

    owner = client.get("/api/v1/notifications", headers=bearer(2)).json()
    assert [entry["message"] for entry in owner] == ["Rezervarea a fost anulată.", "Rezervarea a fost confirmată."]
    notification_id = owner[0]["id"]
    assert client.post(f"/api/v1/notifications/{notification_id}/read", headers=bearer(5)).status_code == 404
    assert client.post(f"/api/v1/notifications/{notification_id}/read", headers=bearer(2)).json()["readAt"]
    notices = client.get("/api/v1/notifications", headers=bearer(4)).json()
    assert sum(entry["message"] == "Rezervarea a fost confirmată." for entry in notices) == 1


def test_membership_activation_discount_cancellation_and_retirement(client):
    headers = bearer(2)
    plan = {"name": "Lunar", "conditions": "Acces general", "price": 75, "durationDays": 30, "discountPercent": 25}
    created = client.post("/api/v1/subscriptions", json=plan, headers=bearer(1))
    assert created.status_code == 201, created.text
    plan_id = created.json()["id"]
    for _ in range(2):
        result = client.post(f"/api/v1/subscriptions/{plan_id}/subscribe", headers=headers)
        assert result.status_code == 200, result.text
    membership = result.json()["id"]
    assert len(client.get("/api/v1/subscriptions/mine", headers=headers).json()) == 1
    assert client.get("/api/v1/subscriptions/mine", headers=bearer(4)).json() == []
    assert client.post("/api/v1/bookings/quote", json=interval(), headers=headers).json()["total"] == 30
    assert client.put(f"/api/v1/subscriptions/{plan_id}", json={**plan, "active": False}, headers=bearer(1)).status_code == 200
    assert client.get("/api/v1/subscriptions").json() == []
    assert client.post(f"/api/v1/subscriptions/{plan_id}/subscribe", headers=bearer(4)).status_code == 404
    endpoint = f"/api/v1/subscriptions/mine/{membership}/cancel"
    assert client.post(endpoint, headers=bearer(4)).status_code == 404
    assert client.post(endpoint, headers=headers).json()["status"] == "cancelled"
    assert client.post("/api/v1/bookings/quote", json=interval(), headers=headers).json()["total"] == 40


def test_cancellation_deadline_and_schedule_notifications(client, monkeypatch):
    data = interval()
    owner = bearer(2)
    admin = bearer(1)
    created = client.post("/api/v1/bookings", json=data, headers=owner)
    booking_id = created.json()["id"]
    monkeypatch.setattr(settings, "cancellation_notice_minutes", 30 * 24 * 60)
    assert client.post(f"/api/v1/bookings/{booking_id}/cancel", headers=owner).status_code == 409
    facility = client.get("/api/v1/facilities/1").json()
    facility["status"] = "INDISPONIBILA_INTRETINERE"
    assert client.put("/api/v1/facilities/1", json=facility, headers=admin).status_code == 200
    assert "Programul facilității s-a schimbat" in client.get("/api/v1/notifications", headers=owner).json()[0]["message"]
    assert client.get("/api/v1/bookings/admin", headers=owner).status_code == 403
    assert client.post(f"/api/v1/bookings/admin/{booking_id}/cancel", headers=admin).json()["status"] == "ANULATA"


def test_expired_offer_advances_queue(client):
    from contextlib import contextmanager
    from src.models.domain import BookingDB

    data = interval()
    original = client.post("/api/v1/bookings", json=data, headers=bearer(2)).json()["id"]
    first = client.post("/api/v1/waitlist", json=data, headers=bearer(5)).json()["id"]
    second = client.post("/api/v1/waitlist", json=data, headers=bearer(4)).json()["id"]
    assert client.post(f"/api/v1/bookings/{original}/cancel", headers=bearer(2)).status_code == 200
    with contextmanager(app.dependency_overrides[get_db])() as db:
        db.get(BookingDB, first).offer_expires_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)
        db.commit()

    assert client.get(f"/api/v1/waitlist/{first}/quote", headers=bearer(5)).status_code == 409
    queue = client.get("/api/v1/waitlist", headers=bearer(4)).json()
    assert queue[0]["id"] == second and queue[0]["offerExpiresAt"]
    inbox = client.get("/api/v1/notifications", headers=bearer(5)).json()
    assert any("expirat" in item["message"] for item in inbox)
