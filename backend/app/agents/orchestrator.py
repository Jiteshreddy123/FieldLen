"""Strands multi-agent orchestration for FieldLens.

Architecture:
1. OrchestratorAgent (coordinates specialist agents via Agents-as-Tools)
2. ProgressAnalysisAgent (uses fetch_progress_metrics Python tool)
3. DataQualityAgent (uses audit_field_records Python tool)
4. ReportingAgent (synthesizes verified facts vs hypotheses & follow-up actions)

If LLM credentials are missing or the provider call fails, a deterministic
fallback pipeline runs the exact same Python tools and returns a structured brief
with an explicit fallback_reason.
"""

import json
import logging
import time
from typing import Any

from strands import Agent, tool

from app.agents.model_provider import build_strands_model
from app.agents.schemas import (
    AgentTraceStep,
    DataQualityOutput,
    DataQualityWarning,
    OperationsBriefResponse,
    ProgressAnalysisOutput,
    ProgressFinding,
    ReportingOutput,
)
from app.agents.tools import (
    audit_field_records,
    compute_data_quality_audit,
    compute_progress_metrics,
    fetch_progress_metrics,
)
from app.config import Settings

logger = logging.getLogger("fieldlens.agents")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)


PROGRESS_SYSTEM_PROMPT = """You are the FieldLens Progress Analysis Agent.
Your job is to evaluate household survey completion across field areas.

Rules:
1. ALWAYS call the `fetch_progress_metrics` tool before answering.
2. NEVER invent, round differently, or guess numbers—use only values returned by the tool.
3. Highlight delayed areas with their assignment IDs, completed vs assigned counts, percentage, and target.
4. Return a concise analyst_summary grounded strictly in the tool output."""

QUALITY_SYSTEM_PROMPT = """You are the FieldLens Data Quality Agent.
Your job is to audit field records for anomalies without modifying any records.

Rules:
1. ALWAYS call the `audit_field_records` tool before answering.
2. NEVER invent record IDs or warnings—report only findings returned by the tool.
3. Clearly identify missing notes, impossible counts (completed > assigned), mismatched totals, and progress regressions.
4. Return a concise auditor_summary grounded strictly in the tool output."""

REPORTING_SYSTEM_PROMPT = """You are the FieldLens Reporting Agent.
You receive structured findings from ProgressAnalysisAgent and DataQualityAgent and compile a concise supervisor brief.

Rules:
1. Separate VERIFIED FACTS (with exact record IDs like ASN-102 or CHK-206) from POSSIBLE EXPLANATIONS (hypotheses).
2. Prefix every item in `possible_explanations` with "Hypothesis:" so supervisors never confuse speculation with verified data.
3. Include specific `supporting_record_ids` referenced in the findings.
4. Suggest concrete, non-destructive `recommended_actions` for supervisors (do not claim any action was executed)."""

ORCHESTRATOR_SYSTEM_PROMPT = """You are the FieldLens Orchestrator Agent.
You coordinate three specialist agents to answer the supervisor's operational request.

Execution sequence:
1. Invoke `run_progress_analysis_agent` to evaluate area progress and delays.
2. Invoke `run_data_quality_agent` to audit field records for anomalies.
3. Invoke `run_reporting_agent` after steps 1 and 2 finish so it compiles verified facts, hypotheses, and recommended actions.
4. Provide a concise final synthesis referencing the specialist findings.

Do not invent metrics or bypass the specialist agents."""


def _run_deterministic_fallback(
    query: str,
    settings: Settings,
    fallback_reason: str,
    prior_trace: list[AgentTraceStep] | None = None,
) -> OperationsBriefResponse:
    """Run deterministic Python tools directly when no live LLM is available."""
    trace = list(prior_trace or [])

    t0 = time.perf_counter()
    progress_raw = compute_progress_metrics(settings)
    progress_findings = [ProgressFinding(**f) for f in progress_raw["findings"]]
    trace.append(
        AgentTraceStep(
            agent_name="ProgressAnalysisAgent",
            role="Deterministic fallback progress analysis",
            status="fallback",
            duration_ms=int((time.perf_counter() - t0) * 1000),
            detail=f"Evaluated {len(progress_findings)} assignments; {progress_raw['delayed_area_count']} delayed.",
        )
    )

    t1 = time.perf_counter()
    quality_raw = compute_data_quality_audit(settings)
    quality_warnings = [DataQualityWarning(**w) for w in quality_raw["warnings"]]
    trace.append(
        AgentTraceStep(
            agent_name="DataQualityAgent",
            role="Deterministic fallback data quality audit",
            status="fallback",
            duration_ms=int((time.perf_counter() - t1) * 1000),
            detail=f"Inspected {quality_raw['total_records_inspected']} records; flagged {len(quality_warnings)} warnings.",
        )
    )

    t2 = time.perf_counter()
    delayed = [f for f in progress_findings if f.is_delayed]
    verified_facts = [
        f"[{f.assignment_id}] {f.area_name}: {f.completed_households}/{f.assigned_households} households ({f.completion_pct}% vs {f.target_completion_pct}% target)."
        for f in delayed
    ] + [f"[{w.record_id}] {w.reason}" for w in quality_warnings]

    possible_explanations = []
    if any(w.issue_type == "completed_exceeds_assigned" for w in quality_warnings):
        possible_explanations.append(
            "Hypothesis: Over-target counts (e.g., completed > assigned) may reflect unrecorded boundary expansion or a data-entry typo."
        )
    if any(w.issue_type == "missing_notes" for w in quality_warnings):
        possible_explanations.append(
            "Hypothesis: Missing field notes on delayed areas may indicate connectivity drops or rushed check-ins in the field."
        )
    if any(w.issue_type == "progress_regression" for w in quality_warnings):
        possible_explanations.append(
            "Hypothesis: Progress count drops between check-ins may indicate duplicate households were later removed after a recount."
        )
    if not possible_explanations:
        possible_explanations.append(
            "Hypothesis: Delayed areas may require additional enumerator capacity or supervisor follow-up."
        )

    recommended_actions = [
        f"Verify household roster and check-in counts for delayed areas ({', '.join(f.assignment_id for f in delayed) or 'none'}).",
        *[
            f"Review record {w.record_id} ({w.area_name}) with its enumerator before finalizing summary totals."
            for w in quality_warnings[:4]
        ],
    ]

    record_ids = sorted(
        {f.assignment_id for f in delayed}
        | {w.record_id for w in quality_warnings}
        | {w.assignment_id for w in quality_warnings}
    )

    exec_summary = (
        f"Overall completion is {progress_raw['overall_completion_pct']}% "
        f"({progress_raw['total_completed_households']}/{progress_raw['total_assigned_households']} households). "
        f"{len(delayed)} area(s) are behind target and {len(quality_warnings)} data quality warning(s) require supervisor review."
    )

    trace.append(
        AgentTraceStep(
            agent_name="ReportingAgent",
            role="Deterministic fallback brief compiler",
            status="fallback",
            duration_ms=int((time.perf_counter() - t2) * 1000),
            detail="Compiled verified facts, hypotheses, and non-destructive recommendations.",
        )
    )

    return OperationsBriefResponse(
        query=query,
        provider_used="mock_fallback",
        model_id="deterministic-fallback",
        fallback_reason=fallback_reason,
        executive_summary=exec_summary,
        progress_findings=progress_findings,
        data_quality_warnings=quality_warnings,
        verified_facts=verified_facts,
        possible_explanations=possible_explanations,
        recommended_actions=recommended_actions,
        supporting_record_ids=record_ids,
        execution_trace=trace,
    )


def generate_operations_brief(query: str, settings: Settings) -> OperationsBriefResponse:
    """Execute the Strands Orchestrator + 3 specialist agents (with safe fallback)."""
    selection = build_strands_model(settings)
    if selection.model is None:
        logger.info("Running deterministic fallback: %s", selection.fallback_reason)
        return _run_deterministic_fallback(
            query=query,
            settings=settings,
            fallback_reason=selection.fallback_reason or "Mock mode enabled.",
        )

    model = selection.model
    trace: list[AgentTraceStep] = []
    state: dict[str, Any] = {
        "progress_output": None,
        "quality_output": None,
        "reporting_output": None,
    }

    # --- Specialist Agent 2: Progress Analysis Agent ---
    progress_agent = Agent(
        name="ProgressAnalysisAgent",
        model=model,
        tools=[fetch_progress_metrics],
        system_prompt=PROGRESS_SYSTEM_PROMPT,
        callback_handler=None,
    )

    # --- Specialist Agent 3: Data Quality Agent ---
    quality_agent = Agent(
        name="DataQualityAgent",
        model=model,
        tools=[audit_field_records],
        system_prompt=QUALITY_SYSTEM_PROMPT,
        callback_handler=None,
    )

    # --- Specialist Agent 4: Reporting Agent ---
    reporting_agent = Agent(
        name="ReportingAgent",
        model=model,
        tools=[],
        system_prompt=REPORTING_SYSTEM_PROMPT,
        callback_handler=None,
    )

    @tool
    def run_progress_analysis_agent(focus_question: str) -> str:
        """Invoke the Progress Analysis specialist agent to calculate area completion and identify delays."""
        logger.info("[Orchestrator -> ProgressAnalysisAgent] Invoking specialist...")
        start = time.perf_counter()
        result = progress_agent(
            f"Analyze field assignment progress for this request: {focus_question}",
            structured_output_model=ProgressAnalysisOutput,
        )
        structured = result.structured_output
        if not isinstance(structured, ProgressAnalysisOutput):
            raise RuntimeError("ProgressAnalysisAgent did not return structured output.")
        state["progress_output"] = structured
        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "[ProgressAnalysisAgent] Completed in %dms (%d delayed areas)",
            duration_ms,
            structured.delayed_area_count,
        )
        trace.append(
            AgentTraceStep(
                agent_name="ProgressAnalysisAgent",
                role="Area progress & target evaluation",
                status="completed",
                duration_ms=duration_ms,
                detail=f"Overall {structured.overall_completion_pct}%; {structured.delayed_area_count} delayed area(s).",
            )
        )
        return structured.model_dump_json()

    @tool
    def run_data_quality_agent(focus_question: str) -> str:
        """Invoke the Data Quality specialist agent to inspect records for anomalies and missing fields."""
        logger.info("[Orchestrator -> DataQualityAgent] Invoking specialist...")
        start = time.perf_counter()
        result = quality_agent(
            f"Audit all field assignments and check-ins for this request: {focus_question}",
            structured_output_model=DataQualityOutput,
        )
        structured = result.structured_output
        if not isinstance(structured, DataQualityOutput):
            raise RuntimeError("DataQualityAgent did not return structured output.")
        state["quality_output"] = structured
        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "[DataQualityAgent] Completed in %dms (%d warnings)",
            duration_ms,
            structured.warning_count,
        )
        trace.append(
            AgentTraceStep(
                agent_name="DataQualityAgent",
                role="Record integrity & anomaly audit",
                status="completed",
                duration_ms=duration_ms,
                detail=f"Inspected {structured.total_records_inspected} records; {structured.warning_count} warning(s).",
            )
        )
        return structured.model_dump_json()

    @tool
    def run_reporting_agent(supervisor_query: str) -> str:
        """Invoke the Reporting specialist agent to synthesize Progress and Data Quality outputs into a supervisor brief."""
        logger.info("[Orchestrator -> ReportingAgent] Invoking specialist...")
        start = time.perf_counter()
        progress_out: ProgressAnalysisOutput | None = state.get("progress_output")
        quality_out: DataQualityOutput | None = state.get("quality_output")
        if progress_out is None or quality_out is None:
            return json.dumps(
                {
                    "error": "Both run_progress_analysis_agent and run_data_quality_agent must run before ReportingAgent."
                }
            )

        prompt = (
            f"Supervisor Query: {supervisor_query}\n\n"
            f"Progress Analysis Findings:\n{progress_out.model_dump_json(indent=2)}\n\n"
            f"Data Quality Findings:\n{quality_out.model_dump_json(indent=2)}\n\n"
            "Compile the structured supervisor brief."
        )
        result = reporting_agent(prompt, structured_output_model=ReportingOutput)
        structured = result.structured_output
        if not isinstance(structured, ReportingOutput):
            raise RuntimeError("ReportingAgent did not return structured output.")
        state["reporting_output"] = structured
        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info("[ReportingAgent] Completed in %dms", duration_ms)
        trace.append(
            AgentTraceStep(
                agent_name="ReportingAgent",
                role="Evidence-backed supervisor brief synthesis",
                status="completed",
                duration_ms=duration_ms,
                detail=f"Compiled {len(structured.verified_facts)} verified fact(s) and {len(structured.recommended_actions)} action(s).",
            )
        )
        return structured.model_dump_json()

    # --- Agent 1: Orchestrator Agent ---
    orchestrator = Agent(
        name="OrchestratorAgent",
        model=model,
        tools=[
            run_progress_analysis_agent,
            run_data_quality_agent,
            run_reporting_agent,
        ],
        system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
        callback_handler=None,
    )

    try:
        logger.info(
            "[OrchestratorAgent] Starting brief generation via %s (%s)",
            selection.provider_name,
            selection.model_id,
        )
        orch_start = time.perf_counter()
        orch_result = orchestrator(query)
        orch_ms = int((time.perf_counter() - orch_start) * 1000)

        progress_out: ProgressAnalysisOutput | None = state.get("progress_output")
        quality_out: DataQualityOutput | None = state.get("quality_output")
        reporting_out: ReportingOutput | None = state.get("reporting_output")

        if progress_out is None or quality_out is None or reporting_out is None:
            raise RuntimeError(
                "Orchestrator did not complete all three specialist agent calls."
            )

        trace.insert(
            0,
            AgentTraceStep(
                agent_name="OrchestratorAgent",
                role="Multi-agent workflow coordinator",
                status="completed",
                duration_ms=orch_ms,
                detail=f"Coordinated 3 specialist agents via {selection.provider_name}.",
            ),
        )
        logger.info("[OrchestratorAgent] Finished in %dms", orch_ms)

        return OperationsBriefResponse(
            query=query,
            provider_used=selection.provider_name,  # type: ignore[arg-type]
            model_id=selection.model_id,
            fallback_reason=None,
            executive_summary=reporting_out.executive_summary or str(orch_result),
            progress_findings=progress_out.findings,
            data_quality_warnings=quality_out.warnings,
            verified_facts=reporting_out.verified_facts,
            possible_explanations=reporting_out.possible_explanations,
            recommended_actions=reporting_out.recommended_actions,
            supporting_record_ids=reporting_out.supporting_record_ids,
            execution_trace=trace,
        )

    except Exception as exc:
        logger.warning(
            "Strands LLM execution failed (%s); falling back to deterministic pipeline.",
            exc,
        )
        return _run_deterministic_fallback(
            query=query,
            settings=settings,
            fallback_reason=f"LLM execution failed ({exc}); returned deterministic fallback brief.",
            prior_trace=trace,
        )
