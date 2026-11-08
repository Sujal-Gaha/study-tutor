"""Request and response bodies that belong to the HTTP layer only."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from study_tutor.tutor.schemas import OutputModel

Username = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
]


class Credentials(BaseModel):
    username: Username
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def _bcrypt_limit(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Password must be at most 72 bytes.")
        return value


class LoginIn(BaseModel):
    """Lenient on purpose: any mismatch is reported as "Incorrect username or password"."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LearnerOut(OutputModel):
    id: str
    username: str
    has_profile: bool
