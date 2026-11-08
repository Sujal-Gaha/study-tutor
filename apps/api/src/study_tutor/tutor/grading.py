import re
from collections.abc import Sequence

from study_tutor.errors import LLMOutputError
from study_tutor.tutor.schemas import (
    AnswerFeedback,
    CriterionResult,
    Difficulty,
    MCAnswer,
    MCQuestion,
    RubricGrade,
    ShortAnswerQuestion,
)

PASS_THRESHOLD = 0.7

# Small models fill the field with a "nothing here" marker instead of leaving it empty.
_NO_MISCONCEPTION = re.compile(
    r"(none|n/?a|null|nil|not applicable|no( misconceptions?)?( (detected|found|identified))?"
    r"|none (detected|found|identified))",
    re.IGNORECASE,
)


def grade_mcq(index: int, question: MCQuestion, answer: MCAnswer) -> AnswerFeedback:
    chosen = question.options[answer.selected_index]
    rationale = question.option_rationales[answer.selected_index]
    correct = answer.selected_index == question.correct_index
    return AnswerFeedback(
        question_index=index,
        kind="mcq",
        score=1.0 if correct else 0.0,
        correct=correct,
        explanation=question.explanation if correct else f"{rationale} {question.explanation}",
        misconception=None if correct else f'Chose "{chosen}": {rationale}',
        correct_answer=question.options[question.correct_index],
    )


def _clean_misconception(text: str | None, score: float) -> str | None:
    """Drop empty and placeholder text, and anything reported for a fully correct answer."""
    if score >= 1.0 or not text:
        return None
    marker = text.strip().strip("\"'").rstrip(".!").strip()
    return None if _NO_MISCONCEPTION.fullmatch(marker) else text


def feedback_from_rubric(index: int, question: ShortAnswerQuestion, grade: RubricGrade) -> AnswerFeedback:
    if len(grade.criteria) != len(question.rubric):
        raise LLMOutputError("The tutor model graded against the wrong rubric. Please try again.")
    criteria = [
        CriterionResult(criterion=rubric.description, met=result.met, comment=result.comment)
        for rubric, result in zip(question.rubric, grade.criteria, strict=True)
    ]
    score = sum(c.met for c in criteria) / len(criteria)
    return AnswerFeedback(
        question_index=index,
        kind="short",
        score=score,
        correct=score >= PASS_THRESHOLD,
        explanation=grade.explanation,
        misconception=_clean_misconception(grade.misconception, score),
        hint=grade.hint or None,
        criteria=criteria,
        correct_answer=question.reference_answer,
    )


def topic_score(feedback: Sequence[AnswerFeedback]) -> float:
    return sum(f.score for f in feedback) / len(feedback) if feedback else 0.0


def difficulty_for(last_score: float | None) -> Difficulty:
    if last_score is None or last_score < 0.5:
        return "intro"
    if last_score < 0.8:
        return "core"
    return "stretch"
