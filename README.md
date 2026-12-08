# FieldLens – Agentic Field Operations Monitoring Platform

FieldLens is a lightweight MVP platform for monitoring field data-collection operations, combining a **Next.js (TypeScript)** dashboard, a **FastAPI** backend, **AWS S3 + DynamoDB** cloud storage (with a zero-config local development fallback), and a **4-agent Strands multi-agent system** powered by **Google Gemini** or **Amazon Bedrock**.

---

## Problem Statement

During field-based household surveys, supervisors struggle to answer four operational questions quickly:
1. How many assignments have been completed overall and per area?
2. Which areas are falling behind their target schedule?
3. Which field records contain missing notes, mismatched totals, or impossible counts?
4. What concrete follow-up actions need supervisor attention?

FieldLens solves this by pairing deterministic Python data checks with an Orchestrator-led multi-agent workflow that separates verified facts (backed by record IDs) from hypotheses.

---

## Features

- **Role-Switched Dashboard (No Auth MVP):**
  - **Enumerator View:** Lists assigned areas, progress bars, target thresholds, and a check-in form with optional file/photo attachment upload.
  - **Supervisor View:** Displays summary KPI cards, area-wise completion vs. target indicators, live data-quality warnings, recent check-ins, and an interactive **Generate AI Operations Brief** panel.
- **Direct Browser-to-S3 Uploads:** Backend generates short-lived Signature V4 (`s3v4`) presigned `PUT` URLs (`POST /api/uploads/presign`) so attachments upload straight from the browser to a private S3 bucket (with `local_mock` fallback in local mode).
- **DynamoDB Single-Table Persistence:** Stores assignments and check-ins in `fieldlens-records` (`pk` + `sk`) using Boto3 (`Query` instead of `Scan`), with an in-memory synthetic store when `DATA_BACKEND=local`.
- **Genuine Strands Multi-Agent Backend:** `OrchestratorAgent` coordinates `ProgressAnalysisAgent`, `DataQualityAgent`, and `ReportingAgent` using deterministic Python tools and structured Pydantic outputs.

---

## Technology Stack

- **Frontend:** Next.js 16 (App Router), React, TypeScript, Tailwind CSS
- **Backend:** Python 3.13, FastAPI, Uvicorn, Pydantic v2, pydantic-settings
- **Agentic AI:** AWS Strands Agents SDK (`strands-agents`), Google Gemini (`google-genai` via `GeminiModel`), Amazon Bedrock (`BedrockModel`), plus deterministic fallback
- **Cloud Services:** Amazon S3, Amazon DynamoDB, AWS IAM (via `boto3`)

---

## Architecture Overview

```text
Next.js Frontend (localhost:3000)
   │
   ├── Direct PUT (Presigned URL) ──────────────▶ Amazon S3 (Private Bucket)
   │
   └── REST JSON API ──▶ FastAPI Backend (localhost:8000)
                              │
                              ├── FieldDataStore ──▶ Amazon DynamoDB (fieldlens-records)
                              │                      or LocalMemoryStore (synthetic seed)
                              │
                              └── Strands OrchestratorAgent
                                     ├── ProgressAnalysisAgent ──▶ fetch_progress_metrics()
                                     ├── DataQualityAgent      ──▶ audit_field_records()
                                     └── ReportingAgent        ──▶ Verified Facts vs Hypotheses
                                                                       │
                                                                       ▼
                                                           Gemini / Bedrock / Mock Fallback
```

---

## Local Setup Instructions

### Prerequisites
- Python 3.11+ (verified on Python 3.13)
- Node.js 20+ and npm
- Optional: Gemini API key (`LLM_API_KEY`) and/or AWS account with S3 & DynamoDB

### 1. Backend Setup (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Frontend Setup (PowerShell)

```powershell
cd frontend
npm install
```

---

## Environment Variable Configuration

Copy `.env.example` to `.env` in the repository root (and `frontend/.env.local` if changing backend URL):

```dotenv
# Data mode: "local" (synthetic in-memory) or "aws" (DynamoDB + S3)
DATA_BACKEND=local
APP_ENV=development
CORS_ORIGINS=http://localhost:3000

# AWS Settings (required only when DATA_BACKEND=aws)
AWS_PROFILE=fieldlens-dev
AWS_REGION=us-east-1
S3_BUCKET_NAME=fieldlens-attachments-your-unique-suffix
DYNAMODB_TABLE_NAME=fieldlens-records

# LLM Provider: "gemini" | "bedrock" | "mock"
LLM_PROVIDER=gemini
LLM_MODEL_ID=gemini-2.5-flash
LLM_API_KEY=your-gemini-api-key
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
```

> **Security note:** `.env` and `frontend/.env.local` are listed in `.gitignore`. Never commit real API keys or AWS credentials.

---

## AWS Setup Instructions (When Ready for Cloud Persistence)

1. **IAM Least-Privilege Policy:** Grant only `s3:PutObject`, `s3:GetObject` on `arn:aws:s3:::<bucket>/uploads/*` and `dynamodb:PutItem`, `dynamodb:GetItem`, `dynamodb:UpdateItem`, `dynamodb:Query`, `dynamodb:BatchWriteItem` on `arn:aws:dynamodb:<region>:<account>:table/fieldlens-records`. Configure locally via `aws configure --profile fieldlens-dev`.
2. **Private S3 Bucket:** Keep **Block all public access** enabled. Add a CORS rule allowing `PUT` and `GET` from `http://localhost:3000` with `AllowedHeaders: ["Content-Type"]`.
3. **DynamoDB Table:** Create `fieldlens-records` (On-Demand billing) with Partition Key `pk` (String) and Sort Key `sk` (String).
4. **Seed Synthetic Records:**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m app.scripts.seed_dynamodb
   ```
5. Set `DATA_BACKEND=aws` and `S3_BUCKET_NAME=<your-bucket>` in `.env`.

---

## How to Run the Application

Open two PowerShell terminals:

**Terminal 1 — FastAPI Backend** (from `backend/`):
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Next.js Frontend** (from `frontend/`):
```powershell
npm run dev
```

Open `http://localhost:3000` in your browser (`http://localhost:8000/docs` for Swagger API docs).

---

## Example Workflow

1. In the **Enumerator** view, select `Area B - Riverbank (ASN-102)`.
2. Enter `completed_households = 60`, `total_assigned_households = 100`, add field notes, and optionally attach a photo/report.
3. Click **Submit Check-in**:
   - Frontend requests `POST /api/uploads/presign`, uploads directly to S3 (or records a `local-mock/` key in local mode), and calls `POST /api/checkins`.
4. Switch to **Supervisor** view:
   - Observe updated KPI cards, area progress bars, data quality warnings (`CHK-206`, `CHK-203`, `CHK-201`, `CHK-202`), and the new check-in row.
5. Click **Generate AI Operations Brief**:
   - Invokes `OrchestratorAgent` → `ProgressAnalysisAgent` → `DataQualityAgent` → `ReportingAgent`.
   - Displays Executive Summary, Verified Facts, Possible Explanations (Hypotheses), Recommended Actions, Supporting Record IDs, and the Agent Execution Trace.

---

## Screenshots

- `[Placeholder: Enumerator Dashboard & Check-in Form]`
- `[Placeholder: Supervisor Overview, KPIs & Data Quality Warnings]`
- `[Placeholder: AI Operations Brief & Multi-Agent Execution Trace]`

---

## Known Limitations

- **No authentication/authorization:** Role switching (`Enumerator` / `Supervisor`) is client-side for MVP speed.
- **Local mode resets on restart:** `LocalMemoryStore` stores new check-ins in memory; enable `DATA_BACKEND=aws` for DynamoDB persistence.
- **Synchronous brief generation:** `POST /api/agents/brief` waits for all sequential agent calls to finish before responding.

## Future Improvements

- Add Amazon Cognito authentication and role-based API authorization.
- Add S3 presigned `GET` download links for supervisor attachment review.
- Persist generated operations briefs in DynamoDB for historical trend auditing.
- Deploy FastAPI (AWS App Runner / ECS) and Next.js (AWS Amplify / Vercel) with IAM Task Roles.
