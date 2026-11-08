from datetime import timedelta

from fastapi import APIRouter, Response
from starlette.concurrency import run_in_threadpool

from study_tutor.api.app_state import Services
from study_tutor.api.cookies import clear_session_cookie, set_session_cookie
from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import Credentials, LearnerOut, LoginIn
from study_tutor.auth.passwords import dummy_hash, hash_password, verify_password
from study_tutor.auth.tokens import create_access_token
from study_tutor.errors import AuthError

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_cookie(response: Response, learner_id: str, services: Services) -> None:
    settings = services.settings
    token = create_access_token(
        learner_id,
        settings.jwt_secret.get_secret_value(),
        timedelta(minutes=settings.jwt_ttl_minutes),
        services.clock(),
    )
    set_session_cookie(response, token, settings)


@router.post("/register", status_code=201, response_model=LearnerOut, operation_id="register")
async def register(body: Credentials, response: Response, services: ServicesDep) -> LearnerOut:
    password_hash = await run_in_threadpool(hash_password, body.password)
    learner = await services.learners.create(body.username, password_hash)
    _issue_cookie(response, learner.id, services)
    return LearnerOut(id=learner.id, username=learner.username, has_profile=False)


@router.post("/login", response_model=LearnerOut, operation_id="login")
async def login(body: LoginIn, response: Response, services: ServicesDep) -> LearnerOut:
    learner = await services.learners.get_by_username(body.username.strip())
    stored_hash = learner.password_hash if learner else await run_in_threadpool(dummy_hash)
    # Passwords over bcrypt's 72-byte limit can never match a stored hash.
    too_long = len(body.password.encode()) > 72
    valid = not too_long and await run_in_threadpool(verify_password, body.password, stored_hash)
    if learner is None or not valid:
        raise AuthError("Incorrect username or password.")
    _issue_cookie(response, learner.id, services)
    has_profile = await services.profiles.get(learner.id) is not None
    return LearnerOut(id=learner.id, username=learner.username, has_profile=has_profile)


@router.post("/logout", status_code=204, operation_id="logout")
async def logout(response: Response, services: ServicesDep) -> None:
    clear_session_cookie(response, services.settings)


@router.get("/me", response_model=LearnerOut, operation_id="getMe")
async def me(learner: CurrentLearner, services: ServicesDep) -> LearnerOut:
    has_profile = await services.profiles.get(learner.id) is not None
    return LearnerOut(id=learner.id, username=learner.username, has_profile=has_profile)
