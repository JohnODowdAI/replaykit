"""Deterministic assertion engine for ReplayKit.

Used for both observed failure signatures and desired behavior assertions.
Same vocabulary, same engine.
"""

from __future__ import annotations

from .models import (
    Assertion,
    AssertionResult,
    AssertionStatus,
    AssertionType,
    RunnerOutput,
)


def evaluate_assertion(assertion: Assertion, output: RunnerOutput) -> AssertionResult:
    """Evaluate a single assertion against runner output."""
    evaluators = {
        AssertionType.STATUS_IS: _eval_status_is,
        AssertionType.OUTPUT_CONTAINS: _eval_output_contains,
        AssertionType.OUTPUT_NOT_CONTAINS: _eval_output_not_contains,
        AssertionType.TOOL_CALLED: _eval_tool_called,
        AssertionType.TOOL_NOT_CALLED: _eval_tool_not_called,
        AssertionType.MAX_TOOL_CALLS: _eval_max_tool_calls,
        AssertionType.TOOL_SEQUENCE_CONTAINS: _eval_tool_sequence_contains,
        AssertionType.ERROR_CONTAINS: _eval_error_contains,
        AssertionType.FINAL_OUTPUT_EXISTS: _eval_final_output_exists,
    }

    evaluator = evaluators.get(assertion.type)
    if not evaluator:
        return AssertionResult(
            assertion=assertion,
            status=AssertionStatus.FAIL,
            message=f"Unknown assertion type: {assertion.type}",
        )

    return evaluator(assertion, output)


def evaluate_assertions(
    assertions: list[Assertion], output: RunnerOutput
) -> list[AssertionResult]:
    """Evaluate a list of assertions against runner output."""
    return [evaluate_assertion(a, output) for a in assertions]


def _pass(assertion: Assertion, msg: str = "") -> AssertionResult:
    return AssertionResult(assertion=assertion, status=AssertionStatus.PASS, message=msg)


def _fail(assertion: Assertion, msg: str = "") -> AssertionResult:
    return AssertionResult(assertion=assertion, status=AssertionStatus.FAIL, message=msg)


def _eval_status_is(a: Assertion, out: RunnerOutput) -> AssertionResult:
    if out.status == a.value:
        return _pass(a, f"Status is '{a.value}'")
    return _fail(a, f"Expected status '{a.value}', got '{out.status}'")


def _eval_output_contains(a: Assertion, out: RunnerOutput) -> AssertionResult:
    if a.value and a.value in out.final_output:
        return _pass(a, f"Output contains '{a.value}'")
    return _fail(a, f"Output does not contain '{a.value}'")


def _eval_output_not_contains(a: Assertion, out: RunnerOutput) -> AssertionResult:
    if a.value and a.value in out.final_output:
        return _fail(a, f"Output contains '{a.value}' (should not)")
    return _pass(a, f"Output does not contain '{a.value}'")


def _eval_tool_called(a: Assertion, out: RunnerOutput) -> AssertionResult:
    names = {tc.tool_name for tc in out.tool_calls}
    if a.value in names:
        return _pass(a, f"Tool '{a.value}' was called")
    return _fail(a, f"Tool '{a.value}' was not called")


def _eval_tool_not_called(a: Assertion, out: RunnerOutput) -> AssertionResult:
    names = {tc.tool_name for tc in out.tool_calls}
    if a.value in names:
        return _fail(a, f"Tool '{a.value}' was called (should not have been)")
    return _pass(a, f"Tool '{a.value}' was not called")


def _eval_max_tool_calls(a: Assertion, out: RunnerOutput) -> AssertionResult:
    count = len(out.tool_calls)
    max_allowed = int(a.value)
    if count <= max_allowed:
        return _pass(a, f"Tool calls ({count}) within limit ({max_allowed})")
    return _fail(a, f"Tool calls ({count}) exceed limit ({max_allowed})")


def _eval_tool_sequence_contains(a: Assertion, out: RunnerOutput) -> AssertionResult:
    sequence = [tc.tool_name for tc in out.tool_calls]
    expected = a.value if isinstance(a.value, list) else [a.value]

    # Check if expected appears as a subsequence
    idx = 0
    for tool in sequence:
        if idx < len(expected) and tool == expected[idx]:
            idx += 1
    if idx == len(expected):
        return _pass(a, f"Tool sequence contains {expected}")
    return _fail(a, f"Tool sequence {sequence} does not contain {expected}")


def _eval_error_contains(a: Assertion, out: RunnerOutput) -> AssertionResult:
    all_errors = " ".join(out.errors)
    if a.value and a.value in all_errors:
        return _pass(a, f"Errors contain '{a.value}'")
    return _fail(a, f"Errors do not contain '{a.value}'")


def _eval_final_output_exists(a: Assertion, out: RunnerOutput) -> AssertionResult:
    has_output = bool(out.final_output and out.final_output.strip())
    # value=True means "output should exist", value=False means "output should NOT exist"
    expect_exists = a.value is not False
    if has_output == expect_exists:
        if has_output:
            return _pass(a, "Final output exists")
        return _pass(a, "No final output (as expected)")
    if expect_exists:
        return _fail(a, "No final output")
    return _fail(a, "Final output exists (expected none)")
