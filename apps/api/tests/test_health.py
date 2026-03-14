from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "storage_backend" in response.json()
    assert "ecommerce_provider" in response.json()
    assert "ads_provider" in response.json()
    assert "customer_service_provider" in response.json()
    assert "knowledge_provider" in response.json()
    assert "notify_provider" in response.json()


def test_provider_health_endpoint() -> None:
    response = client.get("/api/v1/providers/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    providers = payload["providers"]
    assert "ecommerce" in providers
    assert "ads" in providers
    assert "customer_service" in providers
    assert "knowledge" in providers
    assert "notify" in providers
    assert providers["ecommerce"]["status"] == "ok"
