"""Scripted end-to-end demo.

Runs one study session in two halves, with a simulated process restart in between, to show that the
checkpointed session and the learner's progress survive. Use --fake to run without Ollama.
"""

import argparse
import asyncio
import json
import sys
import tempfile
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self, TextIO

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import SecretStr

from study_tutor.auth.passwords import hash_password
from study_tutor.clock import utc_now
from study_tutor.config import Settings
from study_tutor.db.database import Database
from study_tutor.db.learners import LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.errors import AppError
from study_tutor.llm.fake import FakeCourse, FakeTutorModel
from study_tutor.llm.ollama import OllamaTutorModel
from study_tutor.llm.protocol import TutorModel
from study_tutor.logging_setup import configure_logging
from study_tutor.tutor.events import (
    DecisionEvent,
    ErrorEvent,
    FeedbackEvent,
    LessonDeltaEvent,
    QuestionEvent,
    SessionFinishedEvent,
    TopicCompleteEvent,
    TopicStartedEvent,
    TutorEventModel,
)
from study_tutor.tutor.graph import compile_tutor_graph
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.schemas import (
    AnswerCommand,
    DecisionCommand,
    MCAnswer,
    ShortAnswer,
    StartCommand,
)
from study_tutor.tutor.service import TutorService

SAMPLE_DATA = Path(__file__).resolve().parents[2] / "sample_data"

Say = Callable[[str], None]


@dataclass(frozen=True)
class DemoScript:
    username: str
    password: str
    subject: str
    goals: str
    mcq_choice: int
    short_answer: str

    @classmethod
    def from_json(cls, path: Path) -> Self:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Runtime:
    learners: LearnerRepo
    profiles: ProfileRepo
    progress: ProgressRepo
    tutor: TutorService


@asynccontextmanager
async def open_runtime(settings: Settings, model: TutorModel) -> AsyncIterator[Runtime]:
    database = await Database.open(settings.database_path)
    try:
        async with AsyncSqliteSaver.from_conn_string(settings.checkpoint_path) as saver:
            await saver.setup()
            profiles, progress = ProfileRepo(database, utc_now), ProgressRepo(database, utc_now)
            sessions = SessionRepo(database, utc_now)
            context = TutorContext(
                model=model,
                profiles=profiles,
                progress=progress,
                sessions=sessions,
                clock=utc_now,
                max_topics_per_session=settings.max_topics_per_session,
            )
            tutor = TutorService(graph=compile_tutor_graph(saver), context=context, checkpointer=saver)
            yield Runtime(LearnerRepo(database, utc_now), profiles, progress, tutor)
    finally:
        await database.close()


def _show(event: TutorEventModel, say: Say, out: TextIO) -> None:
    match event:
        case TopicStartedEvent(topic=topic):
            say(f"\nTopic: {topic.title} ({topic.reason}, {topic.difficulty})\n")
        case LessonDeltaEvent(text=text):
            out.write(text)
        case QuestionEvent(index=index, total=total, question=question):
            say(f"\n\nQuestion {index + 1} of {total}: {question.prompt}")
            if question.kind == "mcq":
                for number, option in enumerate(question.options):
                    say(f"  {number}. {option}")
        case FeedbackEvent(feedback=feedback):
            verdict = "Correct" if feedback.correct else "Not quite"
            say(f"{verdict} ({round(feedback.score * 100)}%): {feedback.explanation}")
            if feedback.misconception:
                say(f"  Watch out: {feedback.misconception}")
            if feedback.hint:
                say(f"  Hint: {feedback.hint}")
        case TopicCompleteEvent(title=title, score=score, mastered=mastered):
            say(f"\nTopic complete: {title}, score {round(score * 100)}%{' (mastered)' if mastered else ''}")
        case DecisionEvent(next_topic=next_topic):
            say(f"Up next would be: {next_topic}")
        case SessionFinishedEvent(reason=reason):
            say(f"Session finished: {reason}")
        case ErrorEvent(detail=detail):
            raise AppError(detail)


async def _drive(
    rt: Runtime,
    learner_id: str,
    session_id: str,
    command: StartCommand | AnswerCommand | DecisionCommand,
    say: Say,
    out: TextIO,
) -> None:
    async for event in await rt.tutor.advance(learner_id, session_id, command):
        _show(event, say, out)


async def _answer_current(
    rt: Runtime, learner_id: str, session_id: str, script: DemoScript, say: Say, out: TextIO
) -> None:
    view = await rt.tutor.view(learner_id, session_id)
    if not isinstance(view.prompt, QuestionEvent):
        return
    if view.prompt.question.kind == "mcq":
        say(f"> Answer: option {script.mcq_choice}")
        command = AnswerCommand(
            question_index=view.prompt.index, answer=MCAnswer(selected_index=script.mcq_choice)
        )
    else:
        say(f"> Answer: {script.short_answer}")
        command = AnswerCommand(
            question_index=view.prompt.index, answer=ShortAnswer(text=script.short_answer)
        )
    await _drive(rt, learner_id, session_id, command, say, out)


async def run_demo(settings: Settings, model: TutorModel, script: DemoScript, out: TextIO) -> None:
    def say(text: str = "") -> None:
        print(text, file=out)

    async with open_runtime(settings, model) as rt:
        learner = await rt.learners.get_by_username(script.username)
        if learner is None:
            learner = await rt.learners.create(script.username, hash_password(script.password))
        profile = await rt.profiles.get(learner.id)
        if profile is None:
            say(f"Drafting a syllabus for {script.subject}…")
            syllabus = await model.draft_syllabus(script.subject, script.goals)
            profile = await rt.profiles.create(
                learner.id, script.subject, script.goals, [(t.title, t.summary) for t in syllabus.topics]
            )
        say("Syllabus: " + ", ".join(t.title for t in profile.topics))

        session, resumed = await rt.tutor.start_or_resume(learner.id)
        say(f"\n=== Part 1: {'resuming' if resumed else 'starting'} session {session.id[:8]} ===")
        view = await rt.tutor.view(learner.id, session.id)
        if view.needs_start:
            await _drive(rt, learner.id, session.id, StartCommand(), say, out)
        await _answer_current(rt, learner.id, session.id, script, say, out)

    say("\n=== Simulated restart: every connection closed, reopening from disk ===")

    async with open_runtime(settings, model) as rt:
        view = await rt.tutor.view(learner.id, session.id)
        if isinstance(view.prompt, QuestionEvent):
            graded = len(view.feedback)
            say(
                f"Resumed at question {view.prompt.index + 1} of {view.prompt.total} "
                f"with {graded} answer{'s' if graded != 1 else ''} already graded."
            )
        while isinstance(view.prompt, QuestionEvent):
            await _answer_current(rt, learner.id, session.id, script, say, out)
            view = await rt.tutor.view(learner.id, session.id)
        if isinstance(view.prompt, DecisionEvent):
            await _drive(rt, learner.id, session.id, DecisionCommand(action="finish"), say, out)

        say("\n=== Progress ===")
        for topic in await rt.progress.list_topics(learner.id):
            if topic.attempts == 0:
                say(f"- {topic.title}: not started")
                continue
            attempts = f"{topic.attempts} attempt{'s' if topic.attempts != 1 else ''}"
            score = round((topic.last_score or 0) * 100)
            say(f"- {topic.title}: {attempts}, last score {score}%, next review {topic.due_at}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a scripted study session that survives a restart.")
    parser.add_argument("--fake", action="store_true", help="use the bundled sample course instead of Ollama")
    parser.add_argument(
        "--data-dir", type=Path, help="where to keep the demo databases (default: a new temp dir)"
    )
    parser.add_argument("--verbose", action="store_true", help="log metrics lines to stderr")
    args = parser.parse_args(argv)

    configure_logging("INFO" if args.verbose else "WARNING")
    data_dir: Path = args.data_dir or Path(tempfile.mkdtemp(prefix="study-tutor-demo-"))
    settings = Settings(
        jwt_secret=SecretStr("demo-only-secret-not-used-for-http-0000"),
        database_path=str(data_dir / "tutor.db"),
        checkpoint_path=str(data_dir / "checkpoints.db"),
        chroma_path=str(data_dir / "chroma"),
    )
    try:
        script = DemoScript.from_json(SAMPLE_DATA / "demo_profile.json")
        model: TutorModel = (
            FakeTutorModel(FakeCourse.from_json(SAMPLE_DATA / "demo_course.json"))
            if args.fake
            else OllamaTutorModel(settings)
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ) as exc:  # ValidationError and JSONDecodeError are ValueErrors
        print(
            f"Error: could not load the demo sample data in {SAMPLE_DATA}: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    try:
        asyncio.run(run_demo(settings, model, script, sys.stdout))
    except AppError as exc:
        print(f"\nError: {exc.detail}", file=sys.stderr)
        return 1
    print(f"\nDemo data kept in {data_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
