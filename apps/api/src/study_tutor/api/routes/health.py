from fastapi import APIRouter
from pydantic import BaseModel

from study_tutor.api.deps import ServicesDep

router = APIRouter(prefix="/api", tags=["health"])


class HealthResponse(BaseModel):
    status: str
    model: str


@router.get("/health", response_model=HealthResponse, operation_id="getHealth")
async def health(services: ServicesDep) -> HealthResponse:
    return HealthResponse(status="ok", model=services.settings.ollama_model)
