"""Scaffold a replay case directory from a failed trace."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import yaml

from .loader import load_trace
from .models import (
    Assertion,
    AssertionType,
    DesiredBehavior,
    EventType,
    ObservedFailure,
    ReplayCase,
    Scenario,
    SemanticCheck,
    SourceTrace,
    TraceRun,
)


def scaffold_case(trace_path: Path, output_dir: Path, case_id: str | None = None) -> Path:
    """Scaffold a replay case directory from a trace file."""
    trace = load_trace(trace_path)

    if case_id is None:
        case_id = output_dir.name

    output_dir.mkdir(parents=True, exist_ok=True)

    # Copy source trace
    dest_trace = output_dir / f"source-trace{trace_path.suffix}"
    shutil.copy2(trace_path, dest_trace)

    # Create fixtures dir
    fixtures_dir = output_dir / "fixtures"
    fixtures_dir.mkdir(exist_ok=True)

    # Build the case
    case = _build_case(trace, case_id, dest_trace.name, trace_path.suffix.lstrip("."))

    # Write case.yaml
    case_path = output_dir / "case.yaml"
    case_dict = case.model_dump(mode="json")
    case_path.write_text(yaml.dump(case_dict, default_flow_style=False, sort_keys=False))

    # Write timeline notes
    notes_path = output_dir / "notes.md"
    notes_path.write_text(_generate_notes(trace, case))

    return case_path


def _build_case(trace: TraceRun, case_id: str, trace_file: str, fmt: str) -> ReplayCase:
    """Build a ReplayCase from a normalized trace."""
    observed = _infer_observed_failure(trace)
    desired = _infer_desired_behavior(trace)
    scenario = _extract_scenario(trace)

    title = f"Replay case: {case_id}"
    if observed.summary:
        title = observed.summary

    return ReplayCase(
        id=case_id,
        title=title,
        source_trace=SourceTrace(
            file=trace_file,
            format=fmt,
            original_status=trace.status,
        ),
        scenario=scenario,
        observed_failure=observed,
        desired_behavior=desired,
    )


def _infer_observed_failure(trace: TraceRun) -> ObservedFailure:
    """Infer observed failure signatures from the trace."""
    signatures: list[Assertion] = []
    summary_parts: list[str] = []

    # Status-based signature
    if trace.status in ("error", "timeout", "failed"):
        signatures.append(Assertion(
            type=AssertionType.STATUS_IS,
            value=trace.status,
            description=f"Original run ended with status: {trace.status}",
        ))
        summary_parts.append(f"Run ended with {trace.status}")

    # Repeated tool calls
    tool_names = [e.tool_name for e in trace.tool_calls if e.tool_name]
    if tool_names:
        counts = Counter(tool_names)
        for tool, count in counts.items():
            if count >= 3:
                signatures.append(Assertion(
                    type=AssertionType.MAX_TOOL_CALLS,
                    value=count,
                    description=f"Tool '{tool}' was called {count} times (possible loop)",
                ))
                summary_parts.append(f"Tool '{tool}' called {count} times")

    # Missing final output
    if not trace.final_output:
        signatures.append(Assertion(
            type=AssertionType.FINAL_OUTPUT_EXISTS,
            value=False,
            description="No final output was produced",
        ))
        summary_parts.append("No final output")

    # Error content
    for err_event in trace.errors:
        if err_event.error:
            signatures.append(Assertion(
                type=AssertionType.ERROR_CONTAINS,
                value=err_event.error[:100],
                description=f"Error: {err_event.error[:100]}",
            ))
            summary_parts.append(f"Error: {err_event.error[:80]}")
            break  # One error signature is enough for scaffolding

    summary = "; ".join(summary_parts) if summary_parts else "Unknown failure"

    return ObservedFailure(summary=summary, signatures=signatures)


def _infer_desired_behavior(trace: TraceRun) -> DesiredBehavior:
    """Infer desired behavior — inverse of observed failures + semantic placeholders."""
    deterministic: list[Assertion] = []
    semantic: list[SemanticCheck] = []

    # If it errored, we want success
    if trace.status in ("error", "timeout", "failed"):
        deterministic.append(Assertion(
            type=AssertionType.STATUS_IS,
            value="success",
            description="Run should complete successfully",
        ))

    # If no final output, we want one
    if not trace.final_output:
        deterministic.append(Assertion(
            type=AssertionType.FINAL_OUTPUT_EXISTS,
            value=True,
            description="Should produce a final output",
        ))

    # Suggest a reasonable tool call limit
    tool_count = len(trace.tool_calls)
    if tool_count > 3:
        reasonable_limit = max(3, tool_count // 2)
        deterministic.append(Assertion(
            type=AssertionType.MAX_TOOL_CALLS,
            value=reasonable_limit,
            description=f"Should use at most {reasonable_limit} tool calls (original used {tool_count})",
        ))

    # Add a semantic check placeholder
    semantic.append(SemanticCheck(
        description="Response addresses the user's original question correctly",
        rubric="Check that the final output provides a relevant, accurate answer",
        evidence_from="final_output",
    ))

    return DesiredBehavior(deterministic=deterministic, semantic=semantic)


def _extract_scenario(trace: TraceRun) -> Scenario:
    """Extract scenario inputs from the trace."""
    messages = []
    for event in trace.events:
        if event.event_type == EventType.INPUT_MESSAGE:
            messages.append({"role": "user", "content": event.content})
            break  # Just the first input for the scenario
    return Scenario(initial_messages=messages)


def _generate_notes(trace: TraceRun, case: ReplayCase) -> str:
    """Generate a markdown timeline/notes file."""
    lines = [
        f"# {case.title}",
        "",
        f"**Case ID:** {case.id}",
        f"**Original Status:** {trace.status}",
        f"**Total Events:** {len(trace.events)}",
        f"**Tool Calls:** {len(trace.tool_calls)}",
        f"**Errors:** {len(trace.errors)}",
        "",
        "## Observed Failure",
        "",
        case.observed_failure.summary,
        "",
        "## Event Timeline",
        "",
    ]

    for event in trace.events:
        ts = f" [{event.timestamp}]" if event.timestamp else ""
        match event.event_type:
            case EventType.INPUT_MESSAGE:
                lines.append(f"1. **Input**{ts}: {event.content[:120]}")
            case EventType.ASSISTANT_MESSAGE:
                lines.append(f"1. **Assistant**{ts}: {event.content[:120]}")
            case EventType.TOOL_CALL:
                args_str = json.dumps(event.tool_args)[:80] if event.tool_args else ""
                lines.append(f"1. **Tool Call**{ts}: `{event.tool_name}({args_str})`")
            case EventType.TOOL_RESULT:
                output_str = (event.tool_output or "")[:80]
                lines.append(f"1. **Tool Result**{ts}: {output_str}")
            case EventType.ERROR:
                lines.append(f"1. **ERROR**{ts}: {event.error or event.content}")
            case EventType.FINAL_OUTPUT:
                lines.append(f"1. **Final Output**{ts}: {event.content[:120]}")

    lines.extend([
        "",
        "## Notes",
        "",
        "_Add investigation notes here._",
        "",
    ])

    return "\n".join(lines)
