import logging

import pytest
from conftest import PASSWORD, FixedClock, login, signup
from fastapi.testclient import TestClient


def test_register_sets_a_secure_session_cookie(client: TestClient) -> None:
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"username": "ada", "password": PASSWORD})

    assert response.status_code == 201
    assert response.json()["username"] == "ada" and response.json()["has_profile"] is False
    cookie = response.headers["set-cookie"]
    assert "tutor_session=" in cookie and "HttpOnly" in cookie and "Path=/api" in cookie
    assert "samesite=lax" in cookie.lower()


def test_me_returns_the_logged_in_learner(client: TestClient) -> None:
    created = signup(client)
    assert client.get("/api/auth/me").json() == created


def test_usernames_are_unique_case_insensitively(client: TestClient) -> None:
    signup(client, "Ada")
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"username": "ada", "password": PASSWORD})

    assert response.status_code == 409
    assert response.json() == {"detail": "That username is already taken.", "code": "conflict"}


def test_login_failures_do_not_reveal_which_part_was_wrong(client: TestClient) -> None:
    signup(client)
    client.cookies.clear()

    wrong_password = client.post("/api/auth/login", json={"username": "ada", "password": "wrong horse"})
    unknown_user = client.post("/api/auth/login", json={"username": "bob", "password": PASSWORD})
    short_password = client.post("/api/auth/login", json={"username": "ada", "password": "x"})

    assert wrong_password.status_code == unknown_user.status_code == short_password.status_code == 401
    assert (
        wrong_password.json()
        == unknown_user.json()
        == short_password.json()
        == {
            "detail": "Incorrect username or password.",
            "code": "unauthorized",
        }
    )


def test_login_then_logout(client: TestClient) -> None:
    signup(client)
    login(client)
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_requests_without_or_with_bad_cookies_are_rejected(client: TestClient) -> None:
    client.cookies.clear()
    missing = client.get("/api/auth/me")
    tampered = client.get("/api/auth/me", headers={"Cookie": "tutor_session=not-a-token"})

    assert missing.json() == {"detail": "Please log in to continue.", "code": "unauthorized"}
    assert tampered.status_code == 401


def test_sessions_expire(client: TestClient, clock: FixedClock) -> None:
    signup(client)
    clock.advance(days=8)

    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert "expired" in response.json()["detail"]


@pytest.mark.parametrize(
    ("username", "password"),
    [("ab", PASSWORD), ("has space", PASSWORD), ("ada", "short"), ("ada", "é" * 37)],
)
def test_invalid_credentials_are_rejected_without_echoing_them(
    client: TestClient, username: str, password: str
) -> None:
    response = client.post("/api/auth/register", json={"username": username, "password": password})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"
    assert password not in response.text


def test_passwords_are_never_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    signup(client, password="very secret horse")
    assert "very secret horse" not in caplog.text
