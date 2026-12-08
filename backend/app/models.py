"""Pydantic data models for FieldLens assignments, check-ins, and uploads."""

from typing import Literal
from pydantic import BaseModel, Field


AssignmentStatus = Literal["on_track", "delayed", "completed", "not_started"]


class Assignment(BaseModel):
    """Represents a field survey assignment for a geographic area."""

    assignment_id: str
    area_id: str
    area_name: str
    enumerator_name: str  # Synthetic identifier only (e.g. "Enumerator-01")
    assigned_households: int = Field(ge=0)
    completed_households: int = Field(ge=0)
    target_completion_pct: float = Field(ge=0, le=100)
    status: AssignmentStatus
    last_updated: str


class CheckIn(BaseModel):
    """Represents a single field check-in submitted by an enumerator."""

    checkin_id: str
    assignment_id: str
    area_name: str
    enumerator_name: str
    completed_households: int
    total_assigned_households: int
    notes: str | None = None
    attachment_key: str | None = None
    submitted_at: str


class CheckInCreate(BaseModel):
    """Payload submitted by an enumerator when recording a check-in."""

    assignment_id: str = Field(min_length=1)
    completed_households: int = Field(ge=0)
    total_assigned_households: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=1000)
    attachment_key: str | None = Field(default=None, max_length=512)


class PresignUploadRequest(BaseModel):
    """Request body for generating an S3 presigned PUT URL."""

    assignment_id: str = Field(min_length=1)
    filename: str = Field(min_length=1, max_length=200)
    content_type: str = Field(min_length=1, max_length=120)


class PresignUploadResponse(BaseModel):
    """Response containing the presigned upload URL and target object key."""

    upload_url: str | None
    object_key: str
    expires_in: int
    mode: Literal["s3", "local_mock"]


class UploadVerifyResponse(BaseModel):
    """Result of checking whether an attachment object exists in S3."""

    object_key: str
    exists: bool
    mode: Literal["s3", "local_mock"]
    content_length: int | None = None
    content_type: str | None = None


class SeedResponse(BaseModel):
    """Summary returned after seeding synthetic records."""

    assignments_seeded: int
    checkins_seeded: int
    target_backend: str


class DashboardSummary(BaseModel):
    """Aggregated metrics computed deterministically for the dashboard."""

    total_assigned_households: int
    total_completed_households: int
    overall_completion_pct: float
    active_areas: int
    delayed_areas: list[str]
    data_backend: str
