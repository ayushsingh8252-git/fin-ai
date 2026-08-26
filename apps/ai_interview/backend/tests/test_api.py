import json
from fastapi.testclient import TestClient
import main as app_module

client = TestClient(app_module.app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_schedule_demo_success(tmp_path, monkeypatch):
    # Route leads file to a temporary directory during test
    temp_leads = tmp_path / "test_leads.jsonl"
    monkeypatch.setattr(app_module, "LEADS_FILE", temp_leads)

    payload = {
        "name": "Alex Smith",
        "email": "alex.smith@example.com",
        "company": "Acme Corp",
        "message": "Interested in Screening Agent demo",
    }
    response = client.post("/api/schedule-demo", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "logged"
    assert "received_at" in data

    # Verify written file content
    assert temp_leads.exists()
    lines = temp_leads.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["name"] == "Alex Smith"
    assert record["email"] == "alex.smith@example.com"
    assert record["company"] == "Acme Corp"


def test_schedule_demo_invalid_email():
    payload = {
        "name": "Alex Smith",
        "email": "invalid-email-string",
        "company": "Acme Corp",
    }
    response = client.post("/api/schedule-demo", json=payload)
    assert response.status_code == 422
