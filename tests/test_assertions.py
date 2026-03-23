"""Tests for the assertion engine."""

from replaykit.assertions import evaluate_assertion, evaluate_assertions
from replaykit.models import (
    Assertion,
    AssertionStatus,
    AssertionType,
    RunnerOutput,
    ToolCallRecord,
)


def _make_output(**kwargs) -> RunnerOutput:
    defaults = {
        "run_id": "test",
        "status": "success",
        "final_output": "Here is the answer.",
        "tool_calls": [],
        "errors": [],
    }
    defaults.update(kwargs)
    return RunnerOutput(**defaults)


def test_status_is_pass() -> None:
    out = _make_output(status="error")
    r = evaluate_assertion(Assertion(type=AssertionType.STATUS_IS, value="error"), out)
    assert r.status == AssertionStatus.PASS


def test_status_is_fail() -> None:
    out = _make_output(status="success")
    r = evaluate_assertion(Assertion(type=AssertionType.STATUS_IS, value="error"), out)
    assert r.status == AssertionStatus.FAIL


def test_output_contains() -> None:
    out = _make_output(final_output="The refund is $49.99")
    r = evaluate_assertion(
        Assertion(type=AssertionType.OUTPUT_CONTAINS, value="refund"), out
    )
    assert r.status == AssertionStatus.PASS


def test_output_not_contains() -> None:
    out = _make_output(final_output="The refund is $49.99")
    r = evaluate_assertion(
        Assertion(type=AssertionType.OUTPUT_NOT_CONTAINS, value="error"), out
    )
    assert r.status == AssertionStatus.PASS


def test_tool_called() -> None:
    out = _make_output(
        tool_calls=[ToolCallRecord(tool_name="search", tool_args={})]
    )
    r = evaluate_assertion(
        Assertion(type=AssertionType.TOOL_CALLED, value="search"), out
    )
    assert r.status == AssertionStatus.PASS


def test_tool_not_called() -> None:
    out = _make_output(tool_calls=[])
    r = evaluate_assertion(
        Assertion(type=AssertionType.TOOL_NOT_CALLED, value="delete_user"), out
    )
    assert r.status == AssertionStatus.PASS


def test_max_tool_calls_pass() -> None:
    out = _make_output(
        tool_calls=[ToolCallRecord(tool_name="a") for _ in range(3)]
    )
    r = evaluate_assertion(
        Assertion(type=AssertionType.MAX_TOOL_CALLS, value=5), out
    )
    assert r.status == AssertionStatus.PASS


def test_max_tool_calls_fail() -> None:
    out = _make_output(
        tool_calls=[ToolCallRecord(tool_name="a") for _ in range(10)]
    )
    r = evaluate_assertion(
        Assertion(type=AssertionType.MAX_TOOL_CALLS, value=5), out
    )
    assert r.status == AssertionStatus.FAIL


def test_tool_sequence_contains() -> None:
    out = _make_output(
        tool_calls=[
            ToolCallRecord(tool_name="a"),
            ToolCallRecord(tool_name="b"),
            ToolCallRecord(tool_name="c"),
        ]
    )
    r = evaluate_assertion(
        Assertion(type=AssertionType.TOOL_SEQUENCE_CONTAINS, value=["a", "c"]), out
    )
    assert r.status == AssertionStatus.PASS


def test_error_contains() -> None:
    out = _make_output(errors=["timeout exceeded", "retry failed"])
    r = evaluate_assertion(
        Assertion(type=AssertionType.ERROR_CONTAINS, value="timeout"), out
    )
    assert r.status == AssertionStatus.PASS


def test_final_output_exists_pass() -> None:
    out = _make_output(final_output="Answer here")
    r = evaluate_assertion(
        Assertion(type=AssertionType.FINAL_OUTPUT_EXISTS, value=True), out
    )
    assert r.status == AssertionStatus.PASS


def test_final_output_exists_fail() -> None:
    out = _make_output(final_output="")
    r = evaluate_assertion(
        Assertion(type=AssertionType.FINAL_OUTPUT_EXISTS, value=True), out
    )
    assert r.status == AssertionStatus.FAIL


def test_evaluate_multiple_assertions() -> None:
    out = _make_output(
        status="error",
        final_output="",
        errors=["Max tool call limit exceeded"],
    )
    assertions = [
        Assertion(type=AssertionType.STATUS_IS, value="error"),
        Assertion(type=AssertionType.FINAL_OUTPUT_EXISTS, value=True),
        Assertion(type=AssertionType.ERROR_CONTAINS, value="Max tool call"),
    ]
    results = evaluate_assertions(assertions, out)
    assert results[0].status == AssertionStatus.PASS  # status is error
    assert results[1].status == AssertionStatus.FAIL  # no final output
    assert results[2].status == AssertionStatus.PASS  # error contains text
