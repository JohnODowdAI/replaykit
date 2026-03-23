"""Tests for the replay engine."""

import json
import sys
from pathlib import Path

import pytest
import yaml

from replaykit.engine import lint_case, load_case, replay
from replaykit.models import AssertionStatus, ReplayCase


@pytest.fixture
def example_case_dir(tmp_path: Path) -> Path:
    """Create a complete example case for testing."""
    case_dir = tmp_path / "cases" / "test-case"
    case_dir.mkdir(parents=True)
    (case_dir / "fixtures").mkdir()

    # Source trace
    trace = {
        "run_id": "test-run",
        "status": "error",
        "events": [
            {"type": "input_message", "content": "Hello"},
            {"type": "error", "error": "boom"},
        ],
    }
    (case_dir / "source-trace.json").write_text(json.dumps(trace))

    # Case YAML
    case = {
        "version": "0.1",
        "id": "test-case",
        "title": "Test Case",
        "source_trace": {
            "file": "source-trace.json",
            "format": "json",
            "original_status": "error",
        },
        "observed_failure": {
            "summary": "Error occurred",
            "signatures": [
                {"type": "status_is", "value": "error", "description": "Status is error"},
            ],
        },
        "desired_behavior": {
            "deterministic": [
                {"type": "status_is", "value": "success", "description": "Should succeed"},
                {"type": "final_output_exists", "value": True, "description": "Should have output"},
            ],
            "semantic": [
                {"description": "Response is helpful", "rubric": "Check helpfulness"},
            ],
        },
    }
    (case_dir / "case.yaml").write_text(yaml.dump(case))

    return case_dir


def test_load_case(example_case_dir: Path) -> None:
    case = load_case(example_case_dir / "case.yaml")
    assert case.id == "test-case"
    assert len(case.observed_failure.signatures) == 1
    assert len(case.desired_behavior.deterministic) == 2


def test_lint_valid_case(example_case_dir: Path) -> None:
    issues = lint_case(example_case_dir / "case.yaml")
    assert issues == []


def test_lint_missing_file() -> None:
    issues = lint_case(Path("/nonexistent/case.yaml"))
    assert len(issues) == 1
    assert "not found" in issues[0]


def test_lint_missing_trace(example_case_dir: Path) -> None:
    (example_case_dir / "source-trace.json").unlink()
    issues = lint_case(example_case_dir / "case.yaml")
    assert any("Source trace not found" in i for i in issues)


def _make_runner_script(tmp_path: Path, result: dict) -> Path:
    """Create a Python runner script that writes a fixed result."""
    script = tmp_path / "runner.py"
    script.write_text(f"""\
import json, os
with open(os.environ["REPLAYKIT_OUTPUT_PATH"], "w") as f:
    json.dump({json.dumps(result)}, f)
""")
    return script


def test_replay_bad_runner(example_case_dir: Path, tmp_path: Path) -> None:
    """Test replay with a runner that reproduces the failure."""
    runner_result = {
        "run_id": "bad-run",
        "status": "error",
        "final_output": "",
        "tool_calls": [],
        "errors": ["boom"],
    }
    script = _make_runner_script(tmp_path, runner_result)
    run_dir = tmp_path / "runs" / "test-run"

    result = replay(
        example_case_dir / "case.yaml",
        f"{sys.executable} {script}",
        run_dir=run_dir,
    )

    # Failure should reproduce
    assert result.failure_reproduced is True

    # Observed signature (status_is error) should match
    assert result.observed_signature_results[0].status == AssertionStatus.PASS

    # Desired assertions should fail
    assert result.desired_assertion_results[0].status == AssertionStatus.FAIL  # status not success
    assert result.desired_assertion_results[1].status == AssertionStatus.FAIL  # no output

    # Semantic checks should be needs_human
    assert result.semantic_results[0].status == AssertionStatus.NEEDS_HUMAN


def test_replay_fixed_runner(example_case_dir: Path, tmp_path: Path) -> None:
    """Test replay with a runner that fixes the issue."""
    runner_result = {
        "run_id": "fixed-run",
        "status": "success",
        "final_output": "Here is your answer.",
        "tool_calls": [],
        "errors": [],
    }
    script = _make_runner_script(tmp_path, runner_result)
    run_dir = tmp_path / "runs" / "fixed-run"

    result = replay(
        example_case_dir / "case.yaml",
        f"{sys.executable} {script}",
        run_dir=run_dir,
    )

    # Failure should NOT reproduce
    assert result.failure_reproduced is False

    # Desired assertions should pass
    assert result.desired_assertion_results[0].status == AssertionStatus.PASS  # success
    assert result.desired_assertion_results[1].status == AssertionStatus.PASS  # has output

    # Semantic still needs human
    assert result.semantic_results[0].status == AssertionStatus.NEEDS_HUMAN


def test_replay_writes_result_json(example_case_dir: Path, tmp_path: Path) -> None:
    runner_result = {
        "run_id": "r1",
        "status": "success",
        "final_output": "ok",
        "tool_calls": [],
        "errors": [],
    }
    script = _make_runner_script(tmp_path, runner_result)
    run_dir = tmp_path / "runs" / "result-test"

    replay(
        example_case_dir / "case.yaml",
        f"{sys.executable} {script}",
        run_dir=run_dir,
    )

    assert (run_dir / "result.json").exists()
    data = json.loads((run_dir / "result.json").read_text())
    assert data["case_id"] == "test-case"
