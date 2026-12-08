from uuid import uuid4

from fastapi.testclient import TestClient

from codemusic.api import presence
from codemusic.api.app import create_app


def test_presence_deduplicates_profiles_and_expires_inactive_visitors(monkeypatch):
    now = 0.0
    monkeypatch.setattr(presence, "monotonic", lambda: now)
    client = TestClient(create_app())
    first, second = uuid4(), uuid4()

    def online(browser_id):
        response = client.post(
            "/api/v1/presence", headers={"X-Beatcoden-Browser": str(browser_id)}
        )
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        return response.json()["online_visitors"]

    assert online(first) == 1
    assert online(first) == 1
    assert online(second) == 2
    now += presence.PRESENCE_TTL_SECONDS - 1
    assert online(first) == 2
    now += 1
    assert online(first) == 1
    invalid = client.post("/api/v1/presence", headers={"X-Beatcoden-Browser": "fake"})
    assert invalid.status_code == 422
