"""Pydantic schemas for multi-agent tool outputs and operations briefs."""

from typing import Literal
from pydantic import BaseModel, Field


class ProgressFinding(BaseModel):
    """Deterministic progress status for one field assignment."""

    assignment_id: str
    area_name: str
    enumerator_name: str
    completed_households: int
    assigned_households: int
    completion_pct: float
    target_completion_pct: float
    is_delayed: bool
    summary_line: str


class ProgressAnalysisOutput(BaseModel):
    """Structured output returned by the Progress Analysis Agent."""

    overall_completion_pct: float
    total_completed_households: int
    total_assigned_households: int
    delayed_area_count: int
    findings: list[ProgressFinding]
    analyst_summary: str


class DataQualityWarning(BaseModel):
    """Single data quality anomaly detected in assignments or check-ins."""

    record_id: str
    assignment_id: str
    area_name: str
    severity: Literal["high", "medium", "low"]
    issue_type: str
    reason: str


class DataQualityOutput(BaseModel):
    """Structured output returned by the Data Quality Agent."""

    total_records_inspected: int
    warning_count: int
    warnings: list[DataQualityWarning]
    auditor_summary: str


class ReportingOutput(BaseModel):
    """Structured supervisor brief compiled by the Reporting Agent."""

    executive_summary: str
    verified_facts: list[str]
    possible_explanations: list[str]
    recommended_actions: list[str]
    supporting_record_ids: list[str]


class AgentTraceStep(BaseModel):
    """Audit log entry showing which agent executed and what it returned."""

    agent_name: str
    role: str
    status: Literal["completed", "fallback", "error"]
    duration_ms: int
    detail: str


class OperationsBriefRequest(BaseModel):
    """Request payload for invoking the Orchestrator Agent."""

    query: str = Field(
        default=(
            "Which areas are falling behind, and are there any data quality "
            "issues that supervisors should investigate?"
        ),
        min_length=3,
        max_length=1000,
    )


class OperationsBriefResponse(BaseModel):
    """Final structured operations brief returned to the Supervisor Dashboard."""

    query: str
    provider_used: Literal["gemini", "bedrock", "mock_fallback"]
    model_id: str
    fallback_reason: str | None = None
    executive_summary: str
    progress_findings: list[ProgressFinding]
    data_quality_warnings: list[DataQualityWarning]
    verified_facts: list[str]
    possible_explanations: list[str]
    recommended_actions: list[str]
    supporting_record_ids: list[str]
    execution_trace: list[AgentTraceStep]
