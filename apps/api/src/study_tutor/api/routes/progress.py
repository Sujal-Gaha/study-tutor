from datetime import datetime
from typing import Literal

from fastapi import APIRouter

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import ProgressOut, RecommendationOut, TopicProgressOut
from study_tutor.clock import from_iso
from study_tutor.db.progress import TopicProgress
from study_tutor.errors import NotFoundError
from study_tutor.tutor.recommend import recommend_next, status_from_progress

router = APIRouter(prefix="/api/progress", tags=["progress"])


def _topic_out(topic: TopicProgress, now: datetime) -> TopicProgressOut:
    return TopicProgressOut(
        topic_id=topic.topic_id,
        position=topic.position,
        title=topic.title,
        summary=topic.summary,
        attempts=topic.attempts,
        last_score=topic.last_score,
        best_score=topic.best_score,
        mastered=topic.mastered,
        due_at=topic.due_at,
        last_studied_at=topic.last_studied_at,
        review_due=topic.attempts > 0 and topic.due_at is not None and from_iso(topic.due_at) <= now,
        misconceptions=list(topic.misconceptions),
    )


@router.get("", response_model=ProgressOut, operation_id="getProgress")
async def get_progress(learner: CurrentLearner, services: ServicesDep) -> ProgressOut:
    profile = await services.profiles.get(learner.id)
    if profile is None:
        raise NotFoundError("You have not created a study profile yet.")
    topics = await services.progress.list_topics(learner.id)
    now = services.clock()
    recommendation = recommend_next([status_from_progress(t) for t in topics], now)
    titles = {t.topic_id: t.title for t in topics}
    return ProgressOut(
        subject=profile.subject,
        topics=[_topic_out(t, now) for t in topics],
        recommendation=RecommendationOut(
            topic_id=recommendation.topic_id,
            title=titles[recommendation.topic_id],
            reason=recommendation.reason,
        )
        if recommendation
        else None,
        mastered_count=sum(t.mastered for t in topics),
        total_topics=len(topics),
    )


@router.delete("", status_code=204, operation_id="resetProgress")
async def reset_progress(
    learner: CurrentLearner, services: ServicesDep, scope: Literal["progress", "all"] = "progress"
) -> None:
    async with services.tutor.exclusive(learner.id):
        await services.tutor.delete_threads(learner.id)
        await services.sessions.delete_all(learner.id)
        await services.progress.reset(learner.id)
        if scope == "all":
            await services.profiles.delete(learner.id)
