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

_NOUN = (
    r"(?:(?:significant|apparent|obvious|noticeable|major|clear) )?"
    r"(?:misconceptions?|errors?|mistakes?|hints?)"
)
_STATE = (
    r"(?: (?:was|were|is|are))?"
    r"(?: (?:detected|found|identified|observed|apparent|present|needed|required|necessary|available|provided))?"
)
_TAIL = r"(?: (?:at all|to report))?"
_WHERE = r"(?: (?:in|from) (?:the|this|their|your) (?:student'?s? )?(?:answer|response))?"

# Small models fill the field with a "nothing here" marker instead of leaving it empty.
_PLACEHOLDER = re.compile(
    rf"none{_STATE}{_WHERE}{_TAIL}|nothing(?: (?:found|detected))?{_TAIL}|n(?: ?[./-] ?)?a|null|nil"
    rf"|not (?:applicable|available)"
    rf"|(?:there (?:are|is|were) )?no(?: {_NOUN}{_STATE}{_WHERE}{_TAIL})?",
    re.IGNORECASE,
)
_MARKUP = " \t\r\n-*_`[](){}#>\"'\u201c\u201d\u2018\u2019\u2022"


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


def _clean_text(text: str | None) -> str | None:
    """Drop empty and placeholder text, so the learner never sees a "None" label."""
    if not text:
        return None
    marker = " ".join(text.strip(_MARKUP).rstrip(".!:;,").strip(_MARKUP).split())
    if not any(char.isalnum() for char in marker) or _PLACEHOLDER.fullmatch(marker):
        return None
    return text.strip()


def _clean_misconception(text: str | None, score: float) -> str | None:
    """A fully correct answer has no misconception, whatever the model reported."""
    return None if score >= 1.0 else _clean_text(text)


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
        hint=_clean_text(grade.hint),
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
