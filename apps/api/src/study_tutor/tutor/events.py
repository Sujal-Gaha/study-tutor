"""Events streamed to the client while the tutor graph runs. Interrupt payloads are prompt events."""

from typing import Annotated, Literal, Self

from pydantic import Field, TypeAdapter

from study_tutor.tutor.schemas import (
    AnswerFeedback,
    Difficulty,
    OutputModel,
    QuestionPublic,
    TopicContext,
    TopicReason,
)

FinishReason = Literal["learner_finished", "all_caught_up", "session_limit"]


class SourceRef(OutputModel):
    document_id: str
    filename: str
    chunk_index: int


class TopicPublic(OutputModel):
    topic_id: str
    title: str
    summary: str
    position: int
    reason: TopicReason
    difficulty: Difficulty
    is_review: bool

    @classmethod
    def from_context(cls, topic: TopicContext) -> Self:
        return cls(
            topic_id=topic.topic_id,
            title=topic.title,
            summary=topic.summary,
            position=topic.position,
            reason=topic.reason,
            difficulty=topic.difficulty,
            is_review=topic.is_review,
        )


class TopicStartedEvent(OutputModel):
    event: Literal["topic_started"] = "topic_started"
    topic: TopicPublic
    sources: list[SourceRef] = Field(default_factory=list)


class LessonDeltaEvent(OutputModel):
    event: Literal["lesson_delta"] = "lesson_delta"
    text: str


class QuestionEvent(OutputModel):
    event: Literal["question"] = "question"
    index: int
    total: int
    question: QuestionPublic


class FeedbackEvent(OutputModel):
    event: Literal["feedback"] = "feedback"
    feedback: AnswerFeedback


class TopicCompleteEvent(OutputModel):
    event: Literal["topic_complete"] = "topic_complete"
    topic_id: str
    title: str
    score: float
    mastered: bool
    next_review_at: str | None
    misconceptions: list[str]


class DecisionEvent(OutputModel):
    event: Literal["decision"] = "decision"
    completed_topic: str
    next_topic: str
    next_reason: TopicReason


class SessionFinishedEvent(OutputModel):
    event: Literal["session_finished"] = "session_finished"
    reason: FinishReason


class ErrorEvent(OutputModel):
    event: Literal["error"] = "error"
    code: str
    detail: str


TutorEventModel = (
    TopicStartedEvent
    | LessonDeltaEvent
    | QuestionEvent
    | FeedbackEvent
    | TopicCompleteEvent
    | DecisionEvent
    | SessionFinishedEvent
    | ErrorEvent
)
TutorEvent = Annotated[TutorEventModel, Field(discriminator="event")]
tutor_event_adapter: TypeAdapter[TutorEventModel] = TypeAdapter(TutorEvent)

PromptEventModel = QuestionEvent | DecisionEvent
PromptEvent = Annotated[PromptEventModel, Field(discriminator="event")]
prompt_adapter: TypeAdapter[PromptEventModel] = TypeAdapter(PromptEvent)
