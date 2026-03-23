"""Core domain models for ReplayKit."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# --- Trace Models ---


class EventType(str, Enum):
    INPUT_MESSAGE = "input_message"
    ASSISTANT_MESSAGE = "assistant_message"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    ERROR = "error"
    FINAL_OUTPUT = "final_output"


class TraceEvent(BaseModel):
    sequence: int
    event_type: EventType
    timestamp: datetime | None = None
    content: str = ""
    tool_name: str | None = None
    tool_args: dict[str, Any] | None = None
    tool_output: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TraceRun(BaseModel):
    run_id: str
    status: str  # "success", "error", "timeout", etc.
    events: list[TraceEvent]
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def tool_calls(self) -> list[TraceEvent]:
        return [e for e in self.events if e.event_type == EventType.TOOL_CALL]

    @property
    def errors(self) -> list[TraceEvent]:
        return [e for e in self.events if e.event_type == EventType.ERROR]

    @property
    def final_output(self) -> TraceEvent | None:
        outputs = [e for e in self.events if e.event_type == EventType.FINAL_OUTPUT]
        return outputs[-1] if outputs else None


# --- Assertion Models ---


class AssertionType(str, Enum):
    STATUS_IS = "status_is"
    OUTPUT_CONTAINS = "output_contains"
    OUTPUT_NOT_CONTAINS = "output_not_contains"
    TOOL_CALLED = "tool_called"
    TOOL_NOT_CALLED = "tool_not_called"
    MAX_TOOL_CALLS = "max_tool_calls"
    TOOL_SEQUENCE_CONTAINS = "tool_sequence_contains"
    ERROR_CONTAINS = "error_contains"
    FINAL_OUTPUT_EXISTS = "final_output_exists"


class Assertion(BaseModel):
    type: AssertionType
    value: Any = None
    description: str = ""


class SemanticCheck(BaseModel):
    description: str
    rubric: str = ""
    evidence_from: str = ""  # e.g. "final_output", "tool_calls"


# --- Case Models ---


class SourceTrace(BaseModel):
    file: str
    format: str = "json"  # "json" or "jsonl"
    original_status: str = ""


class Scenario(BaseModel):
    initial_messages: list[dict[str, str]] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)


class Fixture(BaseModel):
    name: str
    file: str
    description: str = ""


class ObservedFailure(BaseModel):
    summary: str
    signatures: list[Assertion] = Field(default_factory=list)


class DesiredBehavior(BaseModel):
    deterministic: list[Assertion] = Field(default_factory=list)
    semantic: list[SemanticCheck] = Field(default_factory=list)


class RunnerConfig(BaseModel):
    mode: str = "subprocess"
    default_cmd: str | None = None


class ReplayCase(BaseModel):
    version: str = "0.1"
    id: str
    title: str
    source_trace: SourceTrace
    scenario: Scenario = Field(default_factory=Scenario)
    fixtures: list[Fixture] = Field(default_factory=list)
    observed_failure: ObservedFailure
    desired_behavior: DesiredBehavior = Field(default_factory=DesiredBehavior)
    runner: RunnerConfig = Field(default_factory=RunnerConfig)
    notes: str = ""


# --- Runner Output Models ---


class ToolCallRecord(BaseModel):
    tool_name: str
    tool_args: dict[str, Any] = Field(default_factory=dict)
    tool_output: str = ""


class RunnerOutput(BaseModel):
    run_id: str
    status: str  # "success", "error", "timeout"
    final_output: str = ""
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


# --- Result Models ---


class AssertionStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    NEEDS_HUMAN = "needs_human"


class AssertionResult(BaseModel):
    assertion: Assertion
    status: AssertionStatus
    message: str = ""


class SemanticResult(BaseModel):
    check: SemanticCheck
    status: AssertionStatus = AssertionStatus.NEEDS_HUMAN
    message: str = "Requires human review"


class ReplayResult(BaseModel):
    case_id: str
    case_title: str
    runner_cmd: str
    timestamp: str
    failure_reproduced: bool | None = None
    observed_signature_results: list[AssertionResult] = Field(default_factory=list)
    desired_assertion_results: list[AssertionResult] = Field(default_factory=list)
    semantic_results: list[SemanticResult] = Field(default_factory=list)
    runner_output: RunnerOutput | None = None
    summary: str = ""

    @property
    def observed_signatures_matched(self) -> int:
        return sum(1 for r in self.observed_signature_results if r.status == AssertionStatus.PASS)

    @property
    def desired_assertions_passed(self) -> int:
        return sum(1 for r in self.desired_assertion_results if r.status == AssertionStatus.PASS)
