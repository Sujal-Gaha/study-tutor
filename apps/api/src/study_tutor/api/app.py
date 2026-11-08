import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from langchain_ollama import OllamaEmbeddings
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from study_tutor.api.app_state import Services
from study_tutor.api.errors import ERROR_RESPONSES, register_error_handlers
from study_tutor.api.routes import account, auth, documents, health, profile, progress, sessions
from study_tutor.api.upload_limit import UploadLimitMiddleware
from study_tutor.clock import Clock, utc_now
from study_tutor.config import Settings, get_settings
from study_tutor.db.database import Database
from study_tutor.db.documents import DocumentRepo
from study_tutor.db.learners import LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.documents.store import ChromaMaterialStore, MaterialStore
from study_tutor.llm.ollama import OllamaTutorModel
from study_tutor.llm.protocol import TutorModel
from study_tutor.logging_setup import configure_logging
from study_tutor.tutor.graph import compile_tutor_graph
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.service import TutorService

http_logger = logging.getLogger("study_tutor.http")

ROUTERS = [
    health.router,
    auth.router,
    profile.router,
    progress.router,
    sessions.router,
    account.router,
    documents.router,
]


def create_app(
    settings: Settings | None = None,
    *,
    model: TutorModel | None = None,
    clock: Clock = utc_now,
    materials: MaterialStore | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        async with AsyncExitStack() as stack:
            db = await Database.open(settings.database_path)
            stack.push_async_callback(db.close)
            Path(settings.checkpoint_path).parent.mkdir(parents=True, exist_ok=True)
            saver = await stack.enter_async_context(
                AsyncSqliteSaver.from_conn_string(settings.checkpoint_path)
            )
            await saver.setup()  # adelete_thread() fails with "no such table" until the tables exist
            tutor_model = model or OllamaTutorModel(settings)
            material_store = materials or ChromaMaterialStore(
                settings.chroma_path,
                OllamaEmbeddings(
                    model=settings.embedding_model,
                    base_url=settings.ollama_base_url,
                    client_kwargs={"timeout": settings.embedding_timeout_seconds},
                ),
                embedding_model=settings.embedding_model,
                max_distance=settings.retrieval_max_distance,
            )
            profiles = ProfileRepo(db, clock)
            progress = ProgressRepo(db, clock)
            sessions = SessionRepo(db, clock)
            context = TutorContext(
                model=tutor_model,
                profiles=profiles,
                progress=progress,
                sessions=sessions,
                clock=clock,
                max_topics_per_session=settings.max_topics_per_session,
                materials=material_store,
            )
            app.state.services = Services(
                settings=settings,
                clock=clock,
                learners=LearnerRepo(db, clock),
                profiles=profiles,
                progress=progress,
                sessions=sessions,
                documents=DocumentRepo(db, clock),
                materials=material_store,
                model=tutor_model,
                tutor=TutorService(graph=compile_tutor_graph(saver), context=context, checkpointer=saver),
            )
            yield

    app = FastAPI(title="Study Tutor API", version="0.1.0", lifespan=lifespan)
    register_error_handlers(app)
    # Added first so it is innermost: refusals still pass through CORS and request logging.
    app.add_middleware(UploadLimitMiddleware, max_upload_mb=settings.max_upload_mb)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        started = time.perf_counter()

        def log(status: int) -> None:
            route = request.scope.get("route")
            http_logger.info(
                json.dumps(
                    {
                        "method": request.method,
                        "route": getattr(route, "path", "unmatched"),
                        "status": status,
                        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    }
                )
            )

        try:
            response = await call_next(request)
        except Exception:
            log(500)
            raise
        log(response.status_code)
        return response

    for router in ROUTERS:
        app.include_router(router, responses=ERROR_RESPONSES)
    return app
