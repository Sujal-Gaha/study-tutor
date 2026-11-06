import pytest

from study_tutor.errors import LLMUnavailableError
from study_tutor.llm.fake import FakeTutorModel
from study_tutor.tutor.schemas import LessonRequest, TopicContext


def _request() -> LessonRequest:
    topic = TopicContext(
        topic_id="T1",
        position=0,
        title="Variables",
        summary="Names.",
        reason="new",
        difficulty="intro",
        is_review=False,
    )
    return LessonRequest(subject="Python", goals="Automate", topic=topic)


async def test_fake_streams_the_course_lesson(fake_model: FakeTutorModel) -> None:
    text = "".join([chunk async for chunk in fake_model.stream_lesson(_request())])

    assert text.strip() == fake_model.course.lesson
    assert fake_model.calls == ["stream_lesson"]
    assert fake_model.lesson_requests[0].topic.title == "Variables"


async def test_fake_grades_by_keyword(fake_model: FakeTutorModel) -> None:
    question = fake_model.course.quiz.short_answer

    good = await fake_model.grade_short_answer(question, "This is CORRECT")
    bad = await fake_model.grade_short_answer(question, "no idea")

    assert all(c.met for c in good.criteria) and good.misconception is None
    assert not any(c.met for c in bad.criteria) and bad.misconception and bad.hint


async def test_fake_raises_configured_failures(fake_model: FakeTutorModel) -> None:
    fake_model.failures["draft_syllabus"] = LLMUnavailableError("down")

    with pytest.raises(LLMUnavailableError):
        await fake_model.draft_syllabus("Python", "Automate")
