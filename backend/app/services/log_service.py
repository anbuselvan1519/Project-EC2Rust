from __future__ import annotations

import json
import threading
import time
from collections import deque
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

from app.storage.file_store import save_project_text


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobLogManager:
    """Thread-safe in-memory ring buffer + persistent log writer for SSE streaming."""

    def __init__(self, max_events_per_job: int = 500):
        self._lock = threading.Lock()
        self._buffers: dict[int, deque[dict[str, Any]]] = {}
        self._closed: set[int] = set()
        self._max_events = max_events_per_job

    def reset_job(self, job_id: int) -> None:
        with self._lock:
            self._buffers[job_id] = deque(maxlen=self._max_events)
            self._closed.discard(job_id)

    def emit(
        self,
        job_id: int,
        message: str,
        *,
        level: str = "INFO",
        stage: str = "PIPELINE",
        mode: str | None = None,
        progress: int | None = None,
        project_id: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            buf = self._buffers.setdefault(job_id, deque(maxlen=self._max_events))
            event: dict[str, Any] = {
                "seq": len(buf) + 1,
                "timestamp": _now_iso(),
                "level": level,
                "stage": stage,
                "message": message,
            }
            if mode:
                event["execution_mode"] = mode
            if progress is not None:
                event["progress"] = progress
            buf.append(event)

        if project_id is not None:
            try:
                lines = self.get_events(job_id)
                text = "\n".join(
                    f"[{e['timestamp']}] [{e['level']}] [{e['stage']}] {e['message']}"
                    for e in lines
                )
                save_project_text(project_id, "diagnostics", f"job_{job_id}_pipeline.log", text)
            except OSError:
                pass

        return event

    def close_job(self, job_id: int, status: str = "COMPLETED") -> None:
        self.emit(
            job_id,
            f"Pipeline stream closed with status: {status}",
            level="INFO" if status == "COMPLETED" else "ERROR",
            stage="DONE",
            progress=100 if status == "COMPLETED" else None,
        )
        with self._lock:
            self._closed.add(job_id)

    def get_events(self, job_id: int) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._buffers.get(job_id, ()))

    def is_closed(self, job_id: int) -> bool:
        with self._lock:
            return job_id in self._closed

    def stream(self, job_id: int, max_wait_seconds: int = 120) -> Iterator[str]:
        """Yield SSE-formatted messages from seq 0 until job closes or timeout elapses."""
        cursor = 0
        started = time.monotonic()

        while True:
            events = self.get_events(job_id)
            while cursor < len(events):
                payload = json.dumps(events[cursor])
                yield f"event: log\ndata: {payload}\n\n"
                cursor += 1

            if self.is_closed(job_id):
                done_payload = json.dumps({"job_id": job_id, "done": True})
                yield f"event: complete\ndata: {done_payload}\n\n"
                break

            if (time.monotonic() - started) > max_wait_seconds:
                timeout_payload = json.dumps({"job_id": job_id, "done": True, "timeout": True})
                yield f"event: complete\ndata: {timeout_payload}\n\n"
                break

            time.sleep(0.25)


log_manager = JobLogManager()
