"""Load and normalize traces from generic JSON/JSONL format."""

from __future__ import annotations

import json
from pathlib import Path

from .models import EventType, TraceEvent, TraceRun


def _normalize_event_type(raw: str) -> EventType:
    """Map raw event type strings to EventType enum."""
    mapping = {
        "input_message": EventType.INPUT_MESSAGE,
        "input": EventType.INPUT_MESSAGE,
        "assistant_message": EventType.ASSISTANT_MESSAGE,
        "assistant": EventType.ASSISTANT_MESSAGE,
        "tool_call": EventType.TOOL_CALL,
        "tool_result": EventType.TOOL_RESULT,
        "error": EventType.ERROR,
        "final_output": EventType.FINAL_OUTPUT,
        "output": EventType.FINAL_OUTPUT,
    }
    normalized = raw.lower().strip()
    if normalized in mapping:
        return mapping[normalized]
    raise ValueError(f"Unknown event type: {raw!r}")


def _parse_event(raw: dict, sequence: int) -> TraceEvent:
    """Parse a raw event dict into a TraceEvent."""
    event_type = _normalize_event_type(raw.get("type", raw.get("event_type", "")))

    return TraceEvent(
        sequence=sequence,
        event_type=event_type,
        timestamp=raw.get("timestamp"),
        content=raw.get("content", raw.get("message", "")),
        tool_name=raw.get("tool_name", raw.get("name")),
        tool_args=raw.get("tool_args", raw.get("arguments", raw.get("args"))),
        tool_output=raw.get("tool_output", raw.get("output", raw.get("result"))),
        error=raw.get("error", raw.get("error_message")),
        metadata={k: v for k, v in raw.items() if k not in {
            "type", "event_type", "timestamp", "content", "message",
            "tool_name", "name", "tool_args", "arguments", "args",
            "tool_output", "output", "result", "error", "error_message",
        }},
    )


def load_trace(path: Path) -> TraceRun:
    """Load a trace from a JSON or JSONL file."""
    text = path.read_text()

    if path.suffix == ".jsonl":
        return _load_jsonl(text)
    return _load_json(text)


def _load_json(text: str) -> TraceRun:
    """Load from a JSON object with run metadata and events list."""
    data = json.loads(text)

    if isinstance(data, list):
        # Plain list of events
        events = [_parse_event(e, i) for i, e in enumerate(data)]
        return TraceRun(
            run_id=f"trace-{len(events)}",
            status="unknown",
            events=events,
        )

    events_raw = data.get("events", data.get("steps", []))
    events = [_parse_event(e, i) for i, e in enumerate(events_raw)]

    return TraceRun(
        run_id=data.get("run_id", data.get("id", f"trace-{len(events)}")),
        status=data.get("status", "unknown"),
        events=events,
        metadata={k: v for k, v in data.items() if k not in {
            "run_id", "id", "status", "events", "steps",
        }},
    )


def _load_jsonl(text: str) -> TraceRun:
    """Load from JSONL with one event per line."""
    lines = [line.strip() for line in text.strip().split("\n") if line.strip()]
    events = []
    for i, line in enumerate(lines):
        raw = json.loads(line)
        events.append(_parse_event(raw, i))

    # Infer status from events
    has_error = any(e.event_type == EventType.ERROR for e in events)
    has_output = any(e.event_type == EventType.FINAL_OUTPUT for e in events)
    status = "error" if has_error else ("success" if has_output else "unknown")

    return TraceRun(
        run_id=f"trace-{len(events)}",
        status=status,
        events=events,
    )
