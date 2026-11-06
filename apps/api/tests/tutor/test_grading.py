import pytest
from tutor.test_schemas import mcq, short  # tests/ is on pythonpath; helpers are imported by package path

from study_tutor.errors import LLMOutputError
from study_tutor.tutor.grading import difficulty_for, feedback_from_rubric, grade_mcq, topic_score
from study_tutor.tutor.schemas import (
    AnswerFeedback,
    CriterionResult,
    MCAnswer,
    RubricCriterion,
    RubricGrade,
    ShortAnswerQuestion,
)


def test_correct_mcq() -> None:
    feedback = grade_mcq(0, mcq(), MCAnswer(selected_index=0))

    assert (feedback.score, feedback.correct, feedback.misconception) == (1.0, True, None)
    assert feedback.correct_answer == "def"
    assert "Python uses def" in feedback.explanation


def test_wrong_mcq_explains_the_mistake() -> None:
    feedback = grade_mcq(1, mcq(), MCAnswer(selected_index=2))

    assert (feedback.question_index, feedback.score, feedback.correct) == (1, 0.0, False)
    assert feedback.misconception == 'Chose "lambda": Anonymous only.'
    assert "Anonymous only." in feedback.explanation
    assert "Python uses def" in feedback.explanation


def test_rubric_score_is_computed_from_met_criteria() -> None:
    question = ShortAnswerQuestion(
        prompt="Explain loops.",
        rubric=[RubricCriterion(description=d) for d in ("Repetition", "Condition", "Example")],
        reference_answer="A loop repeats while a condition holds, e.g. for i in range(3).",
    )
    grade = RubricGrade(
        criteria=[
            CriterionResult(criterion="model text ignored", met=True, comment="Good."),
            CriterionResult(criterion="x", met=True, comment="Yes."),
            CriterionResult(criterion="y", met=False, comment="No example given."),
        ],
        explanation="You described repetition and the stop condition but gave no example.",
        misconception=None,
        hint="Try writing a two-line for loop.",
    )

    feedback = feedback_from_rubric(2, question, grade)

    assert feedback.score == pytest.approx(2 / 3)
    assert not feedback.correct
    assert [c.criterion for c in feedback.criteria] == ["Repetition", "Condition", "Example"]
    assert feedback.hint == "Try writing a two-line for loop."
    assert feedback.correct_answer == question.reference_answer


def test_rubric_count_mismatch_is_invalid_output() -> None:
    grade = RubricGrade(
        criteria=[
            CriterionResult(criterion="a", met=True, comment="ok"),
            CriterionResult(criterion="b", met=True, comment="ok"),
        ],
        explanation="Looks fine overall.",
        misconception=None,
        hint=None,
    )
    with pytest.raises(LLMOutputError):
        feedback_from_rubric(2, short(), grade)


def _fb(score: float) -> AnswerFeedback:
    return AnswerFeedback(
        question_index=0, kind="mcq", score=score, correct=score >= 0.7, explanation="e", correct_answer="a"
    )


def test_topic_score_is_the_mean() -> None:
    assert topic_score([_fb(1.0), _fb(0.0), _fb(0.5)]) == pytest.approx(0.5)
    assert topic_score([]) == 0.0


@pytest.mark.parametrize(
    ("last_score", "difficulty"),
    [(None, "intro"), (0.4, "intro"), (0.5, "core"), (0.79, "core"), (0.8, "stretch"), (1.0, "stretch")],
)
def test_difficulty_for(last_score: float | None, difficulty: str) -> None:
    assert difficulty_for(last_score) == difficulty
