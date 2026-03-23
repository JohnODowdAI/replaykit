"""Render replay results as terminal output and markdown."""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .models import AssertionStatus, ReplayResult


def render_terminal(result: ReplayResult, console: Console | None = None) -> None:
    """Render a replay result to the terminal."""
    if console is None:
        console = Console()

    # Header
    if result.failure_reproduced is True:
        status_text = "[bold red]FAILURE REPRODUCED[/]"
    elif result.failure_reproduced is False:
        status_text = "[bold green]FAILURE NOT REPRODUCED[/]"
    else:
        status_text = "[bold yellow]INCONCLUSIVE[/]"

    console.print()
    console.print(Panel(
        f"[bold]{result.case_title}[/]\n"
        f"Case: {result.case_id} | Runner: {result.runner_cmd}\n"
        f"Result: {status_text}",
        title="ReplayKit Result",
    ))

    # Observed failure signatures
    if result.observed_signature_results:
        table = Table(title="Observed Failure Signatures")
        table.add_column("Signature", style="cyan")
        table.add_column("Status", justify="center")
        table.add_column("Detail")

        for r in result.observed_signature_results:
            status = _status_badge(r.status)
            desc = r.assertion.description or str(r.assertion.type.value)
            table.add_row(desc, status, r.message)

        console.print(table)

    # Desired assertions
    if result.desired_assertion_results:
        table = Table(title="Desired Behavior Assertions")
        table.add_column("Assertion", style="cyan")
        table.add_column("Status", justify="center")
        table.add_column("Detail")

        for r in result.desired_assertion_results:
            status = _status_badge(r.status)
            desc = r.assertion.description or str(r.assertion.type.value)
            table.add_row(desc, status, r.message)

        console.print(table)

    # Semantic checks
    if result.semantic_results:
        table = Table(title="Semantic Checks")
        table.add_column("Check", style="cyan")
        table.add_column("Status", justify="center")

        for r in result.semantic_results:
            table.add_row(r.check.description, "[yellow]NEEDS HUMAN[/]")

        console.print(table)

    # Summary line
    obs_matched = result.observed_signatures_matched
    obs_total = len(result.observed_signature_results)
    des_passed = result.desired_assertions_passed
    des_total = len(result.desired_assertion_results)
    sem_total = len(result.semantic_results)

    console.print()
    console.print(f"  Observed failure reproduced: {_bool_text(result.failure_reproduced)}")
    console.print(f"  Desired assertions: {des_passed}/{des_total} passed")
    console.print(f"  Observed signatures matched: {obs_matched}/{obs_total}")
    console.print(f"  Semantic checks needing review: {sem_total}")
    console.print()


def render_markdown(result: ReplayResult) -> str:
    """Render a replay result as markdown."""
    lines = [
        f"# ReplayKit Result: {result.case_title}",
        "",
        f"- **Case ID:** {result.case_id}",
        f"- **Runner:** `{result.runner_cmd}`",
        f"- **Timestamp:** {result.timestamp}",
        f"- **Failure Reproduced:** {_bool_plain(result.failure_reproduced)}",
        "",
    ]

    if result.observed_signature_results:
        lines.extend([
            "## Observed Failure Signatures",
            "",
            "| Signature | Status | Detail |",
            "|-----------|--------|--------|",
        ])
        for r in result.observed_signature_results:
            desc = r.assertion.description or r.assertion.type.value
            status = r.status.value.upper()
            lines.append(f"| {desc} | {status} | {r.message} |")
        lines.append("")

    if result.desired_assertion_results:
        lines.extend([
            "## Desired Behavior Assertions",
            "",
            "| Assertion | Status | Detail |",
            "|-----------|--------|--------|",
        ])
        for r in result.desired_assertion_results:
            desc = r.assertion.description or r.assertion.type.value
            status = r.status.value.upper()
            lines.append(f"| {desc} | {status} | {r.message} |")
        lines.append("")

    if result.semantic_results:
        lines.extend([
            "## Semantic Checks (Needs Human Review)",
            "",
        ])
        for r in result.semantic_results:
            lines.append(f"- **{r.check.description}**")
            if r.check.rubric:
                lines.append(f"  - Rubric: {r.check.rubric}")
        lines.append("")

    obs_matched = result.observed_signatures_matched
    obs_total = len(result.observed_signature_results)
    des_passed = result.desired_assertions_passed
    des_total = len(result.desired_assertion_results)
    sem_total = len(result.semantic_results)

    lines.extend([
        "## Summary",
        "",
        f"- Observed failure reproduced: **{_bool_plain(result.failure_reproduced)}**",
        f"- Desired assertions: **{des_passed}/{des_total}** passed",
        f"- Observed signatures matched: **{obs_matched}/{obs_total}**",
        f"- Semantic checks needing review: **{sem_total}**",
        "",
    ])

    return "\n".join(lines)


def render_result_file(result_path: Path, console: Console | None = None) -> None:
    """Load a result.json and render it."""
    data = json.loads(result_path.read_text())
    result = ReplayResult(**data)
    render_terminal(result, console)


def _status_badge(status: AssertionStatus) -> str:
    match status:
        case AssertionStatus.PASS:
            return "[green]PASS[/]"
        case AssertionStatus.FAIL:
            return "[red]FAIL[/]"
        case AssertionStatus.NEEDS_HUMAN:
            return "[yellow]NEEDS HUMAN[/]"


def _bool_text(value: bool | None) -> str:
    if value is True:
        return "[bold red]Yes[/]"
    elif value is False:
        return "[bold green]No[/]"
    return "[yellow]Inconclusive[/]"


def _bool_plain(value: bool | None) -> str:
    if value is True:
        return "Yes"
    elif value is False:
        return "No"
    return "Inconclusive"
