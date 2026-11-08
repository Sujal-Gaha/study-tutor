from fastapi import APIRouter

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import ProfileIn, ProfileOut
from study_tutor.errors import ConflictError, NotFoundError
from study_tutor.metrics import track

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.put("", response_model=ProfileOut, operation_id="createProfile")
async def create_profile(body: ProfileIn, learner: CurrentLearner, services: ServicesDep) -> ProfileOut:
    if await services.profiles.get(learner.id) is not None:
        raise ConflictError("You already have a study profile. Start over from Settings to change subject.")
    async with track("draft_syllabus", learner_id=learner.id):
        syllabus = await services.model.draft_syllabus(body.subject, body.goals)
    profile = await services.profiles.create(
        learner.id, body.subject, body.goals, [(t.title, t.summary) for t in syllabus.topics]
    )
    return ProfileOut.from_profile(profile)


@router.get("", response_model=ProfileOut, operation_id="getProfile")
async def get_profile(learner: CurrentLearner, services: ServicesDep) -> ProfileOut:
    profile = await services.profiles.get(learner.id)
    if profile is None:
        raise NotFoundError("You have not created a study profile yet.")
    return ProfileOut.from_profile(profile)
