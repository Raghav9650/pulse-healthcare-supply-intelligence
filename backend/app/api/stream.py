"""Server-sent network updates for browser clients."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from ..api.deps import get_current_user_dep
from ..database import SessionLocal
from ..pipeline import latest_update

router = APIRouter(tags=["stream"])


def _sse(event: str, payload: dict, event_id: str) -> str:
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    return f"id: {event_id}\nevent: {event}\ndata: {data}\n\n"


@router.get("/stream/updates")
def updates(
    once: bool = Query(
        default=False, description="Send one snapshot and close; useful for clients and tests."
    ),
    poll_seconds: float = Query(default=2.0, ge=0.25, le=30.0),
    _user: dict = Depends(get_current_user_dep),
):
    """Stream cursor-based stock and audit updates to an authenticated client."""

    async def events() -> AsyncIterator[str]:
        def read_update(audit_after: int, stock_event_after: int) -> dict[str, Any]:
            with SessionLocal() as db:
                return latest_update(
                    db, audit_after=audit_after, stock_event_after=stock_event_after
                )

        cursor = {"audit_id": 0, "stock_event_id": 0}
        first = await run_in_threadpool(read_update, cursor["audit_id"], cursor["stock_event_id"])
        cursor = first["cursor"]
        yield _sse("snapshot", first, f"{cursor['audit_id']}:{cursor['stock_event_id']}")
        if once:
            return
        while True:
            await asyncio.sleep(poll_seconds)
            update = await run_in_threadpool(
                read_update, cursor["audit_id"], cursor["stock_event_id"]
            )
            next_cursor = update["cursor"]
            if next_cursor != cursor:
                cursor = next_cursor
                yield _sse("update", update, f"{cursor['audit_id']}:{cursor['stock_event_id']}")
            else:
                yield ": keepalive\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
