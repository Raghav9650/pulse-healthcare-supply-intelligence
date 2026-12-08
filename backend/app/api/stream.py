"""Server-sent network updates for browser clients."""
from __future__ import annotations

import json
import time
from typing import Iterator

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..api.deps import get_current_user_dep, get_db_session
from ..pipeline import latest_update

router = APIRouter(tags=["stream"])


def _sse(event: str, payload: dict, event_id: str) -> str:
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    return f"id: {event_id}\nevent: {event}\ndata: {data}\n\n"


@router.get("/stream/updates")
def updates(
    once: bool = Query(default=False, description="Send one snapshot and close; useful for clients and tests."),
    poll_seconds: float = Query(default=2.0, ge=0.25, le=30.0),
    db: Session = Depends(get_db_session),
    _user: dict = Depends(get_current_user_dep),
):
    def events() -> Iterator[str]:
        cursor = {"audit_id": 0, "stock_event_id": 0}
        first = latest_update(db, audit_after=cursor["audit_id"],
                              stock_event_after=cursor["stock_event_id"])
        cursor = first["cursor"]
        yield _sse("snapshot", first, f"{cursor['audit_id']}:{cursor['stock_event_id']}")
        if once:
            return
        while True:
            time.sleep(poll_seconds)
            update = latest_update(db, audit_after=cursor["audit_id"],
                                   stock_event_after=cursor["stock_event_id"])
            next_cursor = update["cursor"]
            if next_cursor != cursor:
                cursor = next_cursor
                yield _sse("update", update, f"{cursor['audit_id']}:{cursor['stock_event_id']}")
            else:
                yield ": keepalive\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    })
