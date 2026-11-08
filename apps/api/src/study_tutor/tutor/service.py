import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any, Literal, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command, StreamPart

from study_tutor.db.sessions import StudySession
from study_tutor.errors import AppError, ConflictError, InvalidInputError, NotFoundError
from study_tutor.metrics import track
from study_tutor.tutor.events import (
    DecisionEvent,
    ErrorEvent,
    FinishReason,
    PromptEvent,
    PromptEventModel,
    QuestionEvent,
    SourceRef,
    TopicPublic,
    TutorEventModel,
    prompt_adapter,
    tutor_event_adapter,
)
from study_tutor.tutor.graph import RECURSION_LIMIT, TutorGraph, thread_id
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.schemas import (
    AnswerCommand,
    AnswerFeedback,
    Decision,
    DecisionCommand,
    OutputModel,
    StartCommand,
    TopicContext,
)
from study_tutor.tutor.state import TutorState

logger = logging.getLogger(__name__)

GraphInput = TutorState | Command[Any] | None


class SessionView(OutputModel):
    session_id: str
    status: Literal["active", "finished"]
    topic: TopicPublic | None
    sources: list[SourceRef]
    lesson: str
    feedback: list[AnswerFeedback]
    prompt: PromptEvent | None
    needs_start: bool
    finished_reason: FinishReason | None


def _to_event(part: StreamPart[Any, Any]) -> TutorEventModel | None:
    if part["type"] == "custom":
        return tutor_event_adapter.validate_python(part["data"])
    if part["type"] == "updates":
        interrupts = part["data"].get("__interrupt__")
        if interrupts:
            return prompt_adapter.validate_python(interrupts[0].value)
    return None


class AdvanceStream:
    """Event stream of one advance() call. It owns the session lock until it finishes or is closed.

    An async generator that was never started does not run its `finally` on aclose() or garbage
    collection, so this wrapper releases the lock itself in that case.
    """

    def __init__(self, events: AsyncGenerator[TutorEventModel], release: Callable[[], None]) -> None:
        self._events = events
        self._release = release
        self._started = False

    def __aiter__(self) -> "AdvanceStream":
        return self

    async def __anext__(self) -> TutorEventModel:
        self._started = True
        return await self._events.__anext__()

    async def aclose(self) -> None:
        if not self._started:
            self._release()
        await self._events.aclose()

    def __del__(self) -> None:
        if not self._started:
            self._release()


class TutorService:
    def __init__(
        self, *, graph: TutorGraph, context: TutorContext, checkpointer: BaseCheckpointSaver[str]
    ) -> None:
        self._graph = graph
        self._context = context
        self._checkpointer = checkpointer
        self._locks: dict[str, asyncio.Lock] = {}
        self._running: dict[str, int] = {}  # learner id -> advances holding a session lock
        self._resetting: set[str] = set()

    @staticmethod
    def _config(learner_id: str, session_id: str) -> RunnableConfig:
        return {
            "configurable": {"thread_id": thread_id(learner_id, session_id)},
            "recursion_limit": RECURSION_LIMIT,
        }

    async def _owned(self, learner_id: str, session_id: str) -> StudySession:
        session = await self._context.sessions.get(learner_id, session_id)
        if session is None:
            raise NotFoundError("Study session not found.")
        return session

    async def start_or_resume(self, learner_id: str) -> tuple[StudySession, bool]:
        self._ensure_not_resetting(learner_id)
        if await self._context.profiles.get(learner_id) is None:
            raise ConflictError("Create a study profile before starting a session.")
        # One repo transaction, so concurrent calls cannot each see "no active session" and create one.
        session, created = await self._context.sessions.get_or_create_active(learner_id)
        return session, not created

    async def _pending(self, config: RunnableConfig) -> tuple[dict[str, Any], PromptEventModel | None]:
        snapshot = await self._graph.aget_state(config)
        prompt = prompt_adapter.validate_python(snapshot.interrupts[0].value) if snapshot.interrupts else None
        return dict(snapshot.values or {}), prompt

    async def view(self, learner_id: str, session_id: str) -> SessionView:
        session = await self._owned(learner_id, session_id)
        values, prompt = await self._pending(self._config(learner_id, session_id))
        topic = values.get("topic")
        return SessionView(
            session_id=session.id,
            status=session.status,
            topic=TopicPublic.from_context(TopicContext.model_validate(topic)) if topic else None,
            sources=[SourceRef.model_validate(s) for s in values.get("sources", [])],
            lesson=values.get("lesson", ""),
            feedback=[AnswerFeedback.model_validate(f) for f in values.get("feedback", [])],
            prompt=prompt,
            needs_start=session.status == "active" and prompt is None,
            finished_reason=cast(FinishReason | None, values.get("finished_reason"))
            if session.status == "finished"
            else None,
        )

    async def _graph_input(
        self,
        learner_id: str,
        session_id: str,
        config: RunnableConfig,
        command: StartCommand | AnswerCommand | DecisionCommand,
    ) -> GraphInput:
        values, prompt = await self._pending(config)
        if isinstance(command, StartCommand):
            if prompt is not None:
                raise ConflictError("This session is waiting for your response. Reload to see it.")
            if not values:
                return {"learner_id": learner_id, "session_id": session_id, "topics_done": []}
            return None  # resume a run that stopped on an error or was cut off mid-stream
        if isinstance(command, AnswerCommand):
            if not isinstance(prompt, QuestionEvent):
                raise ConflictError("This session is not waiting for an answer right now.")
            if command.question_index != prompt.index:
                raise ConflictError("That answer is for a different question. Reload to see the current one.")
            if prompt.question.kind != command.answer.kind:
                raise InvalidInputError("That answer does not match the question type.")
            return Command(resume=command.answer.model_dump(mode="json"))
        if not isinstance(prompt, DecisionEvent):
            raise ConflictError("This session is not waiting for a decision right now.")
        return Command(resume=Decision(action=command.action).model_dump())

    async def advance(
        self,
        learner_id: str,
        session_id: str,
        command: StartCommand | AnswerCommand | DecisionCommand,
    ) -> AdvanceStream:
        session = await self._owned(learner_id, session_id)
        # Everything from here to the registration below is synchronous, so a reset cannot slip in
        # between the checks and the moment this request counts as running.
        self._ensure_not_resetting(learner_id)
        lock = self._locks.setdefault(session_id, asyncio.Lock())
        if lock.locked():
            raise ConflictError("This session is already working on a request. Wait for it to finish.")
        await lock.acquire()  # uncontended, so this cannot suspend between the check and the acquire
        self._running[learner_id] = self._running.get(learner_id, 0) + 1
        released = False

        def release() -> None:
            nonlocal released
            if released:
                return
            released = True
            lock.release()
            # advance() checks and acquires without awaiting, so nobody can be holding this lock now.
            if self._locks.get(session_id) is lock:
                del self._locks[session_id]
            self._running[learner_id] -= 1
            if not self._running[learner_id]:
                del self._running[learner_id]

        try:
            if session.status == "finished":
                raise ConflictError("This session has finished. Start a new one from your dashboard.")
            config = self._config(learner_id, session_id)
            graph_input = await self._graph_input(learner_id, session_id, config, command)
        except BaseException:
            release()
            raise
        events = self._run(release, graph_input, config, learner_id, session_id, command.kind)
        return AdvanceStream(events, release)

    async def _run(
        self,
        release: Callable[[], None],
        graph_input: GraphInput,
        config: RunnableConfig,
        learner_id: str,
        session_id: str,
        kind: str,
    ) -> AsyncGenerator[TutorEventModel]:
        try:
            async with track(
                "advance", learner_id=learner_id, session_id=session_id, command=kind
            ) as metrics:
                try:
                    async for part in self._graph.astream(
                        graph_input,
                        config,
                        context=self._context,
                        stream_mode=["custom", "updates"],
                        version="v2",
                    ):
                        event = _to_event(part)
                        if event is not None:
                            yield event
                except AppError as exc:
                    metrics.outcome = exc.code
                    yield ErrorEvent(code=exc.code, detail=exc.detail)
                except Exception as exc:
                    metrics.outcome = "internal_error"
                    logger.error("Tutor graph failed with %s (session %s)", type(exc).__name__, session_id)
                    yield ErrorEvent(code="internal_error", detail="Something went wrong. Please try again.")
        finally:
            release()

    def _ensure_not_resetting(self, learner_id: str) -> None:
        if learner_id in self._resetting:
            raise ConflictError("Your study data is being reset. Try again in a moment.")

    @asynccontextmanager
    async def exclusive(self, learner_id: str) -> AsyncIterator[None]:
        """Excludes this learner's advances while their data is reset or deleted.

        Refuses (409) while any of their sessions is working: a run in flight would otherwise
        re-record progress, and leave checkpoints behind, after the data was removed.
        """
        if self._running.get(learner_id):
            raise ConflictError("A study request is still running. Wait for it to finish, then try again.")
        self._ensure_not_resetting(learner_id)
        self._resetting.add(learner_id)
        try:
            yield
        finally:
            self._resetting.discard(learner_id)

    async def delete_threads(self, learner_id: str) -> None:
        """Removes every checkpoint of the learner by thread prefix, whether or not a session row survives."""
        saver = self._checkpointer
        if not isinstance(saver, AsyncSqliteSaver):
            for session_id in await self._context.sessions.list_ids(learner_id):
                await saver.adelete_thread(thread_id(learner_id, session_id))
            return
        prefix = thread_id(learner_id, "")
        async with saver.lock:
            tables = await (
                await saver.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).fetchall()
            for (name,) in tables:
                columns = await (await saver.conn.execute(f'PRAGMA table_info("{name}")')).fetchall()
                if any(column[1] == "thread_id" for column in columns):
                    await saver.conn.execute(
                        f'DELETE FROM "{name}" WHERE substr(thread_id, 1, ?) = ?', (len(prefix), prefix)
                    )
            await saver.conn.commit()
