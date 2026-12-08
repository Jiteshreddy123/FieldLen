"""Deterministic Python tools shared by FieldLens specialist agents.

All arithmetic (completion percentages, target comparisons, and anomaly checks)
happens in pure Python over records fetched from FieldDataStore (DynamoDB or local).
Agents inspect these tool outputs rather than inventing statistics.
"""

from collections import defaultdict
from strands import tool

from app.config import Settings, get_settings
from app.models import Assignment, CheckIn
from app.services.storage import get_data_store


def compute_progress_metrics(settings: Settings) -> dict:
    """Fetch assignments and deterministically compute area completion metrics."""
    store = get_data_store(settings)
    assignments: list[Assignment] = store.list_assignments()

    findings: list[dict] = []
    total_assigned = 0
    total_completed = 0
    delayed_count = 0

    for a in assignments:
        total_assigned += a.assigned_households
        # Cap at assigned_households for overall rollup so over-count errors don't inflate completion
        total_completed += min(a.completed_households, a.assigned_households)
        pct = (
            round((a.completed_households / a.assigned_households) * 100, 1)
            if a.assigned_households > 0
            else 0.0
        )
        is_delayed = a.status == "delayed" or pct < a.target_completion_pct
        if is_delayed:
            delayed_count += 1

        status_text = (
            "Progress is below target."
            if is_delayed
            else "Progress meets or exceeds target."
        )
        findings.append(
            {
                "assignment_id": a.assignment_id,
                "area_name": a.area_name,
                "enumerator_name": a.enumerator_name,
                "completed_households": a.completed_households,
                "assigned_households": a.assigned_households,
                "completion_pct": pct,
                "target_completion_pct": a.target_completion_pct,
                "is_delayed": is_delayed,
                "summary_line": (
                    f"[{a.assignment_id}] {a.area_name}: {a.completed_households} of "
                    f"{a.assigned_households} households completed ({pct}%). "
                    f"Target: {a.target_completion_pct}%. {status_text}"
                ),
            }
        )

    overall_pct = (
        round((total_completed / total_assigned) * 100, 1) if total_assigned > 0 else 0.0
    )

    return {
        "data_backend": settings.data_backend,
        "overall_completion_pct": overall_pct,
        "total_completed_households": total_completed,
        "total_assigned_households": total_assigned,
        "delayed_area_count": delayed_count,
        "findings": findings,
    }


def compute_data_quality_audit(settings: Settings) -> dict:
    """Inspect assignments and check-ins deterministically without modifying data."""
    store = get_data_store(settings)
    assignments: list[Assignment] = store.list_assignments()
    checkins: list[CheckIn] = store.list_checkins()

    assignment_map = {a.assignment_id: a for a in assignments}
    warnings: list[dict] = []

    # Group check-ins per assignment in chronological order to detect regressions
    checkins_by_assignment: dict[str, list[CheckIn]] = defaultdict(list)
    for c in sorted(checkins, key=lambda item: item.submitted_at):
        checkins_by_assignment[c.assignment_id].append(c)

    for c in checkins:
        parent = assignment_map.get(c.assignment_id)

        if c.completed_households < 0 or c.total_assigned_households <= 0:
            warnings.append(
                {
                    "record_id": c.checkin_id,
                    "assignment_id": c.assignment_id,
                    "area_name": c.area_name,
                    "severity": "high",
                    "issue_type": "invalid_numeric_bound",
                    "reason": (
                        f"Check-in {c.checkin_id} has invalid household counts "
                        f"(completed={c.completed_households}, assigned={c.total_assigned_households})."
                    ),
                }
            )

        if c.completed_households > c.total_assigned_households:
            warnings.append(
                {
                    "record_id": c.checkin_id,
                    "assignment_id": c.assignment_id,
                    "area_name": c.area_name,
                    "severity": "high",
                    "issue_type": "completed_exceeds_assigned",
                    "reason": (
                        f"Check-in {c.checkin_id} reports {c.completed_households} completed "
                        f"households, exceeding {c.total_assigned_households} assigned households."
                    ),
                }
            )

        if parent and c.total_assigned_households != parent.assigned_households:
            warnings.append(
                {
                    "record_id": c.checkin_id,
                    "assignment_id": c.assignment_id,
                    "area_name": c.area_name,
                    "severity": "medium",
                    "issue_type": "assigned_total_mismatch",
                    "reason": (
                        f"Check-in {c.checkin_id} lists {c.total_assigned_households} assigned "
                        f"households, while assignment {parent.assignment_id} specifies "
                        f"{parent.assigned_households}."
                    ),
                }
            )

        if not c.notes or not c.notes.strip():
            severity = "medium" if (parent and parent.status == "delayed") else "low"
            warnings.append(
                {
                    "record_id": c.checkin_id,
                    "assignment_id": c.assignment_id,
                    "area_name": c.area_name,
                    "severity": severity,
                    "issue_type": "missing_notes",
                    "reason": (
                        f"Check-in {c.checkin_id} for {c.area_name} is missing field notes"
                        + (" on a delayed assignment." if severity == "medium" else ".")
                    ),
                }
            )

    for assignment_id, history in checkins_by_assignment.items():
        for prev, curr in zip(history, history[1:]):
            if curr.completed_households < prev.completed_households:
                warnings.append(
                    {
                        "record_id": curr.checkin_id,
                        "assignment_id": assignment_id,
                        "area_name": curr.area_name,
                        "severity": "high",
                        "issue_type": "progress_regression",
                        "reason": (
                            f"Check-in {curr.checkin_id} ({curr.submitted_at}) reports "
                            f"{curr.completed_households} completed households, down from "
                            f"{prev.completed_households} in earlier check-in {prev.checkin_id}."
                        ),
                    }
                )

    return {
        "data_backend": settings.data_backend,
        "total_records_inspected": len(assignments) + len(checkins),
        "warning_count": len(warnings),
        "warnings": warnings,
    }


@tool
def fetch_progress_metrics() -> dict:
    """Retrieve field assignments from storage and compute completion percentages and delayed areas."""
    return compute_progress_metrics(get_settings())


@tool
def audit_field_records() -> dict:
    """Inspect assignments and check-in records for missing notes, impossible counts, and inconsistencies."""
    return compute_data_quality_audit(get_settings())
