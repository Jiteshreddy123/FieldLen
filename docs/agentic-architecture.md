# FieldLens Agentic Architecture

This document details the multi-agent architecture inside `backend/app/agents/`, powered by **Strands Agents** and backed by real **SQLite + FTS5** persistence.

---

## Multi-Agent Architecture Diagram

```mermaid
flowchart TD
    UI["Supervisor Dashboard (Next.js)"] -->|"POST /api/agents/brief"| API["FastAPI Backend"]
    API --> ORCH["Agent 1: OrchestratorAgent (Strands)"]

    ORCH -->|"1. run_progress_analysis_agent"| PA["Agent 2: ProgressAnalysisAgent"]
    ORCH -->|"2. run_data_quality_agent"| DQ["Agent 3: DataQualityAgent"]
    ORCH -->|"3. run_reporting_agent"| REP["Agent 4: ReportingAgent"]

    PA -->|"Tool: fetch_progress_metrics()"| DB["SQLiteFieldStore (fieldlens.db)"]
    DQ -->|"Tool: audit_field_records()"| DB

    ORCH --> MP["Model Provider (GeminiModel / Deterministic Fallback)"]
    PA --> MP
    DQ --> MP
    REP --> MP
```

---

## Agent Responsibilities

1. **OrchestratorAgent (`backend/app/agents/orchestrator.py`):** Coordinates sequential specialist execution (`ProgressAnalysisAgent` → `DataQualityAgent` → `ReportingAgent`) using Strands Agents-as-Tools and records per-agent timings in `execution_trace`.
2. **ProgressAnalysisAgent:** Calls `fetch_progress_metrics()` (`backend/app/agents/tools.py`) to compute exact completion percentages and flag delayed areas (`ASN-102`, `ASN-104`).
3. **DataQualityAgent:** Calls read-only `audit_field_records()` to detect impossible counts (`CHK-206`: 68 > 60), missing notes (`CHK-203`), mismatched totals (`CHK-201`), and progress regressions (`CHK-202`).
4. **ReportingAgent:** Compiles verified facts (with exact record IDs) separately from `Hypothesis:` explanations and non-destructive follow-up actions.

---

## Agent Delegation Sequence

```mermaid
sequenceDiagram
    participant Sup as Supervisor UI
    participant Orch as OrchestratorAgent
    participant Prog as ProgressAnalysisAgent
    participant Qual as DataQualityAgent
    participant Rep as ReportingAgent
    participant DB as SQLite (fieldlens.db)

    Sup->>Orch: POST /api/agents/brief (query)
    Orch->>Prog: run_progress_analysis_agent(query)
    Prog->>DB: fetch_progress_metrics()
    DB-->>Prog: Assignment counts & targets
    Prog-->>Orch: ProgressAnalysisOutput (JSON)

    Orch->>Qual: run_data_quality_agent(query)
    Qual->>DB: audit_field_records()
    DB-->>Qual: Warnings with record IDs
    Qual-->>Orch: DataQualityOutput (JSON)

    Orch->>Rep: run_reporting_agent(query + findings)
    Rep-->>Orch: ReportingOutput (Facts vs Hypotheses)
    Orch-->>Sup: OperationsBriefResponse + execution_trace
```

---

## Applying Concepts from Building AI Agents: From LLMs to Deployable Multi-Agent Systems – Vardhaman College of Engineering (June–July 2026)

| Training concept | FieldLens implementation |
|---|---|
| LLM fundamentals | Provider-isolated model config in `backend/app/agents/model_provider.py` (`GeminiModel` + deterministic fallback) with Pydantic structured outputs (`schemas.py`). |
| Prompt engineering | Role-scoped system prompts (`PROGRESS_SYSTEM_PROMPT`, `QUALITY_SYSTEM_PROMPT`, `REPORTING_SYSTEM_PROMPT`, `ORCHESTRATOR_SYSTEM_PROMPT`) enforcing tool grounding and fact-vs-hypothesis separation. |
| Tool calling | `@tool`-decorated Python functions (`fetch_progress_metrics`, `audit_field_records` in `backend/app/agents/tools.py`) performing deterministic arithmetic and read-only SQLite record inspection. |
| Agent orchestration | `OrchestratorAgent` coordinating sequential specialist execution via Strands Agents-as-Tools and recording `execution_trace`. |
| Multi-agent systems | Three distinct specialist agents (`ProgressAnalysisAgent`, `DataQualityAgent`, `ReportingAgent`) with dedicated roles and structured schemas. |
| Deployment fundamentals | FastAPI REST service (`main.py`), SQLite + FTS5 persistence (`storage.py`), path-guarded disk file storage (`upload_service.py`), and Next.js dashboard integration (`SupervisorDashboard.tsx`). |
