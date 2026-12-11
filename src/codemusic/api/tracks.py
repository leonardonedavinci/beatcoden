"""HTTP adapter for stateless track generation, MIDI export, AST breakdown and telemetry."""

import logging
from threading import BoundedSemaphore, Event
from time import perf_counter
from typing import Annotated
from urllib.parse import unquote
from uuid import UUID

from anyio import create_task_group
from fastapi import APIRouter, Depends, Header, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse, Response

from codemusic.api.errors import error_response
from codemusic.api.presence import BROWSER_ID_HEADER
from codemusic.api.telemetry import snapshot_status, track_generation
from codemusic.api.track_input import UnsupportedMediaType, read_track_input
from codemusic.core import CodemusicError
from codemusic.core.analyze import analyze_text
from codemusic.core.compose import build_breakdown, compose_score
from codemusic.core.midi import render_midi
from codemusic.core.render import SAMPLE_RATE, RenderCancelled, render_wav
from codemusic.core.source import SourceInput

router = APIRouter()
_analysis_slots = BoundedSemaphore(2)
logger = logging.getLogger("uvicorn.error").getChild(__name__)


def _render_track(
    source: SourceInput,
    stop: Event,
    language_hint: str | None = None,
    filename: str | None = None,
    repeat: bool = False,
    stems: bool = False,
) -> bytes:
    if stop.is_set():
        raise RenderCancelled
    analysis = analyze_text(source, language_hint=language_hint, filename=filename)
    if stop.is_set():
        raise RenderCancelled
    score = compose_score(analysis, repeat=repeat)
    if stop.is_set():
        raise RenderCancelled
    logger.info("track_render_started")
    if stems:
        return render_wav(score, stop.is_set, stems=True)
    return render_wav(score, stop.is_set)


def _analyze_breakdown(
    source: SourceInput,
    language_hint: str | None = None,
    filename: str | None = None,
    repeat: bool = False,
) -> dict:
    analysis = analyze_text(source, language_hint=language_hint, filename=filename)
    score = compose_score(analysis, repeat=repeat)
    return build_breakdown(analysis, score, sample_rate=SAMPLE_RATE)


def _render_midi_bytes(
    source: SourceInput,
    language_hint: str | None = None,
    filename: str | None = None,
    repeat: bool = False,
) -> bytes:
    analysis = analyze_text(source, language_hint=language_hint, filename=filename)
    score = compose_score(analysis, repeat=repeat)
    return render_midi(score)


async def _render_request(
    request: Request,
    source: SourceInput,
    language_hint: str | None = None,
    filename: str | None = None,
    repeat: bool = False,
    stems: bool = False,
) -> bytes | None:
    stop = Event()
    disconnected_at: float | None = None
    wav: bytes | None = None
    failure: Exception | None = None

    async def watch_disconnect() -> None:
        nonlocal disconnected_at
        try:
            while (await request.receive())["type"] != "http.disconnect":
                pass
            disconnected_at = perf_counter()
        finally:
            stop.set()

    async with create_task_group() as tasks:
        tasks.start_soon(watch_disconnect)
        try:
            wav = await run_in_threadpool(
                _render_track, source, stop, language_hint, filename, repeat, stems
            )
        except Exception as error:
            failure = error
        finally:
            tasks.cancel_scope.cancel()

    if disconnected_at is not None:
        stop_ms = (perf_counter() - disconnected_at) * 1000
        logger.info("track_render_cancelled stop_ms=%.3f", stop_ms)
        return None
    if failure is not None:
        raise failure
    return wav


async def _read_source(request: Request) -> SourceInput:
    try:
        return await read_track_input(request.stream(), request.headers.get("content-type"))
    except (CodemusicError, UnsupportedMediaType) as error:
        logger.info("track_input_rejected code=%s", error.code)
        raise
    except ClientDisconnect:
        logger.info("track_input_disconnected")
        raise


SubmittedSource = Annotated[SourceInput, Depends(_read_source)]
SourceFilename = Annotated[str | None, Header(alias="X-Source-Filename")]
BrowserId = Annotated[UUID | None, Header(alias=BROWSER_ID_HEADER)]


@router.get("/api/v1/status", operation_id="getServerStatus", response_class=JSONResponse)
async def get_server_status(request: Request) -> Response:
    payload = snapshot_status()
    payload["sample_rate"] = SAMPLE_RATE
    payload["generated_tracks"] = request.app.state.generations.total
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


@router.post("/api/v1/tracks", operation_id="generateTrack", response_class=Response)
async def generate_track(
    request: Request,
    source: SubmittedSource,
    lang: str | None = None,
    filename: SourceFilename = None,
    repeat: bool = False,
    browser_id: BrowserId = None,
    stems: bool = False,
) -> Response:
    started = perf_counter()
    with track_generation(browser_id):
        try:
            wav = await _render_request(
                request,
                source,
                language_hint=lang,
                filename=unquote(filename) if filename else None,
                repeat=repeat,
                stems=stems,
            )
        except CodemusicError:
            raise
        except Exception:
            logger.info("track_render_failed elapsed_ms=%.3f", (perf_counter() - started) * 1000)
            return error_response(500, "generation_failed", "Could not generate the track.")

    if wav is None:
        return Response(status_code=499)
    if not stems:
        request.app.state.generations.increment()
    logger.info("track_render_completed elapsed_ms=%.3f", (perf_counter() - started) * 1000)
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/api/v1/analyze", operation_id="analyzeTrack", response_class=JSONResponse)
async def analyze_track(
    source: SubmittedSource,
    lang: str | None = None,
    filename: SourceFilename = None,
    repeat: bool = False,
) -> Response:
    if not _analysis_slots.acquire(blocking=False):
        return error_response(
            429, "analysis_capacity_exceeded", "All analysis slots are busy. Try again shortly.",
            headers={"Retry-After": "1"},
        )
    try:
        breakdown = await run_in_threadpool(
            _analyze_breakdown, source, lang, unquote(filename) if filename else None, repeat
        )
    except CodemusicError:
        raise
    except Exception:
        return error_response(500, "analysis_failed", "Could not analyze the code.")
    finally:
        _analysis_slots.release()
    return JSONResponse(breakdown, headers={"Cache-Control": "no-store"})


@router.post("/api/v1/midi", operation_id="generateMidi", response_class=Response)
async def generate_midi(
    source: SubmittedSource,
    lang: str | None = None,
    filename: SourceFilename = None,
    repeat: bool = False,
    browser_id: BrowserId = None,
) -> Response:
    with track_generation(browser_id):
        try:
            midi_bytes = await run_in_threadpool(
                _render_midi_bytes, source, lang, unquote(filename) if filename else None, repeat
            )
        except CodemusicError:
            raise
        except Exception:
            return error_response(500, "midi_failed", "Could not generate MIDI.")
    return Response(midi_bytes, media_type="audio/midi", headers={"Cache-Control": "no-store"})
