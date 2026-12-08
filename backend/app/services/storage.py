"""Data storage layer supporting local in-memory mode and Amazon DynamoDB."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol
from uuid import uuid4

from boto3.dynamodb.conditions import Key

from app.config import Settings
from app.data.synthetic_seed import get_seed_assignments, get_seed_checkins
from app.models import Assignment, AssignmentStatus, CheckIn, CheckInCreate
from app.services.aws_session import get_boto3_session


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_status(
    completed: int, assigned: int, target_pct: float
) -> AssignmentStatus:
    """Deterministically compute assignment status from household counts."""
    if assigned <= 0 or completed <= 0:
        return "not_started"
    if completed >= assigned:
        return "completed"
    pct = (completed / assigned) * 100
    return "delayed" if pct < target_pct else "on_track"


def _to_dynamo_value(value: object) -> object:
    """Convert Python floats to Decimal for DynamoDB serialization."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo_value(v) for k, v in value.items()}
    return value


def _from_dynamo_item(item: dict) -> dict:
    """Convert DynamoDB Decimal numbers back to standard Python int/float."""
    cleaned: dict = {}
    for key, val in item.items():
        if isinstance(val, Decimal):
            cleaned[key] = int(val) if val % 1 == 0 else float(val)
        else:
            cleaned[key] = val
    return cleaned


class FieldDataStore(Protocol):
    """Interface implemented by both local and DynamoDB stores."""

    def list_assignments(self) -> list[Assignment]: ...

    def list_checkins(self) -> list[CheckIn]: ...

    def create_checkin(self, payload: CheckInCreate) -> CheckIn: ...

    def seed_synthetic_data(self) -> tuple[int, int]: ...


class LocalMemoryStore:
    """In-memory synthetic store for fast local testing without AWS."""

    def __init__(self) -> None:
        self._assignments: list[Assignment] = get_seed_assignments()
        self._checkins: list[CheckIn] = get_seed_checkins()

    def list_assignments(self) -> list[Assignment]:
        return [item.model_copy() for item in self._assignments]

    def list_checkins(self) -> list[CheckIn]:
        return sorted(
            [item.model_copy() for item in self._checkins],
            key=lambda c: c.submitted_at,
            reverse=True,
        )

    def create_checkin(self, payload: CheckInCreate) -> CheckIn:
        assignment = next(
            (a for a in self._assignments if a.assignment_id == payload.assignment_id),
            None,
        )
        if assignment is None:
            raise KeyError(f"Assignment '{payload.assignment_id}' not found.")

        now_iso = _utc_now_iso()
        checkin = CheckIn(
            checkin_id=f"CHK-{uuid4().hex[:6].upper()}",
            assignment_id=assignment.assignment_id,
            area_name=assignment.area_name,
            enumerator_name=assignment.enumerator_name,
            completed_households=payload.completed_households,
            total_assigned_households=payload.total_assigned_households,
            notes=payload.notes.strip() if payload.notes else None,
            attachment_key=payload.attachment_key,
            submitted_at=now_iso,
        )
        self._checkins.insert(0, checkin)

        # Update the assignment's latest progress
        assignment.completed_households = payload.completed_households
        assignment.assigned_households = payload.total_assigned_households
        assignment.status = _compute_status(
            payload.completed_households,
            payload.total_assigned_households,
            assignment.target_completion_pct,
        )
        assignment.last_updated = now_iso
        return checkin

    def seed_synthetic_data(self) -> tuple[int, int]:
        self._assignments = get_seed_assignments()
        self._checkins = get_seed_checkins()
        return len(self._assignments), len(self._checkins)


class DynamoDBStore:
    """Single-table DynamoDB store (pk + sk) using Boto3 resource API."""

    def __init__(self, settings: Settings) -> None:
        session = get_boto3_session(settings)
        dynamodb = session.resource("dynamodb", region_name=settings.aws_region)
        self._table = dynamodb.Table(settings.dynamodb_table_name)

    def list_assignments(self) -> list[Assignment]:
        response = self._table.query(
            KeyConditionExpression=Key("pk").eq("ASSIGNMENT")
        )
        items = [_from_dynamo_item(raw) for raw in response.get("Items", [])]
        return [
            Assignment(
                assignment_id=item["assignment_id"],
                area_id=item["area_id"],
                area_name=item["area_name"],
                enumerator_name=item["enumerator_name"],
                assigned_households=int(item["assigned_households"]),
                completed_households=int(item["completed_households"]),
                target_completion_pct=float(item["target_completion_pct"]),
                status=item["status"],
                last_updated=item["last_updated"],
            )
            for item in items
        ]

    def list_checkins(self) -> list[CheckIn]:
        response = self._table.query(
            KeyConditionExpression=Key("pk").eq("CHECKIN"),
            ScanIndexForward=False,  # Sort key starts with ISO timestamp -> newest first
        )
        items = [_from_dynamo_item(raw) for raw in response.get("Items", [])]
        return [
            CheckIn(
                checkin_id=item["checkin_id"],
                assignment_id=item["assignment_id"],
                area_name=item["area_name"],
                enumerator_name=item["enumerator_name"],
                completed_households=int(item["completed_households"]),
                total_assigned_households=int(item["total_assigned_households"]),
                notes=item.get("notes"),
                attachment_key=item.get("attachment_key"),
                submitted_at=item["submitted_at"],
            )
            for item in items
        ]

    def create_checkin(self, payload: CheckInCreate) -> CheckIn:
        existing = self._table.get_item(
            Key={"pk": "ASSIGNMENT", "sk": payload.assignment_id}
        ).get("Item")
        if not existing:
            raise KeyError(f"Assignment '{payload.assignment_id}' not found in DynamoDB.")

        assignment_data = _from_dynamo_item(existing)
        now_iso = _utc_now_iso()
        checkin_id = f"CHK-{uuid4().hex[:6].upper()}"

        checkin = CheckIn(
            checkin_id=checkin_id,
            assignment_id=assignment_data["assignment_id"],
            area_name=assignment_data["area_name"],
            enumerator_name=assignment_data["enumerator_name"],
            completed_households=payload.completed_households,
            total_assigned_households=payload.total_assigned_households,
            notes=payload.notes.strip() if payload.notes else None,
            attachment_key=payload.attachment_key,
            submitted_at=now_iso,
        )

        # Write check-in item
        checkin_item = _to_dynamo_value(
            {
                "pk": "CHECKIN",
                "sk": f"{now_iso}#{checkin_id}",
                **checkin.model_dump(),
            }
        )
        self._table.put_item(Item=checkin_item)

        # Update assignment progress attributes
        new_status = _compute_status(
            payload.completed_households,
            payload.total_assigned_households,
            float(assignment_data["target_completion_pct"]),
        )
        self._table.update_item(
            Key={"pk": "ASSIGNMENT", "sk": payload.assignment_id},
            UpdateExpression=(
                "SET completed_households = :c, assigned_households = :a, "
                "#st = :s, last_updated = :u"
            ),
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={
                ":c": payload.completed_households,
                ":a": payload.total_assigned_households,
                ":s": new_status,
                ":u": now_iso,
            },
        )
        return checkin

    def seed_synthetic_data(self) -> tuple[int, int]:
        assignments = get_seed_assignments()
        checkins = get_seed_checkins()

        with self._table.batch_writer() as batch:
            for a in assignments:
                batch.put_item(
                    Item=_to_dynamo_value(
                        {
                            "pk": "ASSIGNMENT",
                            "sk": a.assignment_id,
                            **a.model_dump(),
                        }
                    )
                )
            for c in checkins:
                batch.put_item(
                    Item=_to_dynamo_value(
                        {
                            "pk": "CHECKIN",
                            "sk": f"{c.submitted_at}#{c.checkin_id}",
                            **c.model_dump(),
                        }
                    )
                )

        return len(assignments), len(checkins)


_local_store_singleton = LocalMemoryStore()


def get_data_store(settings: Settings) -> FieldDataStore:
    """Return either the DynamoDB store or the local in-memory store."""
    if settings.data_backend.lower() == "aws":
        return DynamoDBStore(settings)
    return _local_store_singleton
