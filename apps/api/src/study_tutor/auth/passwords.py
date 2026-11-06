from functools import lru_cache

import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """A real bcrypt hash, so logins for unknown usernames take as long as real ones."""
    return hash_password("timing-equaliser-not-a-real-password")
