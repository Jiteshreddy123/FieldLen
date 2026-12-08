"""Shared Boto3 session builder using named profiles or IAM credentials."""

import boto3
from app.config import Settings


def get_boto3_session(settings: Settings) -> boto3.Session:
    """Create a Boto3 session without hardcoded credentials.

    Uses AWS_PROFILE if set, otherwise falls back to the standard AWS
    credential chain (environment variables, SSO cache, or IAM role).
    """
    profile = settings.aws_profile.strip() if settings.aws_profile else None
    return boto3.Session(profile_name=profile, region_name=settings.aws_region)
