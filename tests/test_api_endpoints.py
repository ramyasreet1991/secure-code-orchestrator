import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient
from api_server import app

client = TestClient(app)


def test_health_returns_ok():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["borrowers_loaded"] > 0


def test_portfolio_summary_shape():
    resp = client.get("/api/portfolio/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_borrowers" in data
    assert "total_exposure_mm" in data
    assert "sectors" in data
    assert data["total_borrowers"] > 0


def test_portfolio_alerts():
    resp = client.get("/api/portfolio/alerts?severity_min=3&limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert "alerts" in data


def test_borrower_not_found():
    resp = client.get("/api/borrower/NONEXISTENT_999")
    assert resp.status_code == 404


def test_devguard_tasks():
    resp = client.get("/api/devguard/tasks")
    assert resp.status_code == 200
    assert "tasks" in resp.json()


def test_devguard_policy():
    resp = client.get("/api/devguard/policy")
    assert resp.status_code == 200
    data = resp.json()
    assert "weights" in data
    assert "rules" in data
