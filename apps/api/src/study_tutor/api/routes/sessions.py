from collections.abc import AsyncIterable
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Body, Depends
from fastapi.sse import EventSourceResponse

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import SessionStartOut
from study_tutor.tutor.events import TutorEvent
from study_tutor.tutor.schemas import AdvanceCommand
from study_tutor.tutor.service import AdvanceStream, SessionView

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=SessionStartOut, operation_id="startSession")
async def start_session(learner: CurrentLearner, services: ServicesDep) -> SessionStartOut:
    session, resumed = await services.tutor.start_or_resume(learner.id)
    return SessionStartOut(session_id=session.id, resumed=resumed)


@router.get("/{session_id}", response_model=SessionView, operation_id="getSession")
async def get_session(session_id: str, learner: CurrentLearner, services: ServicesDep) -> SessionView:
    return await services.tutor.view(learner.id, session_id)


async def prepare_advance(
    session_id: str,
    command: Annotated[AdvanceCommand, Body()],
    learner: CurrentLearner,
    services: ServicesDep,
) -> AdvanceStream:
    """Runs as a dependency so validation and conflicts become JSON errors before streaming starts."""
    return await services.tutor.advance(learner.id, session_id, command)


@router.post("/{session_id}/advance", response_class=EventSourceResponse, operation_id="advanceSession")
async def advance_session(
    events: Annotated[AdvanceStream, Depends(prepare_advance)],
) -> AsyncIterable[TutorEvent]:
    # aclosing() runs the service's finally (which releases the session lock) promptly on disconnect.
    async with aclosing(events) as stream:
        async for event in stream:
            yield event
