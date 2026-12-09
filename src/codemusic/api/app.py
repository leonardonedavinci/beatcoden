"""Builds the FastAPI application. New routes are wired in ``create_app``."""

from pathlib import Path

from fastapi import FastAPI

from codemusic import __version__
from codemusic.api.assets import AssetVersions, VersionedStaticFiles
from codemusic.api.errors import register_error_handlers
from codemusic.api.generations import GenerationCounter
from codemusic.api.page import page_router
from codemusic.api.presence import Presence
from codemusic.api.presence import router as presence_router
from codemusic.api.tracks import router as tracks_router

STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="beatcoden", version=__version__)
    app.state.presence = Presence()
    app.state.generations = GenerationCounter.from_environment()
    register_error_handlers(app)

    # HEAD too: uptime monitors (UptimeRobot) check with HEAD by default.
    @app.api_route("/healthz", methods=["GET", "HEAD"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(tracks_router)
    app.include_router(presence_router)
    versions = AssetVersions(STATIC_DIR)
    app.include_router(page_router(STATIC_DIR, versions))

    # Mounted last: a mount at "/" would shadow any route registered after it.
    static = VersionedStaticFiles(versions=versions, directory=STATIC_DIR, html=True)
    app.mount("/", static, name="web")
    return app


app = create_app()
