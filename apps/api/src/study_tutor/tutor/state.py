import operator
from typing import Annotated, Any, TypedDict

from study_tutor.tutor.events import FinishReason
from study_tutor.tutor.schemas import TopicReason


class NextTopic(TypedDict):
    topic_id: str
    title: str
    reason: TopicReason


class TutorState(TypedDict, total=False):
    """Checkpointed graph state. Values are JSON-compatible; nodes re-validate them with Pydantic."""

    learner_id: str
    session_id: str
    topics_done: Annotated[list[str], operator.add]
    topic: dict[str, Any] | None  # TopicContext
    sources: list[dict[str, Any]]  # SourceChunk
    lesson: str
    questions: list[dict[str, Any]]  # Question
    question_index: int
    feedback: list[dict[str, Any]]  # AnswerFeedback
    pending_answer: dict[str, Any] | None  # Answer
    next_topic: NextTopic | None
    finish_requested: bool
    finished_reason: FinishReason | None
