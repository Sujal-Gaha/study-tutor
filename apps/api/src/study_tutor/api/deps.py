from typing import Annotated, cast

from fastapi import Depends, Request

from study_tutor.api.app_state import Services
from study_tutor.auth.tokens import decode_access_token
from study_tutor.db.learners import Learner
from study_tutor.errors import AuthError

SESSION_COOKIE = "tutor_session"


def get_services(request: Request) -> Services:
    return cast(Services, request.app.state.services)


ServicesDep = Annotated[Services, Depends(get_services)]


async def current_learner(request: Request, services: ServicesDep) -> Learner:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AuthError("Please log in to continue.")
    learner_id = decode_access_token(token, services.settings.jwt_secret.get_secret_value(), services.clock())
    learner = await services.learners.get(learner_id)
    if learner is None:
        raise AuthError("Please log in to continue.")
    return learner


CurrentLearner = Annotated[Learner, Depends(current_learner)]
