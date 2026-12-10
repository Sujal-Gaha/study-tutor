import logging
from collections.abc import AsyncIterator, Callable

import httpx
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_ollama import ChatOllama
from ollama import ResponseError
from pydantic import BaseModel, ValidationError

from study_tutor.config import Settings
from study_tutor.errors import LLMOutputError, LLMUnavailableError
from study_tutor.llm.prompts import grading_messages, lesson_messages, quiz_messages, syllabus_messages
from study_tutor.metrics import record_llm_call
from study_tutor.tutor.schemas import (
    LessonRequest,
    QuizDraft,
    QuizRequest,
    RubricGrade,
    ShortAnswerQuestion,
    Syllabus,
)

logger = logging.getLogger(__name__)

MAX_LESSON_CHARS = 6000
_CONNECTION_ERRORS = (httpx.TransportError, ConnectionError, TimeoutError, ResponseError)


class OllamaTutorModel:
    def __init__(self, settings: Settings, chat: BaseChatModel | None = None) -> None:
        self._model_name = settings.ollama_model
        self._max_retries = settings.llm_max_retries
        self._chat: BaseChatModel = chat or ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=0.3,
            # qwen3 otherwise streams its reasoning into the content; with reasoning=True it is returned separately and we discard it (never logged).
            # Non-thinking models (e.g. mistral:7b) reject any explicit `think` flag with HTTP 400, so omit it (None) unless enabled.
            reasoning=True if settings.ollama_reasoning else None,
            client_kwargs={"timeout": settings.llm_timeout_seconds},
        )

    def _unavailable(self) -> LLMUnavailableError:
        return LLMUnavailableError(
            "The tutor model is unavailable. Check that Ollama is running and the model "
            f"'{self._model_name}' is pulled."
        )

    async def _structured[T: BaseModel](
        self,
        schema: type[T],
        messages: list[BaseMessage],
        check: Callable[[T], None] | None = None,
    ) -> T:
        runnable = self._chat.with_structured_output(schema, method="json_schema")
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                raw = await runnable.ainvoke(messages)
                parsed = raw if isinstance(raw, schema) else schema.model_validate(raw)
                if check is not None:
                    check(parsed)
            except _CONNECTION_ERRORS as exc:
                record_llm_call(retries=attempt, failed=True)
                raise self._unavailable() from exc
            except (ValidationError, OutputParserException, ValueError) as exc:
                last_error = exc
                logger.warning("Invalid %s from model (attempt %d)", schema.__name__, attempt + 1)
                continue
            record_llm_call(retries=attempt)
            return parsed
        record_llm_call(retries=self._max_retries, failed=True)
        raise LLMOutputError(
            "The tutor model returned an invalid response. Please try again."
        ) from last_error

    async def draft_syllabus(self, subject: str, goals: str) -> Syllabus:
        return await self._structured(Syllabus, syllabus_messages(subject, goals))

    async def stream_lesson(self, request: LessonRequest) -> AsyncIterator[str]:
        produced = 0
        try:
            async for chunk in self._chat.astream(lesson_messages(request)):
                text = str(chunk.text)
                if not text:
                    continue
                remaining = MAX_LESSON_CHARS - produced
                if remaining <= 0:
                    break
                text = text[:remaining]
                produced += len(text)
                yield text
        except _CONNECTION_ERRORS as exc:
            record_llm_call(failed=True)
            raise self._unavailable() from exc
        record_llm_call()

    async def draft_quiz(self, request: QuizRequest) -> QuizDraft:
        return await self._structured(QuizDraft, quiz_messages(request))

    async def grade_short_answer(self, question: ShortAnswerQuestion, answer: str) -> RubricGrade:
        def matches_rubric(grade: RubricGrade) -> None:
            if len(grade.criteria) != len(question.rubric):
                raise ValueError("criteria count does not match the rubric")

        return await self._structured(RubricGrade, grading_messages(question, answer), matches_rubric)
