from fastapi.testclient import TestClient

from tests.conftest import API


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/ready")
    assert r.status_code == 200 and r.json()["database"] == "ok"


def test_openapi_available(client: TestClient) -> None:
    spec = client.get(f"{API}/openapi.json").json()
    assert spec["info"]["title"] == "CardioLink Oman API"
    for path in ("/api/v1/auth/login", "/api/v1/patients", "/api/v1/devices",
                 "/api/v1/hospitals"):
        assert path in spec["paths"]
    assert client.get("/docs").status_code == 200


def test_security_headers_and_request_id(client: TestClient) -> None:
    r = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["X-Request-ID"] == "abc-123"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cache-Control"] == "no-store"


def test_unauthenticated_requests_rejected(client: TestClient) -> None:
    for path in ("/patients", "/devices", "/users", "/hospitals", "/auth/me"):
        r = client.get(f"{API}{path}")
        assert r.status_code == 401, path
        assert r.headers["content-type"].startswith("application/problem+json")
    r = client.get(f"{API}/patients", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401
