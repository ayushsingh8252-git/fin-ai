from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "ok"


def test_extract_missing_file():
    response = client.post("/extract")
    assert response.status_code == 422


def test_score_missing_payload():
    response = client.post("/score")
    assert response.status_code == 422
