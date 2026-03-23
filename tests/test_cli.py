"""CLI smoke tests."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from replaykit.cli import app

runner = CliRunner()


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "replaykit" in result.output.lower() or "scaffold" in result.output.lower()


def test_scaffold_help() -> None:
    result = runner.invoke(app, ["scaffold", "--help"])
    assert result.exit_code == 0
    assert "trace" in result.output.lower()


def test_replay_help() -> None:
    result = runner.invoke(app, ["replay", "--help"])
    assert result.exit_code == 0


def test_scaffold_missing_trace() -> None:
    result = runner.invoke(app, ["scaffold", "/nonexistent/trace.json", "--out", "/tmp/out"])
    assert result.exit_code == 1


def test_scaffold_and_lint(tmp_path: Path) -> None:
    """End-to-end: scaffold a case then lint it."""
    trace = {
        "run_id": "e2e-test",
        "status": "error",
        "events": [
            {"type": "input_message", "content": "Help me"},
            {"type": "error", "error": "failed"},
        ],
    }
    trace_path = tmp_path / "trace.json"
    trace_path.write_text(json.dumps(trace))

    out_dir = tmp_path / "cases" / "e2e"

    # Scaffold
    result = runner.invoke(app, ["scaffold", str(trace_path), "--out", str(out_dir)])
    assert result.exit_code == 0
    assert "Scaffolded" in result.output

    # Lint
    case_path = out_dir / "case.yaml"
    result = runner.invoke(app, ["lint", str(case_path)])
    assert result.exit_code == 0


def test_lint_missing_file() -> None:
    result = runner.invoke(app, ["lint", "/nonexistent/case.yaml"])
    assert result.exit_code == 1


def test_render_missing_file() -> None:
    result = runner.invoke(app, ["render", "/nonexistent/result.json"])
    assert result.exit_code == 1
