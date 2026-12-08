# FieldLens Agentic Architecture

This document explains the multi-agent AI design inside `backend/app/agents/`, how deterministic tools prevent LLM hallucination, and how the implementation maps directly to agentic engineering principles.

---

## Multi-Agent Architecture Diagram

```mermaid
flowchart TD
    UI["Supervisor Dashboard (Next.js)"] -->|"POST /api/agents/brief"| API["FastAPI Endpoint"]
    API --> ORCH["Agent 1: OrchestratorAgent"]

    ORCH -->|"1. Tool: run_progress_analysis_agent"| PA["Agent 2: ProgressAnalysisAgent"]
    ORCH -->|"2. Tool: run_data_quality_agent"| DQ["Agent 3: DataQualityAgent"]
    ORCH -->|"3. Tool: run_reporting_agent"| REP["Agent 4: ReportingAgent"]

    PA -->|"Tool: fetch_progress_metrics()"| STORE["FieldDataStore (DynamoDB / Local)"]
    DQ -->|"Tool: audit_field_records()"| STORE

    ORCH --> MP["Model Provider (GeminiModel / BedrockModel / Fallback)"]
    PA --> MP
    DQ --> MP
    REP --> MP

    ORCH -->|"OperationsBriefResponse + execution_trace"| API
```

---

## Agent Responsibilities

### 1. OrchestratorAgent (`backend/app/agents/orchestrator.py`)
- Receives the supervisor's operational question via `POST /api/agents/brief`.
- Coordinates the three specialist agents using Strands' **Agents-as-Tools** pattern (`@tool`-decorated wrappers around specialist `Agent` instances).
- Enforces sequential delegation (`ProgressAnalysisAgent` → `DataQualityAgent` → `ReportingAgent`), captures per-agent timing in `execution_trace`, and assembles `OperationsBriefResponse`.

### 2. ProgressAnalysisAgent (`backend/app/agents/orchestrator.py`)
- Invokes the deterministic Python tool `fetch_progress_metrics()` (`backend/app/agents/tools.py`).
- Evaluates household completion percentages against each assignment's `target_completion_pct` and identifies delayed areas with exact `assignment_id`s.
- Returns structured `ProgressAnalysisOutput`.

### 3. DataQualityAgent (`backend/app/agents/orchestrator.py`)
- Invokes the read-only Python tool `audit_field_records()` (`backend/app/agents/tools.py`).
- Inspects assignments and check-ins without modifying records, flagging:
  - `completed_exceeds_assigned` (impossible counts, e.g., `CHK-206`: 68 > 60)
  - `missing_notes` (blank notes on check-ins, e.g., `CHK-203`)
  - `assigned_total_mismatch` (check-in total differs from assignment, e.g., `CHK-201`)
  - `progress_regression` (reported completion dropped vs. earlier check-in, e.g., `CHK-202` vs `CHK-201`)
- Returns structured `DataQualityOutput`.

### 4. ReportingAgent (`backend/app/agents/orchestrator.py`)
- Receives the structured outputs of `ProgressAnalysisAgent` and `DataQualityAgent`.
- Compiles `ReportingOutput` containing:
  - `executive_summary`
  - `verified_facts` (strictly grounded in tool outputs + record IDs)
  - `possible_explanations` (explicitly prefixed with `Hypothesis:`)
  - `recommended_actions` (advisory follow-ups only; never auto-executed)
  - `supporting_record_ids`

---

## Agent Delegation Sequence

```mermaid
sequenceDiagram
    participant Sup as Supervisor UI
    participant Orch as OrchestratorAgent
    participant Prog as ProgressAnalysisAgent
    participant Qual as DataQualityAgent
    participant Rep as ReportingAgent
    participant DB as FieldDataStore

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

## Tool-Calling Workflow & Deterministic Computation

1. Every arithmetic calculation (completion percentages, target comparisons, regression checks) runs in pure Python inside `compute_progress_metrics()` and `compute_data_quality_audit()` (`backend/app/agents/tools.py`).
2. Specialist agents expose those functions via `@tool` docstrings and type annotations so Strands generates JSON schemas automatically.
3. Specialist prompts forbid inventing counts or record IDs, and Strands' `structured_output_model` validates every specialist response against Pydantic models (`backend/app/agents/schemas.py`).

---

## LLM Provider Integration & Error Handling

- **Provider Isolation (`backend/app/agents/model_provider.py`):** `build_strands_model(settings)` selects `GeminiModel` (`gemini-2.5-flash` with `LLM_API_KEY`), `BedrockModel` (using `boto3.Session`), or `mock_fallback` without altering any agent or tool definitions.
- **Resilient Fallback (`_run_deterministic_fallback`):** If `LLM_API_KEY` is missing, Bedrock IAM access is unavailable, or the LLM raises a runtime/quota error, FieldLens runs the same deterministic Python tools and returns a complete `OperationsBriefResponse` with `provider_used="mock_fallback"` and a transparent `fallback_reason`.

---

## Security Boundaries

- **Secrets isolation:** API keys (`LLM_API_KEY`) and AWS profile names (`AWS_PROFILE`) stay in backend `.env` and are never exposed to Next.js client code.
- **Read-only agent tools:** Agents have zero write/delete tools for DynamoDB or S3 (`audit_field_records` and `fetch_progress_metrics` are strictly read-only).
- **Human-in-the-loop actions:** `ReportingAgent` only suggests follow-up actions; it cannot trigger edits, notifications, or record overrides.

---

## Example Supervisor Query & Execution Flow

- **Query:** `"Which areas are falling behind, and are there any data quality issues that supervisors should investigate?"`
- **Observed Result:**
  - `ProgressAnalysisAgent` flags `ASN-102` (`Area B - Riverbank`, 42%) and `ASN-104` (`Area D - East Meadow`, 35%) as below target.
  - `DataQualityAgent` flags `CHK-206` (`68 > 60`), `CHK-203` (missing notes), `CHK-201` (total mismatch: 100 vs 80), and `CHK-202` (regression: 28 down from 35).
  - `ReportingAgent` separates those verified facts from `Hypothesis:` explanations and lists 5 supervisor review actions citing `[ASN-102, ASN-104, ASN-105, CHK-201, CHK-202, CHK-203, CHK-206]`.

---

## Applying Concepts from Building AI Agents: From LLMs to Deployable Multi-Agent Systems – Vardhaman College of Engineering (June–July 2026)

| Training concept | FieldLens implementation |
|---|---|
| LLM fundamentals | Provider-agnostic model integration in `backend/app/agents/model_provider.py` (`GeminiModel`, `BedrockModel`) with structured Pydantic outputs (`schemas.py`). |
| Prompt engineering | Role-scoped system prompts (`PROGRESS_SYSTEM_PROMPT`, `QUALITY_SYSTEM_PROMPT`, `REPORTING_SYSTEM_PROMPT`, `ORCHESTRATOR_SYSTEM_PROMPT`) enforcing tool grounding and fact-vs-hypothesis separation. |
| Tool calling | `@tool`-decorated Python functions (`fetch_progress_metrics`, `audit_field_records` in `backend/app/agents/tools.py`) performing deterministic arithmetic and read-only record inspection. |
| Agent orchestration | `OrchestratorAgent` in `backend/app/agents/orchestrator.py` coordinating sequential specialist execution via Strands Agents-as-Tools and recording `execution_trace`. |
| Multi-agent systems | Three distinct specialist agents (`ProgressAnalysisAgent`, `DataQualityAgent`, `ReportingAgent`), each with dedicated tools/inputs and schemas. |
| Deployment fundamentals | FastAPI REST service (`backend/app/main.py`), environment-based config (`config.py`), Boto3 S3 presigned URLs + DynamoDB `FieldDataStore`, and Next.js UI integration (`frontend/src/components/SupervisorDashboard.tsx`). |
