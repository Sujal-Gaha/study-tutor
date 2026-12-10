from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_ollama import ChatOllama

from study_tutor.config import Settings
from study_tutor.errors import LLMOutputError, LLMUnavailableError
from study_tutor.llm.ollama import MAX_LESSON_CHARS, OllamaTutorModel
from study_tutor.metrics import track
from study_tutor.tutor.schemas import LessonRequest, RubricCriterion, ShortAnswerQuestion, TopicContext

VALID_SYLLABUS = {
    "topics": [
        {"title": "Variables", "summary": "Naming values for later use."},
        {"title": "Conditionals", "summary": "Choosing which code runs."},
        {"title": "Loops", "summary": "Repeating work with loops."},
    ]
}


class ScriptedChatModel(GenericFakeChatModel):
    """Streams `messages` like GenericFakeChatModel; structured calls return `structured` items in order."""

    structured: list[Any] = []

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Runnable[Any, Any]:
        outputs = iter(self.structured)

        async def respond(_: Any) -> Any:
            item = next(outputs)
            if isinstance(item, BaseException):
                raise item
            return item

        return RunnableLambda(respond)


class FailingStreamChatModel(GenericFakeChatModel):
    async def _astream(self, *args: Any, **kwargs: Any) -> Any:
        raise ConnectionError("connection refused")
        yield  # pragma: no cover  (makes this an async generator)


class ReasoningStreamChatModel(GenericFakeChatModel):
    """Streams chunks that carry a separate reasoning payload, like Ollama with reasoning=True."""

    async def _astream(self, *args: Any, **kwargs: Any) -> AsyncIterator[ChatGenerationChunk]:
        for piece in ("Loops ", "repeat."):
            yield ChatGenerationChunk(
                message=AIMessageChunk(content=piece, additional_kwargs={"reasoning_content": "secret plan"})
            )


def model(settings: Settings, *, structured: list[Any] | None = None, lesson: str = "") -> OllamaTutorModel:
    chat = ScriptedChatModel(messages=iter([AIMessage(content=lesson)]), structured=structured or [])
    return OllamaTutorModel(settings, chat=chat)


def lesson_request() -> LessonRequest:
    topic = TopicContext(
        topic_id="T1",
        position=0,
        title="Loops",
        summary="Repeat.",
        reason="new",
        difficulty="intro",
        is_review=False,
    )
    return LessonRequest(subject="Python", goals="Automate", topic=topic)


async def test_structured_parses_valid_output(settings: Settings) -> None:
    async with track("test") as metrics:
        syllabus = await model(settings, structured=[VALID_SYLLABUS]).draft_syllabus("Python", "Automate")

    assert [t.title for t in syllabus.topics] == ["Variables", "Conditionals", "Loops"]
    assert (metrics.llm_calls, metrics.llm_retries, metrics.llm_failures) == (1, 0, 0)


async def test_structured_retry_recovers(settings: Settings) -> None:
    async with track("test") as metrics:
        await model(settings, structured=[{"topics": []}, VALID_SYLLABUS]).draft_syllabus(
            "Python", "Automate"
        )

    assert (metrics.llm_calls, metrics.llm_retries) == (1, 1)


async def test_structured_retries_then_raises_output_error(settings: Settings) -> None:
    invalid = {"topics": [{"title": "x", "summary": "too short"}]}
    async with track("test") as metrics:
        with pytest.raises(LLMOutputError, match="invalid response"):
            await model(settings, structured=[invalid] * 3).draft_syllabus("Python", "Automate")

    assert (metrics.llm_retries, metrics.llm_failures) == (2, 1)


@pytest.mark.parametrize(
    "error",
    [ConnectionError("refused"), httpx.ConnectError("refused"), httpx.ReadTimeout("slow")],
)
async def test_connection_error_maps_to_unavailable(settings: Settings, error: Exception) -> None:
    with pytest.raises(LLMUnavailableError, match="Check that Ollama is running"):
        await model(settings, structured=[error]).draft_syllabus("Python", "Automate")


async def test_grade_rejects_criteria_count_mismatch(settings: Settings) -> None:
    question = ShortAnswerQuestion(
        prompt="Explain loops.",
        rubric=[RubricCriterion(description="Mentions repetition")],
        reference_answer="Loops repeat code.",
    )
    two_criteria = {
        "criteria": [
            {"criterion": "a", "met": True, "comment": "ok"},
            {"criterion": "b", "met": True, "comment": "ok"},
        ],
        "explanation": "Looks fine overall.",
        "misconception": None,
        "hint": None,
    }
    with pytest.raises(LLMOutputError):
        await model(settings, structured=[two_criteria] * 3).grade_short_answer(question, "they repeat")


async def test_stream_lesson_yields_text(settings: Settings) -> None:
    tutor = model(settings, lesson="Loops repeat a block of code.")

    text = "".join([chunk async for chunk in tutor.stream_lesson(lesson_request())])

    assert text == "Loops repeat a block of code."


async def test_stream_lesson_is_truncated(settings: Settings) -> None:
    tutor = model(settings, lesson="word " * 3000)

    text = "".join([chunk async for chunk in tutor.stream_lesson(lesson_request())])

    assert len(text) == MAX_LESSON_CHARS


def test_default_chat_returns_reasoning_separately(settings: Settings) -> None:
    tutor = OllamaTutorModel(settings)

    assert isinstance(tutor._chat, ChatOllama)
    assert tutor._chat.reasoning is True


@pytest.mark.parametrize("reasoning", [False, None])
def test_non_reasoning_omits_think_parameter(settings: Settings, reasoning: bool | None) -> None:
    tutor = OllamaTutorModel(settings.model_copy(update={"ollama_reasoning": reasoning}))

    assert isinstance(tutor._chat, ChatOllama)
    assert tutor._chat.reasoning is None


async def test_stream_lesson_never_yields_reasoning(settings: Settings) -> None:
    tutor = OllamaTutorModel(settings, chat=ReasoningStreamChatModel(messages=iter([])))

    text = "".join([chunk async for chunk in tutor.stream_lesson(lesson_request())])

    assert text == "Loops repeat."
    assert "secret plan" not in text


async def test_stream_connection_error_maps_to_unavailable(settings: Settings) -> None:
    tutor = OllamaTutorModel(settings, chat=FailingStreamChatModel(messages=iter([])))

    with pytest.raises(LLMUnavailableError):
        async for _ in tutor.stream_lesson(lesson_request()):
            pass
