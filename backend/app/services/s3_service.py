"""Amazon S3 presigned URL generation and object verification helpers."""

import re
from uuid import uuid4

from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import Settings
from app.models import PresignUploadResponse, UploadVerifyResponse
from app.services.aws_session import get_boto3_session

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
    "text/plain",
    "text/csv",
}


def _sanitize_filename(filename: str) -> str:
    """Keep only safe filename characters for S3 object keys."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", filename.strip())
    return cleaned or "attachment"


def _get_s3_client(settings: Settings):
    session = get_boto3_session(settings)
    return session.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=f"https://s3.{settings.aws_region}.amazonaws.com",
        config=Config(signature_version="s3v4"),
    )


def create_presigned_upload(
    settings: Settings,
    assignment_id: str,
    filename: str,
    content_type: str,
    expires_in: int = 300,
) -> PresignUploadResponse:
    """Generate a short-lived S3 presigned PUT URL (or local mock key in local mode)."""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValueError(
            f"Unsupported content_type '{content_type}'. Allowed: {', '.join(sorted(ALLOWED_CONTENT_TYPES))}"
        )

    safe_name = _sanitize_filename(filename)
    object_key = f"uploads/{assignment_id}/{uuid4().hex[:8]}-{safe_name}"

    if settings.data_backend.lower() != "aws" or not settings.s3_bucket_name.strip():
        return PresignUploadResponse(
            upload_url=None,
            object_key=f"local-mock/{object_key}",
            expires_in=expires_in,
            mode="local_mock",
        )

    s3_client = _get_s3_client(settings)
    upload_url = s3_client.generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": settings.s3_bucket_name.strip(),
            "Key": object_key,
            "ContentType": content_type,
        },
        ExpiresIn=expires_in,
    )
    return PresignUploadResponse(
        upload_url=upload_url,
        object_key=object_key,
        expires_in=expires_in,
        mode="s3",
    )


def verify_uploaded_object(settings: Settings, object_key: str) -> UploadVerifyResponse:
    """Check via HeadObject whether an uploaded object exists in S3."""
    if settings.data_backend.lower() != "aws" or not settings.s3_bucket_name.strip():
        return UploadVerifyResponse(
            object_key=object_key,
            exists=object_key.startswith("local-mock/"),
            mode="local_mock",
        )

    s3_client = _get_s3_client(settings)
    try:
        head = s3_client.head_object(
            Bucket=settings.s3_bucket_name.strip(),
            Key=object_key,
        )
        return UploadVerifyResponse(
            object_key=object_key,
            exists=True,
            mode="s3",
            content_length=head.get("ContentLength"),
            content_type=head.get("ContentType"),
        )
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"404", "NoSuchKey", "NotFound"}:
            return UploadVerifyResponse(
                object_key=object_key,
                exists=False,
                mode="s3",
            )
        raise
