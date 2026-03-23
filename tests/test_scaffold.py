"""Tests for case scaffolding."""

import json
from pathlib import Path

import pytest
import yaml

from replaykit.scaffold import scaffold_case
from replaykit.models import ReplayCase


@pytest.fixture
def trace_path(tmp_path: Path) -> Path:
    trace = {
        "run_id": "test-scaffold",
        "status": "error",
        "events": [
            {"type": "input_message", "content": "What is my balance?"},
            {"type": "tool_call", "tool_name": "get_balance", "tool_args": {"uid": "1"}},
            {"type": "tool_result", "tool_name": "get_balance", "output": "timeout"},
            {"type": "tool_call", "tool_name": "get_balance", "tool_args": {"uid": "1"}},
            {"type": "tool_result", "tool_name": "get_balance", "output": "timeout"},
            {"type": "tool_call", "tool_name": "get_balance", "tool_args": {"uid": "1"}},
            {"type": "tool_result", "tool_name": "get_balance", "output": "timeout"},
            {"type": "error", "error": "Agent timed out"},
        ],
    }
    p = tmp_path / "trace.json"
    p.write_text(json.dumps(trace))
    return p


import pytest


def test_scaffold_creates_case_directory(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    case_path = scaffold_case(trace_path, out_dir)

    assert case_path.exists()
    assert (out_dir / "source-trace.json").exists()
    assert (out_dir / "notes.md").exists()
    assert (out_dir / "fixtures").is_dir()


def test_scaffold_case_yaml_is_valid(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    case_path = scaffold_case(trace_path, out_dir)

    data = yaml.safe_load(case_path.read_text())
    case = ReplayCase(**data)

    assert case.id == "balance-fail"
    assert case.source_trace.original_status == "error"
    assert len(case.observed_failure.signatures) > 0


def test_scaffold_infers_error_signature(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    scaffold_case(trace_path, out_dir)

    data = yaml.safe_load((out_dir / "case.yaml").read_text())
    case = ReplayCase(**data)

    sig_types = [s.type for s in case.observed_failure.signatures]
    assert "status_is" in sig_types


def test_scaffold_infers_repeated_tool_calls(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    scaffold_case(trace_path, out_dir)

    data = yaml.safe_load((out_dir / "case.yaml").read_text())
    case = ReplayCase(**data)

    sig_types = [s.type for s in case.observed_failure.signatures]
    assert "max_tool_calls" in sig_types


def test_scaffold_infers_no_final_output(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    scaffold_case(trace_path, out_dir)

    data = yaml.safe_load((out_dir / "case.yaml").read_text())
    case = ReplayCase(**data)

    sig_types = [s.type for s in case.observed_failure.signatures]
    assert "final_output_exists" in sig_types


def test_scaffold_desired_behavior(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    scaffold_case(trace_path, out_dir)

    data = yaml.safe_load((out_dir / "case.yaml").read_text())
    case = ReplayCase(**data)

    assert len(case.desired_behavior.deterministic) > 0
    assert len(case.desired_behavior.semantic) > 0


def test_scaffold_extracts_scenario(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    scaffold_case(trace_path, out_dir)

    data = yaml.safe_load((out_dir / "case.yaml").read_text())
    case = ReplayCase(**data)

    assert len(case.scenario.initial_messages) == 1
    assert "balance" in case.scenario.initial_messages[0]["content"].lower()


def test_scaffold_notes_file(trace_path: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "cases" / "balance-fail"
    scaffold_case(trace_path, out_dir)

    notes = (out_dir / "notes.md").read_text()
    assert "balance-fail" in notes or "Error" in notes
    assert "Timeline" in notes
