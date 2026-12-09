import io
import wave
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from codemusic.api.app import create_app

PATH = "/api/v1/tracks"
PLAIN = {"Content-Type": "text/plain; charset=utf-8"}


@pytest.mark.parametrize(
    ("body", "headers", "status", "code"),
    [
        (b"", PLAIN, 400, "empty_input"),
        (" \u00a0".encode(), PLAIN, 400, "empty_input"),
        (b"\xff", PLAIN, 400, "invalid_utf8"),
        (b"a" * 100_001, PLAIN, 413, "input_too_many_bytes"),
        (b"a\n" * 2_001, PLAIN, 413, "input_too_many_lines"),
        (b"a" * 100_001 + b"\n" * 2_001, PLAIN, 413, "input_too_many_bytes_and_lines"),
        (b"a", {}, 415, "unsupported_media_type"),
    ],
    ids=["empty", "whitespace", "encoding", "bytes", "lines", "both", "media-type"],
)
def test_track_endpoint_rejects_invalid_requests_before_generation(body, headers, status, code):
    response = TestClient(create_app()).post(PATH, content=body, headers=headers)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


def test_public_endpoint_returns_complete_stable_wav_for_each_request():
    first_client = TestClient(create_app())
    second_client = TestClient(create_app())
    first = first_client.post(PATH, content=b"x = 1", headers=PLAIN)
    assert first.status_code == 200
    assert first.headers["content-type"] == "audio/wav"
    assert first.headers["cache-control"] == "no-store"
    with wave.open(io.BytesIO(first.content), "rb") as wav:
        assert 6 <= wav.getnframes() / wav.getframerate() <= 90
        assert wav.getnchannels() == 2
        assert len(wav.readframes(wav.getnframes())) == wav.getnframes() * 4
    different = second_client.post(PATH, content=b"x = 2", headers=PLAIN)
    assert different.status_code == 200
    assert different.content != first.content
    assert first_client.post(PATH, content=b"x = 1", headers=PLAIN).content == first.content
    assert first_client.get("/healthz").status_code == 200


def test_generation_failure_returns_safe_contract_error(monkeypatch):
    from codemusic.api import tracks

    def broken(*args):
        raise RuntimeError("internal information")

    monkeypatch.setattr(tracks, "render_wav", broken)
    response = TestClient(create_app()).post(PATH, content=b"test source", headers=PLAIN)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "generation_failed"
    assert "internal information" not in response.text
    assert "test source" not in response.text


def test_analyze_endpoint_returns_ast_breakdown_without_echoing_source():
    client = TestClient(create_app())
    source = b"def secret_fn(value):\n    if value > 0:\n        return value * 2\n    return 0\n"
    response = client.post(
        "/api/v1/analyze", content=source, headers={**PLAIN, "X-Source-Filename": "app.py"}
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["language"] == "python"
    assert body["parser"] == "tree-sitter"
    assert body["genre"] == "ChillSynth / Lo-Fi Beats"
    assert body["quality"]["score"] >= 80
    assert len(body["lines"]) == 4
    assert body["timeline"]
    assert "secret_fn" not in response.text


def test_analyze_endpoint_returns_a_stable_code_verdict():
    client = TestClient(create_app())
    source = b"def f(a, b, c):\n    x = a + b\n    y = x * c\n    z = y - a\n    return z\n"
    headers = {**PLAIN, "X-Source-Filename": "math.py"}
    first = client.post("/api/v1/analyze", content=source, headers=headers)
    assert first.status_code == 200
    verdict = first.json()["quality"]["verdict"]
    assert set(verdict) == {"code", "title", "line"}
    assert verdict["code"] == "cryptic_names"
    assert verdict["title"] and 0 < len(verdict["line"]) <= 90
    again = client.post("/api/v1/analyze", content=source, headers=headers)
    assert again.json()["quality"]["verdict"] == verdict

    prose = client.post("/api/v1/analyze", content=b"Just a note.\nNothing here.\n", headers=PLAIN)
    assert prose.json()["quality"]["applicable"] is False
    assert prose.json()["quality"]["verdict"]["code"] == "prose"


def test_status_and_midi_endpoints_report_live_telemetry_and_valid_smf():
    client = TestClient(create_app())
    status = client.get("/api/v1/status")
    assert status.status_code == 200
    s_body = status.json()
    assert s_body == {
        "active_generations": 0, "render_capacity": 2, "sample_rate": 44_100, "generated_tracks": 0,
    }

    midi = client.post(
        "/api/v1/midi", content=b"fn main() { let x = 1; }",
        headers={**PLAIN, "X-Source-Filename": "demo.rs"},
    )
    assert midi.status_code == 200
    assert midi.headers["content-type"] == "audio/midi"
    assert midi.content.startswith(b"MThd")


def test_encoded_filename_header_drives_detection_for_ambiguous_source():
    response = TestClient(create_app()).post(
        "/api/v1/analyze",
        content=b"x = 1",
        headers={**PLAIN, "X-Source-Filename": "%D0%BA%D0%BE%D0%B4%2Epy"},
    )
    assert response.status_code == 200
    assert response.json()["language"] == "python"


@pytest.mark.parametrize("endpoint", ["tracks", "midi", "analyze"])
def test_missing_grammar_uses_service_error_envelope(monkeypatch, endpoint):
    from tree_sitter_language_pack import CacheMissError

    from codemusic.core import ast_parse

    def missing_grammar(name):
        raise CacheMissError(name)

    monkeypatch.setattr(ast_parse, "get_language_cache_only", missing_grammar)
    ast_parse._cached_language.cache_clear()
    try:
        response = TestClient(create_app()).post(
            f"/api/v1/{endpoint}?lang=python", content=b"x = 1", headers=PLAIN
        )
    finally:
        ast_parse._cached_language.cache_clear()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "grammar_unavailable"


def test_busy_render_slots_return_429_and_become_available_again(monkeypatch):
    from codemusic.api import tracks

    started = Barrier(3, timeout=5)
    can_finish = Event()

    def held_render(*args):
        started.wait()
        assert can_finish.wait(5)
        return b"complete audio"

    client = TestClient(create_app())
    with monkeypatch.context() as patch:
        patch.setattr(tracks, "render_wav", held_render)
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [
                pool.submit(client.post, PATH, content=b"x = 1", headers=PLAIN)
                for _ in range(2)
            ]
            try:
                started.wait()
                assert client.get("/healthz").is_success
                assert client.get("/api/v1/status").json()["active_generations"] == 2
                for path in (PATH, "/api/v1/midi"):
                    blocked = client.post(path, content=b"x = 1", headers=PLAIN)
                    assert blocked.status_code == 429
                    assert blocked.headers["retry-after"] == "1"
                    assert blocked.json()["error"]["code"] == "render_capacity_exceeded"
            finally:
                can_finish.set()
            assert all(pending.result().is_success for pending in requests)
    assert client.get("/api/v1/status").json()["active_generations"] == 0
    assert client.post("/api/v1/midi", content=b"x = 1", headers=PLAIN).is_success


def test_analysis_capacity_is_independent_and_recovers_after_failure(monkeypatch):
    from codemusic.api import tracks

    path = "/api/v1/analyze"
    started = Barrier(3, timeout=5)
    can_finish = Event()

    def held_analysis(*args):
        started.wait()
        assert can_finish.wait(5)
        raise RuntimeError("analysis failed")

    client = TestClient(create_app())
    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(tracks, "_analyze_breakdown", held_analysis)
        pending = [pool.submit(client.post, path, content=b"x", headers=PLAIN) for _ in range(2)]
        try:
            started.wait()
            busy = client.post(path, content=b"x", headers=PLAIN)
            assert busy.status_code == 429
            assert busy.json()["error"]["code"] == "analysis_capacity_exceeded"
            assert busy.headers["retry-after"] == "1"
            assert client.post("/api/v1/midi", content=b"x", headers=PLAIN).is_success
        finally:
            can_finish.set()
        assert all(request.result().status_code == 500 for request in pending)
    assert client.post(path, content=b"x", headers=PLAIN).is_success


def test_each_browser_profile_can_render_only_one_track_at_a_time(monkeypatch):
    from codemusic.api import tracks

    started = Event()
    can_finish = Event()
    first = {**PLAIN, "X-Beatcoden-Browser": str(uuid4())}
    second = {**PLAIN, "X-Beatcoden-Browser": str(uuid4())}

    def held_render(*args):
        started.set()
        assert can_finish.wait(5)
        return b"RIFF"

    monkeypatch.setattr(tracks, "render_wav", held_render)
    with TestClient(create_app()) as client, ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, PATH, content=b"x = 1", headers=first)
        try:
            assert started.wait(5)
            for path in (PATH, "/api/v1/midi"):
                blocked = client.post(path, content=b"x = 1", headers=first)
                assert blocked.status_code == 429
                assert blocked.json()["error"]["code"] == "browser_render_in_progress"
            assert client.post("/api/v1/midi", content=b"x = 1", headers=second).is_success
        finally:
            can_finish.set()
        assert pending.result().is_success
        assert client.post(PATH, content=b"x = 1", headers=first).is_success
