"""Synthetic field assignments and check-ins (no real PII).

Includes realistic on-track areas, delayed areas, and intentional data-quality
anomalies (missing notes, impossible counts, count regressions) so both the
dashboard and the Milestone 3 multi-agent system have meaningful records.
"""

from app.models import Assignment, CheckIn

SEED_ASSIGNMENTS: list[Assignment] = [
    Assignment(
        assignment_id="ASN-101",
        area_id="AREA-A",
        area_name="Area A - North Ridge",
        enumerator_name="Enumerator-01",
        assigned_households=100,
        completed_households=78,
        target_completion_pct=70.0,
        status="on_track",
        last_updated="2026-12-08T10:15:00Z",
    ),
    Assignment(
        assignment_id="ASN-102",
        area_id="AREA-B",
        area_name="Area B - Riverbank",
        enumerator_name="Enumerator-02",
        assigned_households=100,
        completed_households=42,
        target_completion_pct=70.0,
        status="delayed",
        last_updated="2026-12-08T09:30:00Z",
    ),
    Assignment(
        assignment_id="ASN-103",
        area_id="AREA-C",
        area_name="Area C - Market Hub",
        enumerator_name="Enumerator-03",
        assigned_households=90,
        completed_households=90,
        target_completion_pct=85.0,
        status="completed",
        last_updated="2026-12-08T11:45:00Z",
    ),
    Assignment(
        assignment_id="ASN-104",
        area_id="AREA-D",
        area_name="Area D - East Meadow",
        enumerator_name="Enumerator-04",
        assigned_households=80,
        completed_households=28,
        target_completion_pct=65.0,
        status="delayed",
        last_updated="2026-12-07T16:20:00Z",
    ),
    Assignment(
        assignment_id="ASN-105",
        area_id="AREA-E",
        area_name="Area E - South Valley",
        enumerator_name="Enumerator-05",
        assigned_households=60,
        completed_households=54,
        target_completion_pct=75.0,
        status="on_track",
        last_updated="2026-12-08T12:10:00Z",
    ),
]

SEED_CHECKINS: list[CheckIn] = [
    CheckIn(
        checkin_id="CHK-206",
        assignment_id="ASN-105",
        area_name="Area E - South Valley",
        enumerator_name="Enumerator-05",
        completed_households=68,  # Intentional anomaly: exceeds total_assigned_households (60)
        total_assigned_households=60,
        notes="Completed extra houses near southern boundary.",
        attachment_key=None,
        submitted_at="2026-12-08T12:10:00Z",
    ),
    CheckIn(
        checkin_id="CHK-205",
        assignment_id="ASN-103",
        area_name="Area C - Market Hub",
        enumerator_name="Enumerator-03",
        completed_households=90,
        total_assigned_households=90,
        notes="All commercial-residential blocks covered.",
        attachment_key="uploads/synthetic/market-hub-summary.jpg",
        submitted_at="2026-12-08T11:45:00Z",
    ),
    CheckIn(
        checkin_id="CHK-204",
        assignment_id="ASN-101",
        area_name="Area A - North Ridge",
        enumerator_name="Enumerator-01",
        completed_households=78,
        total_assigned_households=100,
        notes="Steady progress; 22 households scheduled for tomorrow morning.",
        attachment_key=None,
        submitted_at="2026-12-08T10:15:00Z",
    ),
    CheckIn(
        checkin_id="CHK-203",
        assignment_id="ASN-102",
        area_name="Area B - Riverbank",
        enumerator_name="Enumerator-02",
        completed_households=42,
        total_assigned_households=100,
        notes="",  # Intentional anomaly: missing field notes on a delayed area
        attachment_key=None,
        submitted_at="2026-12-08T09:30:00Z",
    ),
    CheckIn(
        checkin_id="CHK-202",
        assignment_id="ASN-104",
        area_name="Area D - East Meadow",
        enumerator_name="Enumerator-04",
        completed_households=28,
        total_assigned_households=80,
        notes="Heavy rain delayed afternoon interviews.",
        attachment_key=None,
        submitted_at="2026-12-07T16:20:00Z",
    ),
    CheckIn(
        checkin_id="CHK-201",
        assignment_id="ASN-104",
        area_name="Area D - East Meadow",
        enumerator_name="Enumerator-04",
        completed_households=35,  # Intentional anomaly: earlier check-in higher than CHK-202 (28)
        total_assigned_households=100,  # Intentional anomaly: mismatched total vs assignment (80)
        notes="Initial count before re-zoning check.",
        attachment_key=None,
        submitted_at="2026-12-07T11:00:00Z",
    ),
]


def get_seed_assignments() -> list[Assignment]:
    """Return copies of synthetic assignments."""
    return [item.model_copy() for item in SEED_ASSIGNMENTS]


def get_seed_checkins() -> list[CheckIn]:
    """Return copies of synthetic check-ins."""
    return [item.model_copy() for item in SEED_CHECKINS]
