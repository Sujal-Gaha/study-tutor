import pytest
from pydantic import ValidationError

from study_tutor.tutor.schemas import (
    AnswerCommand,
    MCAnswer,
    MCQuestion,
    QuizDraft,
    RubricCriterion,
    ShortAnswer,
    ShortAnswerQuestion,
    Syllabus,
    SyllabusTopic,
    answer_adapter,
    to_public,
)


def mcq(**overrides: object) -> MCQuestion:
    data: dict[str, object] = {
        "prompt": "Which keyword defines a function?",
        "options": ["def", "func", "lambda", "fn"],
        "correct_index": 0,
        "option_rationales": ["Correct.", "Not Python.", "Anonymous only.", "Not Python."],
        "explanation": "Python uses def for named functions.",
    }
    data.update(overrides)
    return MCQuestion.model_validate(data)


def short() -> ShortAnswerQuestion:
    return ShortAnswerQuestion(
        prompt="Explain what a loop does.",
        rubric=[RubricCriterion(description="Mentions repetition")],
        reference_answer="A loop repeats a block of code.",
    )


def test_mcq_requires_four_unique_options() -> None:
    with pytest.raises(ValidationError):
        mcq(options=["a", "b", "c"])
    with pytest.raises(ValidationError, match="unique"):
        mcq(options=["def", "DEF", "lambda", "fn"])


def test_mcq_correct_index_in_range() -> None:
    with pytest.raises(ValidationError):
        mcq(correct_index=4)


def test_syllabus_needs_three_to_eight_unique_topics() -> None:
    topic = SyllabusTopic(title="Loops", summary="Repeating work with loops.")
    with pytest.raises(ValidationError):
        Syllabus(topics=[topic, topic.model_copy(update={"title": "Other"})])
    with pytest.raises(ValidationError, match="unique"):
        Syllabus(topics=[topic, topic, topic.model_copy(update={"title": "Other"})])


def test_quiz_draft_orders_questions() -> None:
    draft = QuizDraft(mcq=[mcq(), mcq(prompt="Second question here?")], short_answer=short())
    assert [q.kind for q in draft.questions()] == ["mcq", "mcq", "short"]


def test_public_views_hide_answers() -> None:
    public_mcq = to_public(mcq()).model_dump()
    public_short = to_public(short()).model_dump()

    assert set(public_mcq) == {"kind", "prompt", "options"}
    assert set(public_short) == {"kind", "prompt", "criteria"}
    assert public_short["criteria"] == ["Mentions repetition"]


def test_answers_are_validated() -> None:
    assert isinstance(answer_adapter.validate_python({"kind": "mcq", "selected_index": 2}), MCAnswer)
    assert answer_adapter.validate_python({"kind": "short", "text": "  it repeats  "}) == ShortAnswer(
        text="it repeats"
    )
    with pytest.raises(ValidationError):
        answer_adapter.validate_python({"kind": "short", "text": "   "})
    with pytest.raises(ValidationError):
        answer_adapter.validate_python({"kind": "short", "text": "x" * 2001})
    with pytest.raises(ValidationError):
        answer_adapter.validate_python({"kind": "mcq", "selected_index": 7})


def test_answer_command_parses_nested_answer() -> None:
    command = AnswerCommand.model_validate(
        {"kind": "answer", "question_index": 1, "answer": {"kind": "mcq", "selected_index": 1}}
    )
    assert command.question_index == 1
    assert command.answer == MCAnswer(selected_index=1)
