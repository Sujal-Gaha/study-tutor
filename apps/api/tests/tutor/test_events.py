import pytest
from pydantic import ValidationError

from study_tutor.tutor.events import (
    DecisionEvent,
    ErrorEvent,
    LessonDeltaEvent,
    QuestionEvent,
    TopicPublic,
    prompt_adapter,
    tutor_event_adapter,
)
from study_tutor.tutor.schemas import MCQuestionPublic, TopicContext


def test_events_round_trip_through_the_adapter() -> None:
    question = QuestionEvent(
        index=0, total=3, question=MCQuestionPublic(prompt="Pick one?", options=list("abcd"))
    )
    for event in (question, LessonDeltaEvent(text="Hi "), ErrorEvent(code="llm_unavailable", detail="down")):
        assert tutor_event_adapter.validate_python(event.model_dump(mode="json")) == event


def test_prompt_adapter_accepts_only_prompts() -> None:
    decision = DecisionEvent(completed_topic="Loops", next_topic="Functions", next_reason="new")
    assert prompt_adapter.validate_python(decision.model_dump(mode="json")) == decision
    with pytest.raises(ValidationError):
        prompt_adapter.validate_python(LessonDeltaEvent(text="x").model_dump(mode="json"))


def test_topic_public_hides_misconceptions() -> None:
    context = TopicContext(
        topic_id="T1",
        position=0,
        title="Loops",
        summary="Repeat.",
        reason="new",
        difficulty="intro",
        misconceptions=["secret"],
        is_review=False,
    )
    assert "misconceptions" not in TopicPublic.from_context(context).model_dump()
