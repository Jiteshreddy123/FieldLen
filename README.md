# FieldLens – Open-Source Agentic Field Operations Monitoring Platform

FieldLens is a lightweight, real-persistence field operations monitoring platform built with **100% real open-source tools**—no cloud billing, no emulators, and no dummy placeholders:

- **Next.js 16 + TypeScript + Tailwind CSS** — Enumerator & Supervisor role-switched dashboard
- **FastAPI + Python 3.13** — REST API, input validation, and multipart file uploads
- **SQLite + FTS5** — Persistent relational storage (`assignments`, `checkins`) and real full-text search across notes and areas
- **Local Disk Attachment Storage** — Real multipart photo/report uploads served back to supervisors
- **Strands Agents (`strands-agents`)** — 4-agent orchestration (`OrchestratorAgent`, `ProgressAnalysisAgent`, `DataQualityAgent`, `ReportingAgent`) powered by Google Gemini (`gemini-3.5-flash-lite`) with deterministic Python tools

---

## Tech Stack (Why Each Tool Is Used)

| Layer | Technology | Role in FieldLens |
|---|---|---|
| **Frontend** | Next.js 16, React, TypeScript, Tailwind CSS | Role-switched dashboard for submitting check-ins/files, searching records, and reading structured AI briefs. |
| **Backend API** | FastAPI, Uvicorn, Pydantic v2 | Serves REST endpoints (`/health`, `/api/assignments`, `/api/checkins`, `/api/uploads`, `/api/search`, `/api/agents/brief`). |
| **Database & Search** | Python `sqlite3` + SQLite **FTS5** | Persists assignments and check-ins in `backend/data/fieldlens.db` across restarts and powers full-text search (`GET /api/search?q=...`). |
| **File Storage** | FastAPI `UploadFile` + path-guarded disk storage | Stores uploaded photos/reports under `backend/uploads/` and serves them via `GET /api/uploads/file/{key}`. |
| **Multi-Agent AI** | **Strands Agents** (`strands-agents`) + `google-genai` | Coordinates 3 specialist agents sequentially via `@tool` Python functions, guaranteeing zero hallucinated arithmetic. |

---

## Architecture Overview

```text
Next.js Frontend (localhost:3000)
   │
   ├── Multipart Upload (POST /api/uploads) ──▶ Disk Storage (backend/uploads/)
   │
   └── REST JSON API ──▶ FastAPI Backend (localhost:8000)
                              │
                              ├── SQLite + FTS5 (backend/data/fieldlens.db)
                              │      ├── assignments & checkins tables
                              │      └── checkins_fts (full-text search)
                              │
                              └── Strands OrchestratorAgent
                                     ├── ProgressAnalysisAgent ──▶ fetch_progress_metrics()
                                     ├── DataQualityAgent      ──▶ audit_field_records()
                                     └── ReportingAgent        ──▶ Verified Facts vs Hypotheses
```

---

## Setup & Run Locally (PowerShell)

### 1. Environment Variables
Copy `.env.example` to `.env` in the repository root and add your Gemini API key:

```dotenv
APP_ENV=development
CORS_ORIGINS=http://localhost:3000
SQLITE_DB_PATH=data/fieldlens.db
UPLOAD_DIR=uploads
LLM_PROVIDER=gemini
LLM_MODEL_ID=gemini-3.5-flash-lite
LLM_API_KEY=your-gemini-api-key-here
```

*(Never commit `.env` or `frontend/.env.local`—both are excluded in `.gitignore`.)*

### 2. Start Backend (`backend/`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 3. Start Frontend (`frontend/`)
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` (`http://localhost:8000/docs` for Swagger API docs).
Synthetic test attachments are included in `samples/` (`sample-field-photo.png`, `sample-field-report.txt`).
