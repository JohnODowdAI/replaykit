"""Replay engine: run a case against a runner and evaluate results."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .assertions import evaluate_assertions
from .models import (
    Assertion,
    AssertionResult,
    AssertionStatus,
    ReplayCase,
    ReplayResult,
    RunnerOutput,
    SemanticCheck,
    SemanticResult,
)


def load_case(case_path: Path) -> ReplayCase:
    """Load and validate a replay case from a YAML file."""
    data = yaml.safe_load(case_path.read_text())
    return ReplayCase(**data)


def lint_case(case_path: Path) -> list[str]:
    """Validate a case file and return a list of issues."""
    issues: list[str] = []

    if not case_path.exists():
        return [f"Case file not found: {case_path}"]

    try:
        data = yaml.safe_load(case_path.read_text())
    except yaml.YAMLError as e:
        return [f"Invalid YAML: {e}"]

    if not isinstance(data, dict):
        return ["Case file must be a YAML mapping"]

    try:
        case = ReplayCase(**data)
    except Exception as e:
        return [f"Schema validation failed: {e}"]

    # Check source trace exists
    case_dir = case_path.parent
    trace_path = case_dir / case.source_trace.file
    if not trace_path.exists():
        issues.append(f"Source trace not found: {trace_path}")

    # Check for empty observed failure
    if not case.observed_failure.signatures:
        issues.append("No observed failure signatures defined")

    # Check for empty desired behavior
    if not case.desired_behavior.deterministic and not case.desired_behavior.semantic:
        issues.append("No desired behavior assertions defined")

    # Check assertions have values
    for sig in case.observed_failure.signatures:
        if sig.value is None and sig.type not in (
            "final_output_exists",
        ):
            issues.append(f"Observed signature '{sig.type}' has no value")

    return issues


def replay(
    case_path: Path,
    runner_cmd: str,
    run_dir: Path | None = None,
) -> ReplayResult:
    """Execute a replay case against a runner command."""
    case = load_case(case_path)
    case_dir = case_path.parent

    # Create run directory
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if run_dir is None:
        run_dir = Path(".replaykit") / "runs" / f"{timestamp}-{case.id}"
    run_dir.mkdir(parents=True, exist_ok=True)

    # Copy case snapshot into run dir
    snapshot_dir = run_dir / "case-snapshot"
    shutil.copytree(case_dir, snapshot_dir, dirs_exist_ok=True)

    # Prepare runner output path
    output_path = run_dir / "runner-output.json"
    trace_path = case_dir / case.source_trace.file
    fixtures_dir = case_dir / "fixtures"

    # Set up environment for runner
    env = os.environ.copy()
    env["REPLAYKIT_CASE_PATH"] = str(case_path.resolve())
    env["REPLAYKIT_OUTPUT_PATH"] = str(output_path.resolve())
    env["REPLAYKIT_FIXTURES_DIR"] = str(fixtures_dir.resolve())
    env["REPLAYKIT_SOURCE_TRACE_PATH"] = str(trace_path.resolve())

    # Run the runner
    stdout_path = run_dir / "stdout.log"
    stderr_path = run_dir / "stderr.log"

    try:
        result = subprocess.run(
            runner_cmd,
            shell=True,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=None,  # Use caller's working directory
        )
        stdout_path.write_text(result.stdout)
        stderr_path.write_text(result.stderr)

        if result.returncode != 0 and not output_path.exists():
            return _error_result(
                case, runner_cmd, timestamp,
                f"Runner exited with code {result.returncode}:\n{result.stderr[:500]}",
            )

    except subprocess.TimeoutExpired:
        return _error_result(case, runner_cmd, timestamp, "Runner timed out after 120s")
    except Exception as e:
        return _error_result(case, runner_cmd, timestamp, f"Runner failed: {e}")

    # Load runner output
    if not output_path.exists():
        return _error_result(case, runner_cmd, timestamp, "Runner did not write output file")

    try:
        output_data = json.loads(output_path.read_text())
        runner_output = RunnerOutput(**output_data)
    except Exception as e:
        return _error_result(case, runner_cmd, timestamp, f"Invalid runner output: {e}")

    # Evaluate observed failure signatures
    observed_results = evaluate_assertions(
        case.observed_failure.signatures, runner_output
    )

    # Evaluate desired assertions
    desired_results = evaluate_assertions(
        case.desired_behavior.deterministic, runner_output
    )

    # Evaluate semantic checks
    semantic_results = [
        SemanticResult(check=check)
        for check in case.desired_behavior.semantic
    ]

    # Determine if failure reproduced
    failure_reproduced = all(
        r.status == AssertionStatus.PASS for r in observed_results
    ) if observed_results else None

    replay_result = ReplayResult(
        case_id=case.id,
        case_title=case.title,
        runner_cmd=runner_cmd,
        timestamp=timestamp,
        failure_reproduced=failure_reproduced,
        observed_signature_results=observed_results,
        desired_assertion_results=desired_results,
        semantic_results=semantic_results,
        runner_output=runner_output,
    )

    # Write result
    result_path = run_dir / "result.json"
    result_path.write_text(replay_result.model_dump_json(indent=2))

    return replay_result


def _error_result(
    case: ReplayCase, runner_cmd: str, timestamp: str, error_msg: str
) -> ReplayResult:
    """Create a result for when the runner itself fails."""
    return ReplayResult(
        case_id=case.id,
        case_title=case.title,
        runner_cmd=runner_cmd,
        timestamp=timestamp,
        failure_reproduced=None,
        summary=f"Runner error: {error_msg}",
    )
