"""Skeleton smoke test: the project imports, boots and answers.

Feature tests live in ``tests/core/`` and ``tests/api/``; this file only proves
the skeleton itself is alive.
"""

import subprocess
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient

from codemusic import __version__
from codemusic.api.app import create_app
from codemusic.api.errors import register_error_handlers
from codemusic.core import CodemusicError


def test_app_boots_and_reports_health():
    client = TestClient(create_app())

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_health_answers_head_for_uptime_monitors():
    client = TestClient(create_app())

    response = client.head("/healthz")

    assert response.status_code == 200
    assert response.content == b""


def test_root_serves_the_page():
    client = TestClient(create_app())

    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "<title>beatcoden — Turn code into music</title>" in response.text


def test_unknown_path_uses_the_error_envelope():
    client = TestClient(create_app())

    response = client.get("/no-such-page")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_core_errors_use_the_error_envelope():
    class TooLong(CodemusicError):
        code = "too_long"

    app = FastAPI()
    register_error_handlers(app)

    @app.get("/boom")
    def boom():
        raise TooLong("The input is too long.")

    response = TestClient(app).get("/boom")

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "too_long", "message": "The input is too long."}}


def test_cli_prints_its_version():
    result = subprocess.run(
        [sys.executable, "-m", "codemusic", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == f"codemusic {__version__}"


def test_core_does_not_pull_in_the_web_stack():
    probe = """
import importlib
import pkgutil
import sys

import codemusic.core

for module in pkgutil.walk_packages(codemusic.core.__path__, "codemusic.core."):
    importlib.import_module(module.name)

for module in sys.modules:
    assert module.split(".")[0] not in {"fastapi", "starlette", "uvicorn"}, module
    assert not module.startswith(("codemusic.api", "codemusic.cli")), module
"""

    result = subprocess.run([sys.executable, "-c", probe])

    assert result.returncode == 0
