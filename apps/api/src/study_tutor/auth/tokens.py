from datetime import datetime, timedelta

import jwt

from study_tutor.errors import AuthError

ALGORITHM = "HS256"
_EXPIRED = "Your session has expired. Please log in again."


def create_access_token(learner_id: str, secret: str, ttl: timedelta, now: datetime) -> str:
    claims = {"sub": learner_id, "iat": int(now.timestamp()), "exp": int((now + ttl).timestamp())}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str, now: datetime) -> str:
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            # Time claims are checked below against the injected clock, not the wall clock.
            options={"require": ["sub", "exp", "iat"], "verify_exp": False, "verify_iat": False},
        )
    except jwt.PyJWTError as exc:
        raise AuthError(_EXPIRED) from exc
    subject = claims.get("sub")
    expires = claims.get("exp")
    if not isinstance(subject, str) or not subject or not isinstance(expires, int):
        raise AuthError(_EXPIRED)
    if expires <= int(now.timestamp()):
        raise AuthError(_EXPIRED)
    return subject
