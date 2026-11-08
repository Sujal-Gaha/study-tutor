from fastapi import APIRouter, Response
from starlette.concurrency import run_in_threadpool

from study_tutor.api.cookies import clear_session_cookie
from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import DeleteAccountIn
from study_tutor.auth.passwords import verify_password
from study_tutor.errors import InvalidInputError

router = APIRouter(prefix="/api/account", tags=["account"])


@router.delete("", status_code=204, operation_id="deleteAccount")
async def delete_account(
    body: DeleteAccountIn, response: Response, learner: CurrentLearner, services: ServicesDep
) -> None:
    if not await run_in_threadpool(verify_password, body.password, learner.password_hash):
        raise InvalidInputError("Password is incorrect.")
    async with services.tutor.exclusive(learner.id):
        await services.tutor.delete_threads(learner.id)
        await services.materials.delete_learner(learner.id)
        await services.learners.delete(learner.id)
    clear_session_cookie(response, services.settings)
