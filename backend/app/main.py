"""FastAPI entrypoint for the FieldLens backend."""

from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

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
    DashboardSummary,
    PresignUploadRequest,
    PresignUploadResponse,
    SeedResponse,
    UploadVerifyResponse,
)
from app.services.s3_service import create_presigned_upload, verify_uploaded_object
from app.services.storage import get_data_store

startup_settings = get_settings()

app = FastAPI(
    title=startup_settings.app_name,
    version="0.4.0",
    description="FieldLens MVP API for field operations monitoring and multi-agent briefs.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=startup_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _handle_aws_error(exc: Exception) -> HTTPException:
    if isinstance(exc, NoCredentialsError):
        return HTTPException(
            status_code=503,
            detail="AWS credentials not found. Configure AWS_PROFILE or switch DATA_BACKEND=local.",
        )
    if isinstance(exc, (ClientError, BotoCoreError)):
        return HTTPException(
            status_code=502,
            detail=f"AWS service error: {exc}",
        )
    return HTTPException(status_code=500, detail=str(exc))


@app.get("/health")
def health_check() -> dict[str, str]:
    """Health check endpoint to verify the backend is running."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "fieldlens-api",
        "environment": settings.app_env,
        "data_backend": settings.data_backend,
        "llm_provider": settings.llm_provider,
    }


@app.get("/api/assignments", response_model=list[Assignment])
def list_assignments() -> list[Assignment]:
    """Return all field assignments from the active data store."""
    settings = get_settings()
    try:
        return get_data_store(settings).list_assignments()
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.get("/api/checkins", response_model=list[CheckIn])
def list_checkins() -> list[CheckIn]:
    """Return recent field check-ins sorted newest-first."""
    settings = get_settings()
    try:
        return get_data_store(settings).list_checkins()
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.post("/api/checkins", response_model=CheckIn, status_code=201)
def create_checkin(payload: CheckInCreate) -> CheckIn:
    """Persist a new enumerator check-in and update assignment progress."""
    settings = get_settings()
    try:
        return get_data_store(settings).create_checkin(payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.post("/api/uploads/presign", response_model=PresignUploadResponse)
def presign_upload(payload: PresignUploadRequest) -> PresignUploadResponse:
    """Generate a short-lived S3 presigned PUT URL for direct browser uploads."""
    settings = get_settings()
    try:
        return create_presigned_upload(
            settings=settings,
            assignment_id=payload.assignment_id,
            filename=payload.filename,
            content_type=payload.content_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.get("/api/uploads/verify", response_model=UploadVerifyResponse)
def verify_upload(key: str = Query(..., min_length=1)) -> UploadVerifyResponse:
    """Verify via S3 HeadObject whether an uploaded object exists."""
    settings = get_settings()
    try:
        return verify_uploaded_object(settings=settings, object_key=key)
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.post("/api/seed", response_model=SeedResponse)
def seed_data() -> SeedResponse:
    """Seed synthetic assignments and check-ins into the active store."""
    settings = get_settings()
    try:
        assignments_count, checkins_count = get_data_store(
            settings
        ).seed_synthetic_data()
        return SeedResponse(
            assignments_seeded=assignments_count,
            checkins_seeded=checkins_count,
            target_backend=settings.data_backend,
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.get("/api/summary", response_model=DashboardSummary)
def get_dashboard_summary() -> DashboardSummary:
    """Compute deterministic summary KPIs from assignments."""
    settings = get_settings()
    try:
        assignments = get_data_store(settings).list_assignments()
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc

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
        data_backend=settings.data_backend,
    )


@app.get("/api/quality-warnings", response_model=list[DataQualityWarning])
def list_quality_warnings() -> list[DataQualityWarning]:
    """Return deterministic data quality warnings across current assignments and check-ins."""
    settings = get_settings()
    try:
        audit = compute_data_quality_audit(settings)
        return [DataQualityWarning(**w) for w in audit["warnings"]]
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc


@app.post("/api/agents/brief", response_model=OperationsBriefResponse)
def create_operations_brief(
    payload: OperationsBriefRequest | None = None,
) -> OperationsBriefResponse:
    """Invoke the Strands multi-agent Orchestrator to generate an operations brief."""
    settings = get_settings()
    request = payload or OperationsBriefRequest()
    try:
        return generate_operations_brief(query=request.query, settings=settings)
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        raise _handle_aws_error(exc) from exc
