"""LangGraph nodes for one study session. Dependencies come from `Runtime[TutorContext]`."""

from dataclasses import dataclass

from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from study_tutor.clock import Clock
from study_tutor.db.profiles import Profile, ProfileRepo
from study_tutor.db.progress import ProgressRepo, QuestionScore, TopicProgress, TopicResult
from study_tutor.db.sessions import SessionRepo
from study_tutor.documents.store import MaterialStore
from study_tutor.errors import ConflictError, InvalidInputError, LLMOutputError, NotFoundError
from study_tutor.llm.protocol import TutorModel
from study_tutor.tutor.events import (
    DecisionEvent,
    FeedbackEvent,
    FinishReason,
    LessonDeltaEvent,
    QuestionEvent,
    SessionFinishedEvent,
    SourceRef,
    TopicCompleteEvent,
    TopicPublic,
    TopicStartedEvent,
)
from study_tutor.tutor.grading import difficulty_for, feedback_from_rubric, grade_mcq, topic_score
from study_tutor.tutor.recommend import recommend_next, status_from_progress
from study_tutor.tutor.schemas import (
    AnswerFeedback,
    Decision,
    LessonRequest,
    MCAnswer,
    MCQuestion,
    QuizRequest,
    ShortAnswer,
    SourceChunk,
    TopicContext,
    TopicReason,
    answer_adapter,
    question_adapter,
    to_public,
)
from study_tutor.tutor.state import NextTopic, TutorState

SOURCES_PER_TOPIC = 3


@dataclass(frozen=True)
class TutorContext:
    model: TutorModel
    profiles: ProfileRepo
    progress: ProgressRepo
    sessions: SessionRepo
    clock: Clock
    max_topics_per_session: int
    materials: MaterialStore | None = None


async def _choose_topic(
    ctx: TutorContext, learner_id: str, done: list[str], promised: NextTopic | None = None
) -> tuple[TopicProgress, TopicReason] | None:
    if len(done) >= ctx.max_topics_per_session:
        return None
    topics = await ctx.progress.list_topics(learner_id)
    if promised is not None and promised["topic_id"] not in done:
        # The decision prompt named this topic; keep the promise unless the syllabus changed.
        kept = next((t for t in topics if t.topic_id == promised["topic_id"]), None)
        if kept is not None:
            return kept, promised["reason"]
    recommendation = recommend_next(
        [status_from_progress(t) for t in topics], ctx.clock(), exclude=frozenset(done)
    )
    if recommendation is None:
        return None
    chosen = next(t for t in topics if t.topic_id == recommendation.topic_id)
    return chosen, recommendation.reason


def _finish_reason(ctx: TutorContext, done: list[str]) -> FinishReason:
    return "session_limit" if len(done) >= ctx.max_topics_per_session else "all_caught_up"


async def _profile(ctx: TutorContext, learner_id: str) -> Profile:
    profile = await ctx.profiles.get(learner_id)
    if profile is None:
        raise ConflictError("Create a study profile before starting a session.")
    return profile


async def pick_topic(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    done = state.get("topics_done", [])
    choice = await _choose_topic(ctx, state["learner_id"], done, state.get("next_topic"))
    if choice is None:
        return {"topic": None, "finished_reason": _finish_reason(ctx, done)}
    progress, reason = choice
    topic = TopicContext(
        topic_id=progress.topic_id,
        position=progress.position,
        title=progress.title,
        summary=progress.summary,
        reason=reason,
        difficulty=difficulty_for(progress.last_score),
        misconceptions=list(progress.misconceptions),
        is_review=progress.attempts > 0,
    )
    return {
        "topic": topic.model_dump(mode="json"),
        "sources": [],
        "lesson": "",
        "questions": [],
        "question_index": 0,
        "feedback": [],
        "pending_answer": None,
        "next_topic": None,
        "finish_requested": False,
    }


async def retrieve(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    if ctx.materials is None:
        return {"sources": []}
    topic = TopicContext.model_validate(state["topic"])
    sources = await ctx.materials.search(
        state["learner_id"], f"{topic.title}. {topic.summary}", k=SOURCES_PER_TOPIC
    )
    return {"sources": [source.model_dump(mode="json") for source in sources]}


async def teach(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    writer = get_stream_writer()
    profile = await _profile(ctx, state["learner_id"])
    topic = TopicContext.model_validate(state["topic"])
    sources = [SourceChunk.model_validate(s) for s in state.get("sources", [])]
    writer(
        TopicStartedEvent(
            topic=TopicPublic.from_context(topic),
            sources=[SourceRef.model_validate(s.model_dump()) for s in sources],
        ).model_dump(mode="json")
    )
    parts: list[str] = []
    request = LessonRequest(subject=profile.subject, goals=profile.goals, topic=topic, sources=sources)
    async for delta in ctx.model.stream_lesson(request):
        if delta:
            parts.append(delta)
            writer(LessonDeltaEvent(text=delta).model_dump(mode="json"))
    lesson = "".join(parts).strip()
    if not lesson:
        raise LLMOutputError("The tutor model returned an empty lesson. Please try again.")
    return {"lesson": lesson}


async def make_quiz(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    profile = await _profile(ctx, state["learner_id"])
    request = QuizRequest(
        subject=profile.subject,
        goals=profile.goals,
        topic=TopicContext.model_validate(state["topic"]),
        sources=[SourceChunk.model_validate(s) for s in state.get("sources", [])],
        lesson=state["lesson"],
    )
    draft = await ctx.model.draft_quiz(request)
    return {
        "questions": [q.model_dump(mode="json") for q in draft.questions()],
        "question_index": 0,
        "feedback": [],
    }


def ask(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    # No side effects before interrupt(): LangGraph re-runs this node from the top on resume.
    index = state["question_index"]
    questions = state["questions"]
    question = question_adapter.validate_python(questions[index])
    prompt = QuestionEvent(index=index, total=len(questions), question=to_public(question))
    raw = interrupt(prompt.model_dump(mode="json"))
    answer = answer_adapter.validate_python(raw)
    return {"pending_answer": answer.model_dump(mode="json")}


async def evaluate(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    writer = get_stream_writer()
    index = state["question_index"]
    question = question_adapter.validate_python(state["questions"][index])
    answer = answer_adapter.validate_python(state["pending_answer"])
    feedback: AnswerFeedback
    if isinstance(question, MCQuestion):
        if not isinstance(answer, MCAnswer):
            raise InvalidInputError("This question needs a multiple-choice answer.")
        feedback = grade_mcq(index, question, answer)
    else:
        if not isinstance(answer, ShortAnswer):
            raise InvalidInputError("This question needs a written answer.")
        grade = await ctx.model.grade_short_answer(question, answer.text)
        feedback = feedback_from_rubric(index, question, grade)
    writer(FeedbackEvent(feedback=feedback).model_dump(mode="json"))
    return {
        "feedback": [*state.get("feedback", []), feedback.model_dump(mode="json")],
        "question_index": index + 1,
        "pending_answer": None,
    }


async def record_progress(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    writer = get_stream_writer()
    learner_id = state["learner_id"]
    topic = TopicContext.model_validate(state["topic"])
    feedback = [AnswerFeedback.model_validate(f) for f in state.get("feedback", [])]
    misconceptions = tuple(f.misconception for f in feedback if f.misconception)
    result = TopicResult(
        session_id=state["session_id"],
        topic_id=topic.topic_id,
        scores=tuple(QuestionScore(f.question_index, f.kind, f.score) for f in feedback),
        misconceptions=misconceptions,
    )
    updated = await ctx.progress.record_topic_result(learner_id, result)
    if updated is None:  # already recorded before a crash and resume
        updated = await ctx.progress.get_topic(learner_id, topic.topic_id)
    if updated is None:
        raise NotFoundError("That topic no longer exists in your syllabus.")
    writer(
        TopicCompleteEvent(
            topic_id=topic.topic_id,
            title=topic.title,
            score=topic_score(feedback),
            mastered=updated.mastered,
            next_review_at=updated.due_at,
            misconceptions=list(misconceptions),
        ).model_dump(mode="json")
    )
    done = [*state.get("topics_done", []), topic.topic_id]
    choice = await _choose_topic(ctx, learner_id, done)
    if choice is None:
        return {
            "topics_done": [topic.topic_id],
            "next_topic": None,
            "finished_reason": _finish_reason(ctx, done),
        }
    progress, reason = choice
    next_topic: NextTopic = {"topic_id": progress.topic_id, "title": progress.title, "reason": reason}
    return {"topics_done": [topic.topic_id], "next_topic": next_topic}


def decide(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    # No side effects before interrupt(): LangGraph re-runs this node from the top on resume.
    topic = state["topic"] or {}
    next_topic = state["next_topic"]
    if next_topic is None:
        raise ConflictError("There is no next topic to decide on.")
    prompt = DecisionEvent(
        completed_topic=str(topic.get("title", "")),
        next_topic=next_topic["title"],
        next_reason=next_topic["reason"],
    )
    decision = Decision.model_validate(interrupt(prompt.model_dump(mode="json")))
    return {"finish_requested": decision.action == "finish"}


async def finish(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    reason: FinishReason = (
        "learner_finished"
        if state.get("finish_requested")
        else state.get("finished_reason") or "all_caught_up"
    )
    await ctx.sessions.mark_finished(state["learner_id"], state["session_id"])
    get_stream_writer()(SessionFinishedEvent(reason=reason).model_dump(mode="json"))
    return {"finished_reason": reason}
