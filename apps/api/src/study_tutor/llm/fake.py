"""Deterministic TutorModel for tests and the offline demo."""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from study_tutor.errors import AppError
from study_tutor.tutor.schemas import (
    CriterionResult,
    LessonRequest,
    QuizDraft,
    QuizRequest,
    RubricGrade,
    ShortAnswerQuestion,
    Syllabus,
)


@dataclass(frozen=True)
class FakeCourse:
    syllabus: Syllabus
    lesson: str
    quiz: QuizDraft

    @classmethod
    def from_json(cls, path: Path) -> Self:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            syllabus=Syllabus.model_validate(data["syllabus"]),
            lesson=data["lesson"],
            quiz=QuizDraft.model_validate(data["quiz"]),
        )


class FakeTutorModel:
    """Returns the course's content. A short answer passes when it contains the word "correct"."""

    def __init__(self, course: FakeCourse, *, failures: dict[str, AppError] | None = None) -> None:
        self.course = course
        self.failures: dict[str, AppError] = dict(failures or {})
        self.calls: list[str] = []
        self.lesson_requests: list[LessonRequest] = []
        self.quiz_requests: list[QuizRequest] = []

    def _enter(self, name: str) -> None:
        self.calls.append(name)
        error = self.failures.get(name)
        if error is not None:
            raise error

    async def draft_syllabus(self, subject: str, goals: str) -> Syllabus:
        self._enter("draft_syllabus")
        return self.course.syllabus

    async def stream_lesson(self, request: LessonRequest) -> AsyncIterator[str]:
        self._enter("stream_lesson")
        self.lesson_requests.append(request)
        for word in self.course.lesson.split(" "):
            yield word + " "

    async def draft_quiz(self, request: QuizRequest) -> QuizDraft:
        self._enter("draft_quiz")
        self.quiz_requests.append(request)
        return self.course.quiz

    async def grade_short_answer(self, question: ShortAnswerQuestion, answer: str) -> RubricGrade:
        self._enter("grade_short_answer")
        met = "correct" in answer.lower()
        return RubricGrade(
            criteria=[
                CriterionResult(criterion=c.description, met=met, comment="Covered." if met else "Missing.")
                for c in question.rubric
            ],
            explanation="Your answer covers the key idea."
            if met
            else "Your answer misses the key idea from the lesson.",
            misconception=None if met else "Confuses the core idea of this topic.",
            hint=None if met else "Re-read the worked example in the lesson.",
        )
