import os
import shutil
import socket
import subprocess
from contextlib import suppress
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn

ROOT = Path(__file__).resolve().parents[2]
CHROME = os.environ.get("CODEMUSIC_CHROME")
NODE = shutil.which("node")


@pytest.mark.skipif(not CHROME or NODE is None, reason="Set CODEMUSIC_CHROME and install Node 22")
def test_real_browser_track_flow(tmp_path):
    profile = tmp_path / "profile"
    server = uvicorn.Server(uvicorn.Config("codemusic.api.app:app", log_level="warning", ws="none"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server_thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        server_thread.start()
        try:
            _wait_until(lambda: server.started, "The local HTTP server did not start",
                        alive=server_thread.is_alive)
            chrome_log = (tmp_path / "chrome.log").open("w", encoding="utf-8")
            with chrome_log, subprocess.Popen(
                [
                    CHROME, "--headless", "--disable-gpu",
                    "--disable-background-networking", "--no-first-run",
                    "--no-default-browser-check",
                    "--remote-debugging-port=0", f"--user-data-dir={profile}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=chrome_log,
            ) as chrome:
                try:
                    port_file = profile / "DevToolsActivePort"
                    port, endpoint = _wait_until(
                        lambda: _read_devtools_endpoint(port_file),
                        "Chrome did not open its DevTools port",
                        alive=lambda: chrome.poll() is None,
                        log=tmp_path / "chrome.log",
                    )
                    subprocess.run(
                        [
                            NODE, ROOT / "tests/web/browser_flow.mjs", origin,
                            f"ws://127.0.0.1:{port}{endpoint}", tmp_path,
                        ],
                        cwd=ROOT, timeout=60, check=True,
                    )
                finally:
                    chrome.terminate()
        finally:
            server.should_exit = True
            server_thread.join(10)
            assert not server_thread.is_alive()


def _read_devtools_endpoint(port_file):
    with suppress(FileNotFoundError, PermissionError):
        lines = port_file.read_text(encoding="utf-8").splitlines()
        if len(lines) == 2 and lines[0].isdigit() and lines[1].startswith("/devtools/browser/"):
            return lines
    return None


# A cold headless Chrome on a busy CI runner can take well over ten seconds to start.
STARTUP_SECONDS = 45


def _wait_until(check, failure, *, alive=None, log=None):
    deadline = monotonic() + STARTUP_SECONDS
    while True:
        value = check()
        if value:
            return value
        if alive is not None and not alive():
            pytest.fail(f"{failure}: the process exited{_log_tail(log)}")
        if monotonic() >= deadline:
            pytest.fail(f"{failure} within {STARTUP_SECONDS} s{_log_tail(log)}")
        sleep(0.03)


def _log_tail(log):
    if log is None:
        return ""
    with suppress(OSError):
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        if lines:
            return "\n" + "\n".join(lines[-20:])
    return ""
