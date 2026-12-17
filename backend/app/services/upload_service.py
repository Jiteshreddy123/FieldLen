"""Real local disk file storage for uploaded field photos and reports."""

import re
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.config import Settings
from app.models import UploadResponse

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
    "text/plain",
    "text/csv",
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _sanitize_segment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", value.strip())
    return cleaned or "file"


async def save_uploaded_file(
    settings: Settings,
    assignment_id: str,
    file: UploadFile,
) -> UploadResponse:
    """Validate and save an uploaded field attachment to disk."""
    content_type = (file.content_type or "application/octet-stream").lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValueError(
            f"Unsupported content_type '{content_type}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_CONTENT_TYPES))}"
        )

    data = await file.read()
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds maximum allowed size of 10 MB.")

    safe_assignment = _sanitize_segment(assignment_id)
    safe_filename = _sanitize_segment(file.filename or "attachment")
    relative_key = f"{safe_assignment}/{uuid4().hex[:8]}-{safe_filename}"

    upload_root = settings.resolved_upload_dir.resolve()
    target_path = (upload_root / relative_key).resolve()
    if upload_root not in target_path.parents:
        raise ValueError("Invalid upload destination path.")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(data)

    return UploadResponse(
        object_key=relative_key,
        filename=safe_filename,
        content_type=content_type,
        size_bytes=len(data),
    )


def resolve_uploaded_file(settings: Settings, object_key: str) -> Path:
    """Safely resolve a stored object_key to a real file path on disk."""
    upload_root = settings.resolved_upload_dir.resolve()
    candidate = (upload_root / object_key).resolve()
    if upload_root not in candidate.parents or not candidate.is_file():
        raise FileNotFoundError(f"Uploaded file '{object_key}' not found.")
    return candidate
