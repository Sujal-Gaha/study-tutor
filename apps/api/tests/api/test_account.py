from conftest import PASSWORD, create_profile, signup
from fastapi.testclient import TestClient


def test_delete_account_requires_the_password(client: TestClient) -> None:
    signup(client)

    response = client.request("DELETE", "/api/account", json={"password": "wrong horse"})

    assert response.status_code == 422
    assert response.json() == {"detail": "Password is incorrect.", "code": "invalid_input"}
    assert client.get("/api/auth/me").status_code == 200


def test_delete_account_removes_everything(client: TestClient) -> None:
    signup(client)
    create_profile(client)
    session_id = client.post("/api/sessions").json()["session_id"]
    client.post(f"/api/sessions/{session_id}/advance", json={"kind": "start"})

    assert client.request("DELETE", "/api/account", json={"password": PASSWORD}).status_code == 204

    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "ada", "password": PASSWORD}).status_code == 401
    signup(client)  # the username is free again
    assert client.get("/api/profile").status_code == 404
