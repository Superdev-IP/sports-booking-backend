from fastapi.testclient import TestClient
import pytest

from src.main import app


@pytest.mark.parametrize(("method", "path", "request_headers", "status"), [
    ("GET", "/", {}, 200),
    ("GET", "/missing", {}, 404),
    ("GET", "/api/v1/auth/me", {}, 401),
    ("OPTIONS", "/api/v1/facilities", {
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "GET",
    }, 200),
])
def test_security_headers(method, path, request_headers, status):
    response = TestClient(app).request(method, path, headers=request_headers)
    assert response.status_code == status
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    if method == "OPTIONS":
        assert response.headers["Access-Control-Allow-Origin"] == request_headers["Origin"]
