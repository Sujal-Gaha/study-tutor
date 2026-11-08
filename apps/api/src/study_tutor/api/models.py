"""Request and response bodies that belong to the HTTP layer only."""

from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator

from study_tutor.db.documents import DocumentRecord
from study_tutor.db.profiles import Profile
from study_tutor.tutor.schemas import OutputModel, TopicReason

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


class ProfileIn(BaseModel):
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    goals: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class TopicOut(OutputModel):
    id: str
    position: int
    title: str
    summary: str


class ProfileOut(OutputModel):
    subject: str
    goals: str
    topics: list[TopicOut]

    @classmethod
    def from_profile(cls, profile: Profile) -> Self:
        return cls(
            subject=profile.subject,
            goals=profile.goals,
            topics=[
                TopicOut(id=t.id, position=t.position, title=t.title, summary=t.summary)
                for t in profile.topics
            ],
        )


class TopicProgressOut(OutputModel):
    topic_id: str
    position: int
    title: str
    summary: str
    attempts: int
    last_score: float | None
    best_score: float | None
    mastered: bool
    due_at: str | None
    last_studied_at: str | None
    review_due: bool
    misconceptions: list[str]


class RecommendationOut(OutputModel):
    topic_id: str
    title: str
    reason: TopicReason


class ProgressOut(OutputModel):
    subject: str
    topics: list[TopicProgressOut]
    recommendation: RecommendationOut | None
    mastered_count: int
    total_topics: int


class SessionStartOut(OutputModel):
    session_id: str
    resumed: bool


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=72)


class DocumentOut(OutputModel):
    id: str
    filename: str
    size_bytes: int
    chunk_count: int
    created_at: str

    @classmethod
    def from_record(cls, record: DocumentRecord) -> Self:
        return cls(
            id=record.id,
            filename=record.filename,
            size_bytes=record.size_bytes,
            chunk_count=record.chunk_count,
            created_at=record.created_at,
        )
