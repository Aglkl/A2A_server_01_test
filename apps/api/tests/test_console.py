from fastapi.testclient import TestClient

from app.main import app


def test_console_page_and_assets() -> None:
    client = TestClient(app)
    response = client.get("/console")
    assert response.status_code == 200
    asset = client.get("/static/console.js")
    assert asset.status_code == 200
