"""FastAPI entry point: `uvicorn app.main:app`.

Layers: routes -> controllers -> services -> models/database. See app/routes/__init__.py.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.exceptions import NotFoundError, register_exception_handlers
from app.core.logger import configure_logging
from app.database.session import check_db_connection
from app.routes import api_router

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Runs once when the server starts.
    check_db_connection()
    if not settings.google_cloud_project:
        logger.warning("GOOGLE_CLOUD_PROJECT is empty in server/.env: /api/chat cannot reach Gemini")
    yield


def _serve_client(app: FastAPI) -> None:
    """Production: serve the built React app (client/dist) from this same server and port.

    Paths that aren't /api/* fall through to index.html so client-side routing works.
    """
    dist = settings.client_dist
    if not dist.exists():
        return

    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise NotFoundError("Not Found")  # unknown API path: JSON 404, not the web page
        file = dist / full_path
        if full_path and file.is_file():
            return FileResponse(file)
        return FileResponse(dist / "index.html")


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    register_exception_handlers(app)
    # All backend routes live under /api so they never clash with frontend routes.
    app.include_router(api_router, prefix="/api")
    _serve_client(app)
    return app


app = create_app()
