"""FastAPI application factory for the spechatch incubator server."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlmodel import Session

from spechatch.incubator.database import get_db_engine, run_migrations
from spechatch.incubator.dependencies import bootstrap_superuser
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.routes_auth import router as auth_router
from spechatch.incubator.routes_board import router as board_router
from spechatch.incubator.routes_coordination import router as coordination_router
from spechatch.incubator.routes_ledger import router as ledger_router
from spechatch.incubator.routes_links import router as links_router
from spechatch.incubator.routes_orgs import router as orgs_router
from spechatch.settings import get_settings


def _startup_bootstrap() -> None:
    settings = get_settings()
    run_migrations("head", database_url=settings.effective_database_url)
    if settings.admin_username and settings.admin_password:
        engine = get_db_engine(settings.effective_database_url)
        with Session(engine) as session:
            bootstrap_superuser(
                session,
                username=settings.admin_username,
                password=settings.admin_password,
                bootstrap_api_key=settings.bootstrap_api_key,
            )


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_event_bus().reopen()
    _startup_bootstrap()
    try:
        yield
    finally:
        get_event_bus().close_all()


def create_app(*, run_startup: bool = True) -> FastAPI:
    """Create and configure the FastAPI incubator application."""
    app = FastAPI(
        title="spechatch Incubator API",
        version="0.5.1",
        lifespan=_lifespan if run_startup else None,
    )
    app.include_router(auth_router)
    app.include_router(board_router)
    app.include_router(ledger_router)
    app.include_router(links_router)
    app.include_router(coordination_router)
    app.include_router(orgs_router)
    return app
