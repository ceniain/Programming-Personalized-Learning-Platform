"""出题过程追踪：节点事件收集器，用于 SSE 推送与 trace 落库。"""

from datetime import datetime


class TraceCollector:
    def __init__(self, trace_id: int | None, mode: str):
        self.trace_id = trace_id
        self.mode = mode
        self.events: list[dict] = []
        self.started_at = datetime.now().isoformat(timespec="seconds")

    def emit(
        self,
        node: str,
        label: str,
        status: str,
        summary: str = "",
        detail: dict | None = None,
        attempt: int = 1,
        duration_ms: int = 0,
    ) -> dict:
        event = {
            "type": "node",
            "trace_id": self.trace_id,
            "node": node,
            "label": label,
            "status": status,  # running / passed / failed / skipped / retrying
            "attempt": attempt,
            "duration_ms": int(duration_ms),
            "summary": summary,
            "detail": detail or {},
        }
        self.events.append(event)
        return event

    def snapshot(self) -> list[dict]:
        return list(self.events)
