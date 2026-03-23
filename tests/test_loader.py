"""Tests for trace loading and normalization."""

import json
import textwrap
from pathlib import Path

import pytest

from replaykit.loader import load_trace
from replaykit.models import EventType


@pytest.fixture
def sample_trace_path(tmp_path: Path) -> Path:
    trace = {
        "run_id": "test-run-1",
        "status": "error",
        "events": [
            {"type": "input_message", "content": "Hello"},
            {"type": "tool_call", "tool_name": "search", "tool_args": {"q": "test"}},
            {"type": "tool_result", "tool_name": "search", "output": "result1"},
            {"type": "error", "error": "Something went wrong"},
        ],
    }
    p = tmp_path / "trace.json"
    p.write_text(json.dumps(trace))
    return p


@pytest.fixture
def jsonl_trace_path(tmp_path: Path) -> Path:
    lines = [
        json.dumps({"type": "input_message", "content": "Hi"}),
        json.dumps({"type": "tool_call", "tool_name": "lookup", "args": {"id": 1}}),
        json.dumps({"type": "error", "error": "timeout"}),
    ]
    p = tmp_path / "trace.jsonl"
    p.write_text("\n".join(lines))
    return p


def test_load_json_trace(sample_trace_path: Path) -> None:
    trace = load_trace(sample_trace_path)
    assert trace.run_id == "test-run-1"
    assert trace.status == "error"
    assert len(trace.events) == 4
    assert trace.events[0].event_type == EventType.INPUT_MESSAGE
    assert trace.events[1].event_type == EventType.TOOL_CALL
    assert trace.events[1].tool_name == "search"
    assert trace.events[3].event_type == EventType.ERROR
    assert trace.events[3].error == "Something went wrong"


def test_load_jsonl_trace(jsonl_trace_path: Path) -> None:
    trace = load_trace(jsonl_trace_path)
    assert len(trace.events) == 3
    assert trace.status == "error"
    assert trace.events[0].event_type == EventType.INPUT_MESSAGE
    assert trace.events[2].event_type == EventType.ERROR


def test_load_trace_with_alt_field_names(tmp_path: Path) -> None:
    """Test loading with alternative field names like 'arguments' instead of 'tool_args'."""
    trace = {
        "id": "alt-run",
        "status": "success",
        "events": [
            {"event_type": "input", "message": "Hello"},
            {"event_type": "tool_call", "name": "lookup", "arguments": {"x": 1}},
            {"event_type": "output", "content": "Done"},
        ],
    }
    p = tmp_path / "trace.json"
    p.write_text(json.dumps(trace))
    result = load_trace(p)
    assert result.run_id == "alt-run"
    assert result.events[0].event_type == EventType.INPUT_MESSAGE
    assert result.events[1].tool_name == "lookup"
    assert result.events[1].tool_args == {"x": 1}
    assert result.events[2].event_type == EventType.FINAL_OUTPUT


def test_load_trace_list_format(tmp_path: Path) -> None:
    """Test loading a plain list of events (no wrapper object)."""
    events = [
        {"type": "input_message", "content": "Hi"},
        {"type": "assistant_message", "content": "Hello"},
    ]
    p = tmp_path / "trace.json"
    p.write_text(json.dumps(events))
    result = load_trace(p)
    assert len(result.events) == 2
    assert result.status == "unknown"


def test_event_sequence_numbers(sample_trace_path: Path) -> None:
    trace = load_trace(sample_trace_path)
    for i, event in enumerate(trace.events):
        assert event.sequence == i


def test_trace_properties(sample_trace_path: Path) -> None:
    trace = load_trace(sample_trace_path)
    assert len(trace.tool_calls) == 1
    assert len(trace.errors) == 1
    assert trace.final_output is None


def test_example_trace_loads() -> None:
    """Verify the shipped example trace loads correctly."""
    p = Path(__file__).parent.parent / "examples" / "traces" / "search-loop.json"
    if p.exists():
        trace = load_trace(p)
        assert trace.run_id == "run-billing-2024-0312"
        assert trace.status == "error"
        assert len(trace.tool_calls) == 5
        assert len(trace.errors) == 1
