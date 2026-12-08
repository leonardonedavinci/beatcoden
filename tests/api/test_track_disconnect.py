import asyncio
from threading import Event
from time import monotonic, sleep

import pytest

from codemusic.api import tracks
from codemusic.api.app import create_app
from codemusic.core.render import RenderCancelled

REQUEST_SCOPE = {
    "type": "http",
    "asgi": {"version": "3.0", "spec_version": "2.4"},
    "method": "POST",
    "path": "/api/v1/tracks",
    "headers": [(b"content-type", b"text/plain")],
    "query_string": b"",
}
BODY = {"type": "http.request", "body": b"demo = 1", "more_body": False}
DISCONNECT = {"type": "http.disconnect"}


@pytest.mark.parametrize("returns_bytes", [False, True])
def test_disconnect_wins_even_if_worker_finishes_with_bytes(monkeypatch, returns_bytes):
    started = Event()
    stopped = Event()

    def held_render(score, is_cancelled=None):
        started.set()
        deadline = monotonic() + 0.5
        while monotonic() < deadline:
            if is_cancelled and is_cancelled():
                stopped.set()
                if returns_bytes:
                    return b"spurious WAV"
                raise RenderCancelled
            sleep(0.001)
        return b"uncancelled WAV"

    monkeypatch.setattr(tracks, "render_wav", held_render)

    async def exchange():
        incoming = asyncio.Queue()
        outgoing = []
        await incoming.put(BODY)

        async def send(message):
            outgoing.append(message)

        request = asyncio.create_task(create_app()(REQUEST_SCOPE.copy(), incoming.get, send))
        assert await asyncio.to_thread(started.wait, 1)
        await incoming.put(DISCONNECT)
        await asyncio.wait_for(request, 2)
        assert stopped.is_set()
        assert outgoing[0]["status"] == 499
        assert not any(message.get("body") for message in outgoing)

    asyncio.run(exchange())


def test_finished_response_wins_before_late_disconnect(monkeypatch):
    monkeypatch.setattr(tracks, "render_wav", lambda *args: b"finished WAV")

    async def exchange():
        incoming = asyncio.Queue()
        outgoing = []
        await incoming.put(BODY)

        async def send(message):
            outgoing.append(message)
            if message["type"] == "http.response.start":
                await incoming.put(DISCONNECT)

        await asyncio.wait_for(create_app()(REQUEST_SCOPE.copy(), incoming.get, send), 2)
        assert outgoing[0]["status"] == 200
        assert outgoing[-1]["body"] == b"finished WAV"

    asyncio.run(exchange())


def test_disconnect_while_receiving_body_skips_worker(monkeypatch):
    def must_not_render(*args):
        pytest.fail("render started for an incomplete request")

    monkeypatch.setattr(tracks, "render_wav", must_not_render)

    async def exchange():
        incoming = asyncio.Queue()
        outgoing = []
        await incoming.put({**BODY, "more_body": True})
        await incoming.put(DISCONNECT)

        async def send(message):
            outgoing.append(message)

        await create_app()(REQUEST_SCOPE.copy(), incoming.get, send)
        assert outgoing[0]["status"] == 499
        assert not any(message.get("body") for message in outgoing)

    asyncio.run(exchange())
