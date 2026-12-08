"""One error shape for the whole API: ``{"error": {"code": ..., "message": ...}}``."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.responses import Response

from codemusic.api.telemetry import BrowserRenderInProgress, RenderCapacityExceeded
from codemusic.api.track_input import UnsupportedMediaType
from codemusic.core import CodemusicError
from codemusic.core.ast_parse import GrammarUnavailable
from codemusic.core.source import SourceTooLarge


def error_response(
    status: int, code: str, message: str, *, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}},
        headers={"Cache-Control": "no-store", **(headers or {})},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(CodemusicError)
    async def core_error(request: Request, exc: CodemusicError) -> JSONResponse:
        status = {SourceTooLarge: 413, GrammarUnavailable: 503}.get(type(exc), 400)
        return error_response(status, exc.code, exc.message)

    @app.exception_handler(UnsupportedMediaType)
    async def unsupported_media(request: Request, exc: UnsupportedMediaType) -> JSONResponse:
        return error_response(415, exc.code, str(exc))

    @app.exception_handler(RenderCapacityExceeded)
    async def render_capacity(request: Request, exc: RenderCapacityExceeded) -> JSONResponse:
        return error_response(
            429,
            "render_capacity_exceeded",
            "All render slots are busy. Try again shortly.",
            headers={"Retry-After": "1"},
        )

    @app.exception_handler(BrowserRenderInProgress)
    async def browser_busy(request: Request, exc: BrowserRenderInProgress) -> JSONResponse:
        return error_response(
            429,
            "browser_render_in_progress",
            "A track is already generating in this browser. Try again when it finishes.",
            headers={"Retry-After": "1"},
        )

    @app.exception_handler(ClientDisconnect)
    async def input_disconnected(request: Request, exc: ClientDisconnect) -> Response:
        return Response(status_code=499)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "invalid_request", "The request is not valid.")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        return error_response(exc.status_code, code, str(exc.detail))
