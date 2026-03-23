"""ReplayKit CLI."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

app = typer.Typer(
    name="replaykit",
    help="Turn failed agent traces into replayable regression cases.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def scaffold(
    trace: Path = typer.Argument(..., help="Path to a failed trace file (JSON or JSONL)"),
    out: Path = typer.Option(..., "--out", help="Output directory for the replay case"),
    case_id: str | None = typer.Option(None, "--id", help="Case ID (defaults to directory name)"),
) -> None:
    """Scaffold a replay case from a failed trace."""
    from .scaffold import scaffold_case

    if not trace.exists():
        console.print(f"[red]Trace file not found: {trace}[/]")
        raise typer.Exit(1)

    case_path = scaffold_case(trace, out, case_id)
    console.print(f"[green]Scaffolded replay case at:[/] {case_path}")
    console.print(f"  Case directory: {out}")
    console.print(f"  Edit [cyan]case.yaml[/] to refine assertions, then replay.")


@app.command()
def lint(
    case: Path = typer.Argument(..., help="Path to case.yaml"),
) -> None:
    """Validate a replay case file."""
    from .engine import lint_case

    issues = lint_case(case)
    if not issues:
        console.print(f"[green]Case is valid:[/] {case}")
    else:
        console.print(f"[red]Found {len(issues)} issue(s):[/]")
        for issue in issues:
            console.print(f"  - {issue}")
        raise typer.Exit(1)


@app.command()
def replay(
    case: Path = typer.Argument(..., help="Path to case.yaml"),
    runner_cmd: str = typer.Option(..., "--runner-cmd", help="Command to run the replay runner"),
    run_dir: Path | None = typer.Option(None, "--run-dir", help="Custom run output directory"),
) -> None:
    """Replay a case against a runner and evaluate results."""
    from .engine import replay as run_replay
    from .render import render_markdown, render_terminal

    if not case.exists():
        console.print(f"[red]Case file not found: {case}[/]")
        raise typer.Exit(1)

    result = run_replay(case, runner_cmd, run_dir)

    render_terminal(result, console)

    # Write markdown summary next to result
    if run_dir or result.timestamp:
        md_dir = run_dir or Path(".replaykit") / "runs" / f"{result.timestamp}-{result.case_id}"
        if md_dir.exists():
            md_path = md_dir / "summary.md"
            md_path.write_text(render_markdown(result))
            console.print(f"  Summary written to: {md_path}")


@app.command()
def render(
    result_path: Path = typer.Argument(..., help="Path to a result.json file"),
) -> None:
    """Render a previously saved result."""
    from .render import render_result_file

    if not result_path.exists():
        console.print(f"[red]Result file not found: {result_path}[/]")
        raise typer.Exit(1)

    render_result_file(result_path, console)


if __name__ == "__main__":
    app()
