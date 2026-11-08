from conftest import PASSWORD, create_profile, login, signup
from fastapi.testclient import TestClient


def test_learners_cannot_access_each_other(client: TestClient) -> None:
    signup(client, "ada")
    create_profile(client)
    ada_session = client.post("/api/sessions").json()["session_id"]
    client.post(f"/api/sessions/{ada_session}/advance", json={"kind": "start"})

    signup(client, "bob")
    assert client.get(f"/api/sessions/{ada_session}").status_code == 404
    assert client.post(f"/api/sessions/{ada_session}/advance", json={"kind": "start"}).status_code == 404
    assert client.get("/api/profile").status_code == 404
    assert client.get("/api/progress").status_code == 404

    create_profile(client)
    bob_session = client.post("/api/sessions").json()["session_id"]
    assert bob_session != ada_session
    assert all(t["attempts"] == 0 for t in client.get("/api/progress").json()["topics"])

    client.delete("/api/progress", params={"scope": "all"})
    login(client, "ada")
    assert client.get(f"/api/sessions/{ada_session}").json()["prompt"]["event"] == "question"


def test_deleted_account_cookie_is_rejected(client: TestClient) -> None:
    signup(client)
    token = client.cookies.get("tutor_session")
    assert token
    client.request("DELETE", "/api/account", json={"password": PASSWORD})
    client.cookies.clear()

    response = client.get("/api/auth/me", headers={"Cookie": f"tutor_session={token}"})

    assert response.status_code == 401
