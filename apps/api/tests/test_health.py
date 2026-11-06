from fastapi.testclient import TestClient

from study_tutor.main import create_app


def test_health_reports_ok_and_configured_model() -> None:
    client = TestClient(create_app())

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["model"]
