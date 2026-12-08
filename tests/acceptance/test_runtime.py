import hashlib
import io
import os
import platform
import re
import socket
import subprocess
import sys
import wave
from contextlib import contextmanager, suppress
from pathlib import Path
from time import monotonic, perf_counter, sleep

import httpx
import pytest

from codemusic.core.analyze import analyze_text
from codemusic.core.compose import compose_score
from codemusic.core.render import render_wav

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures"
APPROVED = ("approved-short.txt", "approved-nested.txt", "approved-flat.txt")
HEADER = {"Content-Type": "text/plain"}
PATH = "/api/v1/tracks"
MARKER = b"CODEMUSIC_LOCAL_ACCEPTANCE_8D84"

pytestmark = pytest.mark.skipif(
    os.environ.get("CODEMUSIC_RUNTIME_ACCEPTANCE") != "1",
    reason="Set CODEMUSIC_RUNTIME_ACCEPTANCE=1 to run live HTTP and measurement checks",
)

# The failure control is confined to this test server process.
TEST_SERVER = """
import sys
import uvicorn
from codemusic.api import tracks
from codemusic.api.app import app

original = tracks.render_wav

def fail_for_fixture(score, is_cancelled=None):
    if score.seed == int(sys.argv[2]):
        raise RuntimeError("private synthetic exception")
    return original(score, is_cancelled)

tracks.render_wav = fail_for_fixture
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), ws="none", access_log=False)
"""


@contextmanager
def live_service(path):
    path.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    log = path / "service.log"
    seed = int.from_bytes(hashlib.sha256(MARKER + b"_failure").digest(), "big")
    with log.open("wb") as stream, subprocess.Popen(
        [sys.executable, "-c", TEST_SERVER, str(port), str(seed)],
        cwd=path, env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        stdout=stream, stderr=subprocess.STDOUT,
    ) as process:
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
                for _ in range(100):
                    with suppress(httpx.TransportError):
                        if client.get("/healthz", timeout=0.1).is_success:
                            break
                    if process.poll() is not None:
                        pytest.fail(log.read_text(encoding="utf-8"))
                    sleep(0.03)
                else:
                    pytest.fail("The temporary HTTP server did not start")
                yield client, port, log
        finally:
            process.terminate()
            process.wait(timeout=10)


def _read_duration(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes), "rb") as sound:
        duration = sound.getnframes() / sound.getframerate()
        assert 6 <= duration <= 90
        return duration


def test_real_http_disconnect_logs_stop_and_retains_no_request_material(tmp_path):
    with live_service(tmp_path / "disconnect") as (client, port, log):
        source = MARKER + b"\n" + (b"x" * 49 + b"\n") * 1_999
        inert_code = MARKER + b'\nraise RuntimeError("would fail if executed")'
        success = client.post(PATH, content=inert_code, headers=HEADER)
        assert success.status_code == 200 and success.headers["cache-control"] == "no-store"
        assert client.post(PATH, content=MARKER + b"x" * 100_001, headers=HEADER).status_code == 413
        failure = client.post(PATH, content=MARKER + b"_failure", headers=HEADER)
        assert failure.status_code == 500
        assert MARKER not in failure.content
        assert b"private synthetic exception" not in failure.content

        before = log.stat().st_size
        with socket.create_connection(("127.0.0.1", port), timeout=2) as raw:
            request = (
                f"POST {PATH} HTTP/1.1\r\nHost: localhost\r\n"
                f"Content-Type: text/plain\r\nContent-Length: {len(source)}\r\n\r\n"
            ).encode()
            raw.sendall(request + source)
            _wait_for_log(log, before, b"track_render_started")
        cancelled = _wait_for_log(log, before, b"track_render_cancelled")
        assert b"track_render_completed" not in cancelled
        assert b"track_render_failed" not in cancelled
        stopped = re.search(rb"stop_ms=(\d+\.\d+)", cancelled)
        assert stopped is not None
        print(f"Detected HTTP disconnect to worker completion: {stopped[1].decode()} ms")
        assert client.get("/healthz").status_code == 200
        output = log.read_bytes()
        assert b"track_render_completed" in output
        assert b"track_input_rejected" in output
        assert b"track_render_failed" in output
        for material in (MARKER, success.content[40:128], b"private synthetic exception"):
            assert material not in output
        for submitted in (inert_code, MARKER + b"_failure", source):
            assert hashlib.sha256(submitted).hexdigest().encode() not in output
        assert sorted(log.parent.iterdir()) == [log]


def _wait_for_log(log, offset, event):
    deadline = monotonic() + 3
    while monotonic() < deadline:
        contents = log.read_bytes()[offset:]
        if event in contents:
            return contents
        sleep(0.003)
    pytest.fail(f"Missing event {event.decode()}: {log.read_bytes()[offset:]!r}")


def test_three_approved_samples_match_after_process_restart(tmp_path):
    samples = [(FIXTURES / name).read_text(encoding="utf-8") for name in APPROVED]
    starter = (FIXTURES / "starter.txt").read_text(encoding="utf-8")
    first = []
    with live_service(tmp_path / "initial") as (client, _, _):
        for index, source in enumerate(samples):
            result = client.post(PATH, content=source.encode(), headers=HEADER)
            assert result.status_code == 200
            first.append(result.content)
            assert client.post(
                PATH, content=samples[(index + 1) % 3].encode(), headers=HEADER
            ).content != result.content
            repeated = client.post(PATH, content=source.encode(), headers=HEADER)
            assert repeated.content == result.content
    with live_service(tmp_path / "restarted") as (client, _, _):
        for source, expected in zip(samples, first, strict=True):
            response = client.post(PATH, content=source.encode(), headers=HEADER)
            assert response.content == expected
        response = client.post(PATH, content=starter.encode(), headers=HEADER)
        assert response.status_code == 200
        starter_wav = response.content

    examples = ("short", "nested", "flat", "starter")
    for label, wav in zip(examples, [*first, starter_wav], strict=True):
        print(f"{label}: {_read_duration(wav):.3f} s WAV")
        if artifacts := os.environ.get("CODEMUSIC_RUNTIME_ARTIFACTS"):
            (Path(artifacts) / f"implemented-{label}.wav").write_bytes(wav)


def test_core_timing_typical_and_boundary_inputs():
    print(f"Measurement environment: {platform.platform()} / Python {platform.python_version()}")
    groups = {
        "typical": (b"x" * 24 + b"\n") * 178 + b"x" * 9,
        "boundary": (b"x" * 49 + b"\n") * 2_000,
    }
    for name, source in groups.items():
        timings = []
        for _ in range(6):
            start = perf_counter()
            wav = render_wav(compose_score(analyze_text(source)))
            timings.append(perf_counter() - start)
            _read_duration(wav)
        seconds = ", ".join(f"{time:.3f}" for time in timings)
        print(f"{name} ({len(source)} bytes, {len(source.splitlines())} lines), seconds: {seconds}")
