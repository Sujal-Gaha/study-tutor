from datetime import UTC, datetime, timedelta

import jwt
import pytest

from study_tutor.auth.tokens import create_access_token, decode_access_token
from study_tutor.errors import AuthError

SECRET = "s" * 40
NOW = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)


def test_round_trip() -> None:
    token = create_access_token("L1", SECRET, timedelta(hours=1), NOW)
    assert decode_access_token(token, SECRET, NOW + timedelta(minutes=59)) == "L1"


def test_wrong_secret_is_rejected() -> None:
    token = create_access_token("L1", SECRET, timedelta(hours=1), NOW)
    with pytest.raises(AuthError):
        decode_access_token(token, "t" * 40, NOW)


def test_expired_token_is_rejected() -> None:
    token = create_access_token("L1", SECRET, timedelta(days=1), NOW)
    with pytest.raises(AuthError, match="expired"):
        decode_access_token(token, SECRET, NOW + timedelta(days=1, seconds=1))


def test_tampered_token_is_rejected() -> None:
    token = create_access_token("L1", SECRET, timedelta(hours=1), NOW)
    with pytest.raises(AuthError):
        decode_access_token(token[:-2] + "xx", SECRET, NOW)


def test_token_without_subject_is_rejected() -> None:
    token = jwt.encode({"iat": int(NOW.timestamp()), "exp": int(NOW.timestamp()) + 60}, SECRET, "HS256")
    with pytest.raises(AuthError):
        decode_access_token(token, SECRET, NOW)
