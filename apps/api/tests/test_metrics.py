from fastapi.testclient import TestClient

from app.main import app


def test_metrics_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "operator_hub_requests_total" in response.text
