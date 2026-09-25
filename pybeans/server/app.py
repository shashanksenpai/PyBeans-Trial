"""
FastAPI application factory for the Phase 9 browser backend.

`create_app()` builds a fresh app + fresh ProjectSession every call
(rather than a module-level singleton) so tests can spin up an
isolated instance each time via fastapi.testclient.TestClient -- see
tests/test_server_*.py.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ..core.app_database import AppDatabase
from ..core.project import ProjectError
from ..design.model import DesignError
from .routes import assets, filesystem, pages, projects, undo, widgets
from .session import ProjectSession, SessionError

# frontend/dist -- sibling to pybeans/, built once via `npm run build`
# (Phase 9 Unit 2+). Not present yet in Unit 1; mounting is skipped
# gracefully until it exists, same "degrade gracefully, never crash
# startup over an optional asset" convention as ui/app_icon.py.
_FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


def create_app(app_db: AppDatabase | None = None) -> FastAPI:
    """`app_db` lets tests (and any other embedder) inject an isolated
    AppDatabase instead of the real per-user one -- see
    ProjectSession.__init__'s docstring note for why that matters."""
    app = FastAPI(title="PyBeans Browser Design Canvas")
    app.state.session = ProjectSession(app_db=app_db)

    @app.exception_handler(SessionError)
    async def _session_error_handler(request: Request, exc: SessionError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(DesignError)
    async def _design_error_handler(request: Request, exc: DesignError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ProjectError)
    async def _project_error_handler(request: Request, exc: ProjectError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
    app.include_router(assets.router, prefix="/api/projects", tags=["assets"])
    app.include_router(pages.router, prefix="/api/pages", tags=["pages"])
    app.include_router(widgets.router, prefix="/api/widgets", tags=["widgets"])
    app.include_router(undo.router, prefix="/api/undo", tags=["undo"])
    app.include_router(filesystem.router, prefix="/api/filesystem", tags=["filesystem"])

    if _FRONTEND_DIST.is_dir():
        # Mounted last so it never shadows /api/* routes -- StaticFiles(html=True)
        # serves index.html for unmatched paths (SPA client-side routing).
        app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")

    return app
