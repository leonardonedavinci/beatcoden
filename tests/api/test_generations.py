from uuid import uuid4

from fastapi.testclient import TestClient

from codemusic.api.app import create_app
from codemusic.api.generations import COUNTER_FILE_ENV, GenerationCounter

PLAIN = {"Content-Type": "text/plain; charset=utf-8"}


def _totals(client):
    status = client.get("/api/v1/status").json()["generated_tracks"]
    presence = client.post("/api/v1/presence", headers={"X-Beatcoden-Browser": str(uuid4())})
    assert presence.json()["generated_tracks"] == status
    return status


def test_only_finished_tracks_are_counted(monkeypatch):
    monkeypatch.delenv(COUNTER_FILE_ENV, raising=False)
    client = TestClient(create_app())
    assert _totals(client) == 0

    assert client.post("/api/v1/tracks", content=b"x = 1", headers=PLAIN).is_success
    assert _totals(client) == 1

    assert client.post("/api/v1/tracks", content=b"", headers=PLAIN).status_code == 400
    stems = client.post("/api/v1/tracks?stems=true", content=b"x = 1", headers=PLAIN)
    assert stems.status_code == 200 and stems.headers["content-type"] == "audio/wav"
    assert stems.headers["cache-control"] == "no-store"
    assert int.from_bytes(stems.content[22:24], "little") == 6
    assert client.post("/api/v1/tracks?stems=true", content=b"", headers=PLAIN).status_code == 400
    assert client.post("/api/v1/midi", content=b"x = 1", headers=PLAIN).is_success
    assert client.post("/api/v1/analyze", content=b"x = 1", headers=PLAIN).is_success
    assert _totals(client) == 1


def test_the_total_survives_a_restart_when_a_counter_file_is_set(monkeypatch, tmp_path):
    counter_file = tmp_path / "generations.txt"
    monkeypatch.setenv(COUNTER_FILE_ENV, str(counter_file))
    first = TestClient(create_app())
    assert first.post("/api/v1/tracks", content=b"x = 1", headers=PLAIN).is_success
    assert counter_file.read_text(encoding="ascii") == "1\n"

    restarted = TestClient(create_app())
    assert _totals(restarted) == 1
    assert restarted.post("/api/v1/tracks", content=b"y = 2", headers=PLAIN).is_success
    assert _totals(restarted) == 2
    assert counter_file.read_text(encoding="ascii") == "2\n"
    assert [path.name for path in tmp_path.iterdir()] == ["generations.txt"]


def test_a_missing_or_damaged_counter_file_starts_from_zero(tmp_path):
    assert GenerationCounter(tmp_path / "absent.txt").total == 0
    damaged = tmp_path / "damaged.txt"
    for content in ("", "twelve", "-5", "3.5"):
        damaged.write_text(content, encoding="ascii")
        assert GenerationCounter(damaged).total == 0
    damaged.write_text(" 41\n", encoding="ascii")
    counter = GenerationCounter(damaged)
    assert counter.total == 41
    assert counter.increment() == 42
    assert damaged.read_text(encoding="ascii") == "42\n"


def test_a_counter_that_cannot_write_keeps_counting_in_memory(tmp_path):
    counter = GenerationCounter(tmp_path / "missing-folder" / "generations.txt")
    assert counter.increment() == 1
    assert counter.increment() == 2
    assert counter.total == 2
