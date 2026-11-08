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


def _graded(met: tuple[bool, ...], misconception: str | None, hint: str | None = None) -> AnswerFeedback:
    question = ShortAnswerQuestion(
        prompt="Explain loops.",
        rubric=[RubricCriterion(description=f"Point {i}") for i in range(len(met))],
        reference_answer="A loop repeats while a condition holds.",
    )
    grade = RubricGrade(
        criteria=[CriterionResult(criterion="x", met=m, comment="ok") for m in met],
        explanation="You described repetition and the stop condition.",
        misconception=misconception,
        hint=hint,
    )
    return feedback_from_rubric(0, question, grade)


@pytest.mark.parametrize(
    "placeholder",
    [
        "None",
        "none.",
        "N/A",
        "n/a",
        "NA",
        "null",
        "Nil",
        " No misconception ",
        "No misconceptions.",
        "no misconception detected",
        "Not applicable",
        '"none"',
        "",
        "Nothing",
        "No errors",
        "No mistakes",
        "There are no misconceptions",
        "No misconceptions were detected",
        "No apparent misconceptions",
        "No significant misconceptions",
        "None observed",
        "No misconception identified in the answer",
        "- None",
        "(none)",
        "[none]",
        "**None**",
        "`None`",
        "N.A.",
        "-",
        "...",
    ],
)
def test_placeholder_misconceptions_are_dropped(placeholder: str) -> None:
    assert _graded((True, False), placeholder).misconception is None


def test_real_misconception_is_kept_when_the_answer_is_incomplete() -> None:
    feedback = _graded((True, False), " Thinks a loop runs once. ")
    assert feedback.misconception == "Thinks a loop runs once."


@pytest.mark.parametrize("text", ["Thinks a loop runs once.", "None"])
def test_misconception_is_dropped_when_every_criterion_is_met(text: str) -> None:
    assert _graded((True, True), text).misconception is None


@pytest.mark.parametrize(
    "text",
    [
        "None of the loop forms repeat",
        "Student thinks no misconceptions exist",
        "Thinks range(5) includes 5",
        "No understanding that lists are mutable",
    ],
)
def test_misconception_that_merely_mentions_a_placeholder_word_is_kept(text: str) -> None:
    assert _graded((False,), text).misconception == text


@pytest.mark.parametrize("blank", ["   ", "\n\t "])
def test_whitespace_only_misconception_is_dropped(blank: str) -> None:
    question = short()
    grade = RubricGrade.model_construct(  # skips the schema's own stripping, which would hide the gap
        criteria=[CriterionResult(criterion="x", met=False, comment="ok") for _ in question.rubric],
        explanation="You described repetition and the stop condition.",
        misconception=blank,
        hint=blank,
    )

    feedback = feedback_from_rubric(0, question, grade)

    assert (feedback.misconception, feedback.hint) == (None, None)


_PLACEHOLDERS = [
    "No hint needed",
    "No hint is needed",
    "No hint available",
    "No hint required",
    "No hint necessary",
    "No hints provided",
    "Nothing to report",
    "Nothing found",
    "Nothing detected",
    "None at all",
    "Not available",
    "N-A",
    "n / a",
]


@pytest.mark.parametrize(
    "placeholder", ["None", "N/A", "n/a", "- None", "**None**", "No hint", "-", "   ", *_PLACEHOLDERS]
)
def test_placeholder_hints_are_dropped(placeholder: str) -> None:
    assert _graded((True, False), "Thinks a loop runs once.", hint=placeholder).hint is None


@pytest.mark.parametrize("placeholder", _PLACEHOLDERS)
def test_hint_style_placeholder_misconceptions_are_dropped(placeholder: str) -> None:
    assert _graded((False,), placeholder).misconception is None


@pytest.mark.parametrize(
    "text",
    [
        "No hint needed, but consider ranges",
        "No understanding of scope",
        "None of the loop forms repeat",
        "Nothing is returned by print, so the claim is wrong",
        "Not converting the int before concatenation",
        "N/A values break the sum",
        "No base case causes infinite recursion",
        "No errors are raised by integer division",
        "Not available offline is a property of the cache",
        "C++",
        "-1",
    ],
)
def test_real_hint_that_starts_like_a_placeholder_is_kept(text: str) -> None:
    assert _graded((True, False), None, hint=text).hint == text


def test_real_hint_is_kept() -> None:
    assert _graded((True, False), None, hint="Try a two-line for loop.").hint == "Try a two-line for loop."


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
