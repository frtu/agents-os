{{#API}}
"""HTTP surface: Swagger UI, ReDoc, OpenAPI schema and health are exposed out of the box."""

from fastapi.testclient import TestClient

from {{PACKAGE}} import __version__
from {{PACKAGE}}.api import app

client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "version": __version__}


def test_swagger_ui_at_api():
    resp = client.get("/api")
    assert resp.status_code == 200
    assert "swagger-ui" in resp.text


def test_root_redirects_to_swagger():
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code in (302, 307)
    assert resp.headers["location"] == "/api"


def test_redoc_and_openapi():
    assert client.get("/redoc").status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "{{TITLE}} API"
    assert "/health" in schema["paths"]
{{/API}}
