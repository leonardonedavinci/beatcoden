"""Short-lived, process-local presence for anonymous browser profiles."""

from collections import OrderedDict
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

PRESENCE_TTL_SECONDS = 90
MAX_ACTIVE_BROWSERS = 10_000
BROWSER_ID_HEADER = "X-Beatcoden-Browser"
router = APIRouter()


class Presence:
    def __init__(self) -> None:
        self._last_seen: OrderedDict[UUID, float] = OrderedDict()

    def heartbeat(self, browser_id: UUID) -> int:
        now = monotonic()
        self._last_seen[browser_id] = now
        self._last_seen.move_to_end(browser_id)
        # Calls run on the app's event loop without yielding. The oldest lease is first.
        cutoff = now - PRESENCE_TTL_SECONDS
        while next(iter(self._last_seen.values())) <= cutoff:
            self._last_seen.popitem(last=False)
        if len(self._last_seen) > MAX_ACTIVE_BROWSERS:
            self._last_seen.popitem(last=False)
        return len(self._last_seen)


@router.post("/api/v1/presence", operation_id="heartbeatPresence")
async def heartbeat_presence(
    request: Request,
    browser_id: Annotated[UUID, Header(alias=BROWSER_ID_HEADER)],
) -> JSONResponse:
    count = request.app.state.presence.heartbeat(browser_id)
    # The page shows the track total next to Online, so one poll updates both.
    payload = {"online_visitors": count, "generated_tracks": request.app.state.generations.total}
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})
