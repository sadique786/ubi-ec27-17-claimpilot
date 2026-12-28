"""FastAPI application factory: the backend's single entry point.

Run: uv run uvicorn backend.app.main:create_app --factory --host 0.0.0.0 --port 8000

Start-up order: settings validated → engine created → database role verified → runs of the
agent that a restart cut off are ended. If any step fails, the process exits before
accepting requests.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from backend.app import errors
from backend.app.api import (
    agent_runs,
    auth,
    chat,
    claims,
    customer,
    dashboard,
    health,
    photos,
    policies,
    recommendations,
    repairers,
)
from backend.app.db.session import create_db_engine, verify_runtime_role
from backend.app.logs import configure_logging
from backend.app.services.agent_runs import AgentWorker, fail_interrupted_runs
from backend.app.settings import Settings

API_PREFIX = "/api/v1"
# Everything else needs a token.
PUBLIC_PATHS = {
    "/health",
    f"{API_PREFIX}/auth/token",
    f"{API_PREFIX}/customer/claim-status",  # ADR-014
}


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    fail_interrupted_runs(app.state.session_factory)
    yield


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine = engine or create_db_engine(settings.database_url)
    verify_runtime_role(engine)

    app = FastAPI(title="ClaimPilot API", version="0.1.0", lifespan=_lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.agent_worker = AgentWorker(engine, settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", errors.REQUEST_ID_HEADER],
        expose_headers=[errors.REQUEST_ID_HEADER],
    )
    errors.install(app)

    api = APIRouter(prefix=API_PREFIX, responses=errors.error_responses(500, 503))
    api.include_router(auth.public_router)
    api.include_router(auth.protected_router)
    api.include_router(customer.public_router)
    api.include_router(claims.router)
    api.include_router(photos.router)
    api.include_router(repairers.router)
    api.include_router(agent_runs.router)
    api.include_router(policies.router)
    api.include_router(dashboard.router)
    api.include_router(chat.router)
    api.include_router(recommendations.router)
    app.include_router(health.router)
    app.include_router(api)
    return app
