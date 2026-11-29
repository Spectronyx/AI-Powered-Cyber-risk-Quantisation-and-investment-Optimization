"""Server-sent event hub for live re-quantification announcements."""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.config import settings
from app.schemas.events import RiskUpdateEvent

router = APIRouter(prefix="/api/events", tags=["Events"])


class EventHub:
    """Thread-safe fan-out of snapshot events from the scheduler to SSE clients."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Record the serving event loop so scheduler threads can publish safely."""
        self._loop = loop

    def publish(self, event: RiskUpdateEvent) -> int:
        """Broadcast one event; return the number of subscriber queues notified."""
        if self._loop is None:
            return 0
        message = f"data: {event.model_dump_json()}\n\n"
        for queue in tuple(self._subscribers):
            self._loop.call_soon_threadsafe(queue.put_nowait, message)
        return len(self._subscribers)

    async def subscribe(self) -> AsyncIterator[str]:
        """Yield a heartbeat immediately, then live events with periodic keep-alives."""
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._subscribers.add(queue)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    message = await asyncio.wait_for(
                        queue.get(), timeout=float(settings.sse_heartbeat_sec)
                    )
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield message
        finally:
            self._subscribers.discard(queue)

    @property
    def subscriber_count(self) -> int:
        """Number of currently connected clients."""
        return len(self._subscribers)


event_hub = EventHub()


@router.get("/risk", summary="Stream re-quantification snapshot events")
def risk_events() -> StreamingResponse:
    """Expose an SSE stream of distribution-bearing risk snapshot announcements."""
    return StreamingResponse(
        event_hub.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
