from collections.abc import AsyncIterator
from typing import Protocol

from study_tutor.tutor.schemas import (
    LessonRequest,
    QuizDraft,
    QuizRequest,
    RubricGrade,
    ShortAnswerQuestion,
    Syllabus,
)


class TutorModel(Protocol):
    """Everything the tutor needs from a language model. Implemented by Ollama and by a fake."""

    async def draft_syllabus(self, subject: str, goals: str) -> Syllabus: ...

    def stream_lesson(self, request: LessonRequest) -> AsyncIterator[str]: ...

    async def draft_quiz(self, request: QuizRequest) -> QuizDraft: ...

    async def grade_short_answer(self, question: ShortAnswerQuestion, answer: str) -> RubricGrade: ...
