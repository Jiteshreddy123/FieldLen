"""FastAPI entrypoint for the FieldLens backend (SQLite + FTS5 + Disk Uploads + Strands Agents)."""

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.agents.orchestrator import generate_operations_brief
from app.agents.schemas import (
    DataQualityWarning,
    OperationsBriefRequest,
    OperationsBriefResponse,
)
from app.agents.tools import compute_data_quality_audit
from app.config import get_settings
from app.models import (
    Assignment,
    CheckIn,
    CheckInCreate,
    CheckInSearchResponse,
    DashboardSummary,
    SeedResponse,
    UploadResponse,
)
from app.services.storage import get_data_store
from app.services.upload_service import resolve_uploaded_file, save_uploaded_file

startup_settings = get_settings()

app = FastAPI(
    title=startup_settings.app_name,
    version="1.0.0",
    description="FieldLens MVP API with SQLite persistence, FTS5 search, file uploads, and Strands multi-agent briefs.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=startup_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Health check endpoint to verify backend status and active components."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "fieldlens-api",
        "environment": settings.app_env,
        "storage": "sqlite",
        "llm_provider": settings.llm_provider,
    }


@app.get("/api/assignments", response_model=list[Assignment])
def list_assignments() -> list[Assignment]:
    """Return all field assignments from SQLite."""
    return get_data_store(get_settings()).list_assignments()


@app.get("/api/checkins", response_model=list[CheckIn])
def list_checkins() -> list[CheckIn]:
    """Return recent field check-ins sorted newest-first."""
    return get_data_store(get_settings()).list_checkins()


@app.post("/api/checkins", response_model=CheckIn, status_code=201)
def create_checkin(payload: CheckInCreate) -> CheckIn:
    """Persist a new enumerator check-in in SQLite and update assignment progress."""
    try:
        return get_data_store(get_settings()).create_checkin(payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/search", response_model=CheckInSearchResponse)
def search_field_checkins(q: str = Query(default="", max_length=200)) -> CheckInSearchResponse:
    """Full-text search across field check-ins using SQLite FTS5."""
    engine, results = get_data_store(get_settings()).search_checkins(q)
    return CheckInSearchResponse(
        query=q.strip(),
        engine=engine,  # type: ignore[arg-type]
        total=len(results),
        results=results,
    )


@app.post("/api/uploads", response_model=UploadResponse, status_code=201)
async def upload_attachment(
    assignment_id: str = Form(..., min_length=1),
    file: UploadFile = File(...),
) -> UploadResponse:
    """Upload a real field photo or report to local backend storage."""
    try:
        return await save_uploaded_file(get_settings(), assignment_id, file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/uploads/file/{object_key:path}")
def download_attachment(object_key: str) -> FileResponse:
    """Serve a previously uploaded attachment file for supervisor inspection."""
    try:
        path = resolve_uploaded_file(get_settings(), object_key)
        return FileResponse(path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/seed", response_model=SeedResponse)
def seed_data() -> SeedResponse:
    """Reset and seed synthetic assignments and check-ins into SQLite."""
    assignments_count, checkins_count = get_data_store(
        get_settings()
    ).seed_synthetic_data()
    return SeedResponse(
        assignments_seeded=assignments_count,
        checkins_seeded=checkins_count,
        storage="sqlite",
    )


@app.get("/api/summary", response_model=DashboardSummary)
def get_dashboard_summary() -> DashboardSummary:
    """Compute deterministic summary KPIs from SQLite assignments."""
    assignments = get_data_store(get_settings()).list_assignments()
    total_assigned = sum(a.assigned_households for a in assignments)
    total_completed = sum(
        min(a.completed_households, a.assigned_households) for a in assignments
    )
    overall_pct = (
        round((total_completed / total_assigned) * 100, 1) if total_assigned else 0.0
    )

    delayed_areas: list[str] = []
    for a in assignments:
        pct = (
            (a.completed_households / a.assigned_households) * 100
            if a.assigned_households
            else 0.0
        )
        if a.status == "delayed" or pct < a.target_completion_pct:
            delayed_areas.append(a.area_name)

    return DashboardSummary(
        total_assigned_households=total_assigned,
        total_completed_households=total_completed,
        overall_completion_pct=overall_pct,
        active_areas=len(assignments),
        delayed_areas=delayed_areas,
        storage="sqlite",
    )


@app.get("/api/quality-warnings", response_model=list[DataQualityWarning])
def list_quality_warnings() -> list[DataQualityWarning]:
    """Return deterministic data quality warnings across current assignments and check-ins."""
    audit = compute_data_quality_audit(get_settings())
    return [DataQualityWarning(**w) for w in audit["warnings"]]


@app.post("/api/agents/brief", response_model=OperationsBriefResponse)
def create_operations_brief(
    payload: OperationsBriefRequest | None = None,
) -> OperationsBriefResponse:
    """Invoke the Strands multi-agent Orchestrator to generate an operations brief."""
    request = payload or OperationsBriefRequest()
    return generate_operations_brief(query=request.query, settings=get_settings())
