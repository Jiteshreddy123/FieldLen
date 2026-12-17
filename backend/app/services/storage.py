"""Real SQLite persistence and SQLite FTS5 full-text search for FieldLens."""

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.config import Settings
from app.data.synthetic_seed import get_seed_assignments, get_seed_checkins
from app.models import Assignment, AssignmentStatus, CheckIn, CheckInCreate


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


class SQLiteFieldStore:
    """Persistent SQLite + FTS5 data store for assignments and check-ins."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema_and_seed()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema_and_seed(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS assignments (
                    assignment_id TEXT PRIMARY KEY,
                    area_id TEXT NOT NULL,
                    area_name TEXT NOT NULL,
                    enumerator_name TEXT NOT NULL,
                    assigned_households INTEGER NOT NULL,
                    completed_households INTEGER NOT NULL,
                    target_completion_pct REAL NOT NULL,
                    status TEXT NOT NULL,
                    last_updated TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS checkins (
                    checkin_id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL,
                    area_name TEXT NOT NULL,
                    enumerator_name TEXT NOT NULL,
                    completed_households INTEGER NOT NULL,
                    total_assigned_households INTEGER NOT NULL,
                    notes TEXT,
                    attachment_key TEXT,
                    submitted_at TEXT NOT NULL,
                    FOREIGN KEY (assignment_id) REFERENCES assignments(assignment_id)
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS checkins_fts USING fts5(
                    checkin_id UNINDEXED,
                    assignment_id,
                    area_name,
                    enumerator_name,
                    notes
                );
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM assignments").fetchone()[0]
            if count == 0:
                self._insert_seed_records(conn)

    def _insert_seed_records(self, conn: sqlite3.Connection) -> tuple[int, int]:
        assignments = get_seed_assignments()
        checkins = get_seed_checkins()

        conn.execute("DELETE FROM checkins_fts")
        conn.execute("DELETE FROM checkins")
        conn.execute("DELETE FROM assignments")

        conn.executemany(
            """
            INSERT INTO assignments (
                assignment_id, area_id, area_name, enumerator_name,
                assigned_households, completed_households,
                target_completion_pct, status, last_updated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    a.assignment_id,
                    a.area_id,
                    a.area_name,
                    a.enumerator_name,
                    a.assigned_households,
                    a.completed_households,
                    a.target_completion_pct,
                    a.status,
                    a.last_updated,
                )
                for a in assignments
            ],
        )

        conn.executemany(
            """
            INSERT INTO checkins (
                checkin_id, assignment_id, area_name, enumerator_name,
                completed_households, total_assigned_households,
                notes, attachment_key, submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    c.checkin_id,
                    c.assignment_id,
                    c.area_name,
                    c.enumerator_name,
                    c.completed_households,
                    c.total_assigned_households,
                    c.notes,
                    c.attachment_key,
                    c.submitted_at,
                )
                for c in checkins
            ],
        )

        conn.executemany(
            """
            INSERT INTO checkins_fts (
                checkin_id, assignment_id, area_name, enumerator_name, notes
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [
                (
                    c.checkin_id,
                    c.assignment_id,
                    c.area_name,
                    c.enumerator_name,
                    c.notes or "",
                )
                for c in checkins
            ],
        )

        return len(assignments), len(checkins)

    def list_assignments(self) -> list[Assignment]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM assignments ORDER BY assignment_id ASC"
            ).fetchall()
        return [Assignment(**dict(r)) for r in rows]

    def list_checkins(self) -> list[CheckIn]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM checkins ORDER BY submitted_at DESC"
            ).fetchall()
        return [CheckIn(**dict(r)) for r in rows]

    def create_checkin(self, payload: CheckInCreate) -> CheckIn:
        now_iso = _utc_now_iso()
        checkin_id = f"CHK-{uuid4().hex[:6].upper()}"

        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM assignments WHERE assignment_id = ?",
                (payload.assignment_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Assignment '{payload.assignment_id}' not found.")

            assignment = Assignment(**dict(row))
            cleaned_notes = payload.notes.strip() if payload.notes else None

            checkin = CheckIn(
                checkin_id=checkin_id,
                assignment_id=assignment.assignment_id,
                area_name=assignment.area_name,
                enumerator_name=assignment.enumerator_name,
                completed_households=payload.completed_households,
                total_assigned_households=payload.total_assigned_households,
                notes=cleaned_notes,
                attachment_key=payload.attachment_key,
                submitted_at=now_iso,
            )

            conn.execute(
                """
                INSERT INTO checkins (
                    checkin_id, assignment_id, area_name, enumerator_name,
                    completed_households, total_assigned_households,
                    notes, attachment_key, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    checkin.checkin_id,
                    checkin.assignment_id,
                    checkin.area_name,
                    checkin.enumerator_name,
                    checkin.completed_households,
                    checkin.total_assigned_households,
                    checkin.notes,
                    checkin.attachment_key,
                    checkin.submitted_at,
                ),
            )

            conn.execute(
                """
                INSERT INTO checkins_fts (
                    checkin_id, assignment_id, area_name, enumerator_name, notes
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    checkin.checkin_id,
                    checkin.assignment_id,
                    checkin.area_name,
                    checkin.enumerator_name,
                    checkin.notes or "",
                ),
            )

            new_status = _compute_status(
                payload.completed_households,
                payload.total_assigned_households,
                assignment.target_completion_pct,
            )
            conn.execute(
                """
                UPDATE assignments
                SET completed_households = ?, assigned_households = ?,
                    status = ?, last_updated = ?
                WHERE assignment_id = ?
                """,
                (
                    payload.completed_households,
                    payload.total_assigned_households,
                    new_status,
                    now_iso,
                    assignment.assignment_id,
                ),
            )
        return checkin

    def search_checkins(self, query: str) -> tuple[str, list[CheckIn]]:
        cleaned = query.strip()
        if not cleaned:
            return "sqlite_all", self.list_checkins()

        # Tokenize safely for FTS5 prefix matching (avoids FTS syntax errors on punctuation)
        tokens = re.findall(r"[A-Za-z0-9_-]+", cleaned)
        if not tokens:
            return "sqlite_all", self.list_checkins()

        fts_expr = " AND ".join(f'"{t}"*' for t in tokens)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.*
                FROM checkins c
                JOIN checkins_fts f ON c.checkin_id = f.checkin_id
                WHERE checkins_fts MATCH ?
                ORDER BY c.submitted_at DESC
                """,
                (fts_expr,),
            ).fetchall()

            # Fallback to LIKE for partial substring inside hyphenated IDs (e.g. "203")
            if not rows:
                like_pattern = f"%{cleaned}%"
                rows = conn.execute(
                    """
                    SELECT * FROM checkins
                    WHERE checkin_id LIKE ? OR assignment_id LIKE ?
                       OR area_name LIKE ? OR enumerator_name LIKE ?
                       OR COALESCE(notes, '') LIKE ?
                    ORDER BY submitted_at DESC
                    """,
                    (like_pattern,) * 5,
                ).fetchall()

        return "sqlite_fts5", [CheckIn(**dict(r)) for r in rows]

    def seed_synthetic_data(self) -> tuple[int, int]:
        with self._connect() as conn:
            return self._insert_seed_records(conn)


def get_data_store(settings: Settings) -> SQLiteFieldStore:
    """Return the SQLite field data store."""
    return SQLiteFieldStore(settings.resolved_db_path)
