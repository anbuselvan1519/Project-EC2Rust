from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user_sse, get_owned_job
from app.models import User
from app.services.log_service import log_manager

router = APIRouter(tags=["sse"])


@router.get("/api/migration/{job_id}/logs")
def stream_migration_logs(
    job_id: int,
    current_user: User = Depends(get_current_user_sse),
    db: Session = Depends(get_db),
):
    get_owned_job(job_id, current_user, db)
    return StreamingResponse(
        log_manager.stream(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
