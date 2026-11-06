from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from study_tutor.config import Settings, get_settings


class HealthResponse(BaseModel):
    status: str
    model: str


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Study Tutor API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthResponse, operation_id="getHealth")
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", model=settings.ollama_model)

    return app


def run() -> None:
    import uvicorn

    uvicorn.run("study_tutor.main:create_app", factory=True, host="127.0.0.1", port=8000, reload=True)
