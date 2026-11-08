import gc
from collections.abc import AsyncIterator

import pytest
from conftest import FixedClock, make_learner, open_service

from study_tutor.config import Settings
from study_tutor.db.database import Database
from study_tutor.db.learners import Learner
from study_tutor.db.profiles import ProfileRepo
from study_tutor.errors import ConflictError, InvalidInputError, LLMUnavailableError, NotFoundError
from study_tutor.llm.fake import FakeTutorModel
from study_tutor.tutor.events import DecisionEvent, ErrorEvent, QuestionEvent, TutorEventModel
from study_tutor.tutor.schemas import (
    AnswerCommand,
    DecisionCommand,
    MCAnswer,
    ShortAnswer,
    StartCommand,
)


async def collect(events: AsyncIterator[TutorEventModel]) -> list[TutorEventModel]:
    return [event async for event in events]


async def learner_with_profile(
    settings: Settings, clock: FixedClock, model: FakeTutorModel, username: str = "ada"
) -> Learner:
    db = await Database.open(settings.database_path)
    learner = await make_learner(db, clock, username)
    topics = [(t.title, t.summary) for t in model.course.syllabus.topics]
    await ProfileRepo(db, clock).create(learner.id, "Python", "Automate small tasks", topics)
    await db.close()
    return learner


def correct_mcq(model: FakeTutorModel, index: int) -> AnswerCommand:
    return AnswerCommand(answer=MCAnswer(selected_index=model.course.quiz.mcq[index].correct_index))


async def test_start_requires_a_profile(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    db = await Database.open(settings.database_path)
    learner = await make_learner(db, clock)
    await db.close()
    async with open_service(settings, clock, fake_model) as service:
        with pytest.raises(ConflictError, match="study profile"):
            await service.start_or_resume(learner.id)


async def test_start_or_resume_reuses_the_active_session(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        first, resumed_first = await service.start_or_resume(learner.id)
        second, resumed_second = await service.start_or_resume(learner.id)

    assert (resumed_first, resumed_second) == (False, True)
    assert first.id == second.id


async def test_advance_streams_lesson_until_first_question(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        events = await collect(await service.advance(learner.id, session.id, StartCommand()))
        view = await service.view(learner.id, session.id)

    assert [e.event for e in events][0] == "topic_started"
    assert isinstance(events[-1], QuestionEvent) and events[-1].index == 0
    assert isinstance(view.prompt, QuestionEvent)
    assert view.lesson.startswith("A **variable**")
    assert view.topic is not None and view.topic.title == "Variables"
    assert not view.needs_start


async def test_new_session_view_needs_start(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        view = await service.view(learner.id, session.id)

    assert view.needs_start and view.prompt is None and view.lesson == ""


async def test_answer_when_decision_pending_is_conflict(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        await collect(await service.advance(learner.id, session.id, StartCommand()))
        with pytest.raises(InvalidInputError):
            await service.advance(learner.id, session.id, AnswerCommand(answer=ShortAnswer(text="x")))
        for index in range(2):
            await collect(await service.advance(learner.id, session.id, correct_mcq(fake_model, index)))
        events = await collect(
            await service.advance(learner.id, session.id, AnswerCommand(answer=ShortAnswer(text="correct")))
        )
        assert isinstance(events[-1], DecisionEvent)

        with pytest.raises(ConflictError, match="not waiting for an answer"):
            await service.advance(learner.id, session.id, correct_mcq(fake_model, 0))
        with pytest.raises(ConflictError, match="waiting for your response"):
            await service.advance(learner.id, session.id, StartCommand())

        await collect(await service.advance(learner.id, session.id, DecisionCommand(action="finish")))
        with pytest.raises(ConflictError, match="finished"):
            await service.advance(learner.id, session.id, StartCommand())


async def test_concurrent_advance_is_rejected(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        running = await service.advance(learner.id, session.id, StartCommand())

        with pytest.raises(ConflictError, match="already working"):
            await service.advance(learner.id, session.id, StartCommand())

        await collect(running)
        await collect(await service.advance(learner.id, session.id, correct_mcq(fake_model, 0)))


async def test_foreign_session_is_not_found(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    ada = await learner_with_profile(settings, clock, fake_model, "ada")
    bob = await learner_with_profile(settings, clock, fake_model, "bob")
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(ada.id)
        with pytest.raises(NotFoundError):
            await service.view(bob.id, session.id)
        with pytest.raises(NotFoundError):
            await service.advance(bob.id, session.id, StartCommand())


async def test_model_errors_become_error_events_and_can_resume(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    fake_model.failures["stream_lesson"] = LLMUnavailableError("Ollama is down")
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        events = await collect(await service.advance(learner.id, session.id, StartCommand()))
        assert events[-1] == ErrorEvent(code="llm_unavailable", detail="Ollama is down")

        fake_model.failures.clear()
        events = await collect(await service.advance(learner.id, session.id, StartCommand()))
        assert isinstance(events[-1], QuestionEvent)


async def test_service_survives_restart(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        await collect(await service.advance(learner.id, session.id, StartCommand()))
        await collect(await service.advance(learner.id, session.id, correct_mcq(fake_model, 0)))
        before = await service.view(learner.id, session.id)

    async with open_service(settings, clock, fake_model) as service:
        after = await service.view(learner.id, session.id)
        events = await collect(await service.advance(learner.id, session.id, correct_mcq(fake_model, 1)))

    assert after == before
    assert isinstance(after.prompt, QuestionEvent) and after.prompt.index == 1
    assert len(after.feedback) == 1
    assert events[0].event == "feedback"


async def test_delete_threads_removes_checkpoints(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        await collect(await service.advance(learner.id, session.id, StartCommand()))

        await service.delete_threads(learner.id)
        view = await service.view(learner.id, session.id)

    assert view.prompt is None and view.lesson == ""


async def test_closing_an_unstarted_stream_releases_the_session(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        stream = await service.advance(learner.id, session.id, StartCommand())
        await stream.aclose()

        events = await collect(await service.advance(learner.id, session.id, StartCommand()))

    assert isinstance(events[-1], QuestionEvent)


async def test_dropping_an_unstarted_stream_releases_the_session(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        stream = await service.advance(learner.id, session.id, StartCommand())
        del stream
        gc.collect()

        events = await collect(await service.advance(learner.id, session.id, StartCommand()))

    assert isinstance(events[-1], QuestionEvent)


async def test_session_can_advance_again_after_a_full_iteration(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        await collect(await service.advance(learner.id, session.id, StartCommand()))
        events = await collect(await service.advance(learner.id, session.id, correct_mcq(fake_model, 0)))

    assert events[0].event == "feedback"


async def test_stream_closed_mid_run_can_be_resumed(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        stream = await service.advance(learner.id, session.id, StartCommand())
        for _ in range(3):
            await anext(stream)
        await stream.aclose()

        view = await service.view(learner.id, session.id)
        events = await collect(await service.advance(learner.id, session.id, StartCommand()))

    assert view.needs_start and view.prompt is None
    assert isinstance(events[-1], QuestionEvent) and events[-1].index == 0


async def test_closing_a_partly_read_stream_twice_releases_the_session_once(
    settings: Settings, clock: FixedClock, fake_model: FakeTutorModel
) -> None:
    learner = await learner_with_profile(settings, clock, fake_model)
    async with open_service(settings, clock, fake_model) as service:
        session, _ = await service.start_or_resume(learner.id)
        stream = await service.advance(learner.id, session.id, StartCommand())
        await anext(stream)
        await stream.aclose()
        await stream.aclose()

        events = await collect(await service.advance(learner.id, session.id, StartCommand()))

    assert isinstance(events[-1], QuestionEvent)
