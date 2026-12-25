"""Repository layer: the only code that reads or writes uploads, employees and summaries (PRO-30).

`Repository` is the interface the job runner and API depend on. Two implementations:

- `InMemoryRepository` (here): same rules as the database, including the lease
  logic of `claim_upload()`. Used by tests and for running without Supabase.
- `SupabaseRepository` (`app/db/supabase_repository.py`): the service-role client.

Requirements: FR-004 (durable, idempotent jobs), FR-005 (status and recovery),
FR-022 (server-side filtered list), NFR-008 (at most 500 rows per page).
Full account numbers live in the stored rows (DEC-030); nothing here returns
them to callers outside the backend, and API projections must mask them.
"""

from __future__ import annotations

import copy
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Protocol, Sequence, Tuple

from app.domain.detection import EmployeeResult, PayrollRecord
from app.domain.parsing import Bank, EmployeeRow

MAX_PAGE = 500  # NFR-008
RETRIES_EXHAUSTED = "Analysis did not finish after retries"
STATUSES = ("queued", "processing", "completed", "failed")
REVIEW_STATUSES = ("OPEN", "CONFIRMED_GHOST", "CLEARED", "ESCALATED")
SORT_FIELDS = ("row_number", "fraud_score")

Clock = Callable[[], datetime]


# datetime.UTC needs Python 3.11; this keeps the module importable on older local interpreters.
UTC = timezone.utc  # noqa: UP017


def utc_now() -> datetime:
    return datetime.now(UTC)


# --- Models ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Upload:
    id: str
    filename: str
    pay_period: date  # first day of the month (DEC-026)
    total_rows: int
    columns: FrozenSet[str]  # canonical columns present in the file, for rules_skipped
    status: str = "queued"
    attempts: int = 0
    lease_expires_at: Optional[datetime] = None
    error: Optional[str] = None  # generic message only, never row data
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


@dataclass(frozen=True)
class StoredEmployee:
    """An employees row: the parsed input plus analysis output and review state."""

    upload_id: str
    row: EmployeeRow
    fraud_score: Optional[int] = None
    classification: Optional[str] = None
    red_flags: Tuple[Dict[str, str], ...] = ()
    rules: Tuple[str, ...] = ()
    review_status: str = "OPEN"
    id: Optional[str] = None  # employees.id (uuid), set once stored
    review_note: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    review_reason: Optional[str] = None  # PRO-53 reason code; None while OPEN


@dataclass(frozen=True)
class EmployeeQuery:
    """FR-022 filters. `limit` is required and capped at MAX_PAGE."""

    limit: int
    offset: int = 0
    classification: Optional[str] = None
    rule: Optional[str] = None
    review_status: Optional[str] = None
    flagged_only: bool = False  # classification <> VERIFIED (FR-021)
    sort_by: str = "row_number"
    sort_order: str = "asc"

    def __post_init__(self) -> None:
        if not 1 <= self.limit <= MAX_PAGE:
            raise ValueError(f"limit must be 1 to {MAX_PAGE}")
        if self.offset < 0:
            raise ValueError("offset must be >= 0")
        if self.sort_by not in SORT_FIELDS or self.sort_order not in ("asc", "desc"):
            raise ValueError("unsupported sort")
        if self.review_status is not None and self.review_status not in REVIEW_STATUSES:
            raise ValueError("unknown review_status")


@dataclass(frozen=True)
class Page:
    items: Tuple[StoredEmployee, ...]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True)
class Summary:
    upload_id: str
    data: Dict  # detection summary (docs/api_contract.md)
    analysis_duration_seconds: float
    processed_at: datetime


@dataclass(frozen=True)
class AuditEntry:
    """One append-only audit_log row (FR-044). `before`/`after` hold changed fields only, masked."""

    action: str
    target_type: str
    target_id: Optional[str] = None
    actor_id: Optional[str] = None  # None = system
    before: Optional[Dict[str, Any]] = None
    after: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = field(default=None, compare=False)  # set by the store


# --- Interface ---------------------------------------------------------------------------------


class Repository(Protocol):
    def create_upload(
        self,
        filename: str,
        pay_period: date,
        rows: Sequence[EmployeeRow],
        columns: FrozenSet[str],
        created_by: Optional[str] = None,
    ) -> Upload:
        """Store the upload as `queued` and its rows (analysis columns empty)."""

    def get_upload(self, upload_id: str) -> Optional[Upload]: ...

    def list_uploads(self, limit: int, offset: int) -> Tuple[List[Upload], int]: ...

    def claim(self, upload_id: str, lease_seconds: int, max_attempts: int) -> Optional[Upload]:
        """Atomically take the job (same rules as SQL `claim_upload()`); None if not claimable."""

    def load_records(self, upload_id: str) -> List[PayrollRecord]:
        """Detection input for the upload, in row order."""

    def write_results(self, upload_id: str, results: Sequence[EmployeeResult]) -> None:
        """Overwrite the analysis columns for these rows (idempotent). Called in chunks."""

    def upsert_summary(self, upload_id: str, data: Dict, duration_seconds: float) -> None:
        """Insert or replace the one summary row for the upload (idempotent)."""

    def get_summary(self, upload_id: str) -> Optional[Summary]: ...

    def complete(self, upload_id: str) -> None: ...

    def release(self, upload_id: str, error: str) -> None:
        """A run failed but attempts remain: back to `queued`, lease cleared."""

    def fail(self, upload_id: str, error: str) -> None: ...

    def recover_expired(self, max_attempts: int) -> Tuple[List[str], List[str]]:
        """Requeue `processing` uploads whose lease expired; fail those out of attempts.

        Returns (requeued ids, failed ids).
        """

    def queued_ids(self, max_attempts: int) -> List[str]:
        """Uploads waiting to run (status `queued`, attempts left), oldest first."""

    def list_employees(self, upload_id: str, query: EmployeeQuery) -> Page: ...

    def get_employee(self, employee_id: str) -> Optional[StoredEmployee]: ...

    def all_employees(self, upload_id: str) -> List[StoredEmployee]:
        """Every row of an upload in row order, without names (the network graph, PRO-39)."""

    def list_banks(self) -> List[Bank]:
        """Every bank in the bank table, active or not (the parser warns on inactive ones)."""

    def append_audit(self, entry: AuditEntry) -> None: ...

    def review_employee(
        self,
        employee_id: str,
        expected: str,
        status: str,
        reason_code: Optional[str],
        note: str,
        reviewer_id: str,
        reviewed_at: datetime,
        audit: AuditEntry,
    ) -> bool:
        """Apply a review only if review_status is still `expected`, together with its audit row.

        Returns False (and writes nothing) when the status changed in the meantime (FR-024).
        """

    def list_audit(self, target_type: str, target_id: str, action: str) -> List[AuditEntry]:
        """Audit rows for one target and action, oldest first."""


# --- In-memory implementation -------------------------------------------------------------------


@dataclass
class _State:
    uploads: Dict[str, Upload] = field(default_factory=dict)
    employees: Dict[str, List[StoredEmployee]] = field(default_factory=dict)
    summaries: Dict[str, Summary] = field(default_factory=dict)
    audit: List[AuditEntry] = field(default_factory=list)


class InMemoryRepository:
    """Thread-safe, single-process stand-in with the database's semantics."""

    def __init__(self, clock: Clock = utc_now, banks: Sequence[Bank] = ()) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._state = _State()
        self._banks = list(banks)
        self.write_calls = 0  # how many result chunks were written (for tests)

    # uploads

    def create_upload(self, filename, pay_period, rows, columns, created_by=None) -> Upload:
        upload = Upload(
            id=str(uuid.uuid4()),
            filename=filename,
            pay_period=pay_period,
            total_rows=len(rows),
            columns=frozenset(columns),
            created_by=created_by,
            created_at=self._clock(),
        )
        with self._lock:
            self._state.uploads[upload.id] = upload
            self._state.employees[upload.id] = [StoredEmployee(upload.id, r, id=str(uuid.uuid4())) for r in rows]
        return upload

    def get_upload(self, upload_id: str) -> Optional[Upload]:
        with self._lock:
            return self._state.uploads.get(upload_id)

    def list_uploads(self, limit: int, offset: int) -> Tuple[List[Upload], int]:
        with self._lock:
            ordered = sorted(self._state.uploads.values(), key=lambda u: (u.created_at, u.id), reverse=True)
        return ordered[offset : offset + limit], len(ordered)

    def _set(self, upload_id: str, **changes) -> None:
        upload = self._state.uploads[upload_id]
        self._state.uploads[upload_id] = replace(upload, **changes)

    def claim(self, upload_id: str, lease_seconds: int, max_attempts: int) -> Optional[Upload]:
        now = self._clock()
        with self._lock:
            u = self._state.uploads.get(upload_id)
            if u is None or u.attempts >= max_attempts:
                return None
            expired = u.status == "processing" and u.lease_expires_at is not None and u.lease_expires_at < now
            if u.status != "queued" and not expired:
                return None
            self._set(
                upload_id,
                status="processing",
                attempts=u.attempts + 1,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                error=None,
            )
            return self._state.uploads[upload_id]

    def complete(self, upload_id: str) -> None:
        with self._lock:
            self._set(upload_id, status="completed", lease_expires_at=None, error=None, completed_at=self._clock())

    def release(self, upload_id: str, error: str) -> None:
        with self._lock:
            self._set(upload_id, status="queued", lease_expires_at=None, error=error)

    def fail(self, upload_id: str, error: str) -> None:
        with self._lock:
            self._set(upload_id, status="failed", lease_expires_at=None, error=error, completed_at=self._clock())

    def recover_expired(self, max_attempts: int) -> Tuple[List[str], List[str]]:
        now = self._clock()
        requeued, failed = [], []
        with self._lock:
            for u in list(self._state.uploads.values()):
                expired = u.status == "processing" and u.lease_expires_at is not None and u.lease_expires_at < now
                stuck_queued = u.status == "queued" and u.attempts >= max_attempts
                if (expired and u.attempts >= max_attempts) or stuck_queued:
                    self._set(u.id, status="failed", lease_expires_at=None, error=RETRIES_EXHAUSTED)
                    failed.append(u.id)
                elif expired:
                    self._set(u.id, status="queued", lease_expires_at=None)
                    requeued.append(u.id)
        return sorted(requeued), sorted(failed)

    def queued_ids(self, max_attempts: int) -> List[str]:
        with self._lock:
            waiting = [u for u in self._state.uploads.values() if u.status == "queued" and u.attempts < max_attempts]
        return [u.id for u in sorted(waiting, key=lambda u: (u.created_at, u.id))]

    # employees

    def load_records(self, upload_id: str) -> List[PayrollRecord]:
        with self._lock:
            return [e.row.to_record() for e in self._state.employees.get(upload_id, [])]

    def write_results(self, upload_id: str, results: Sequence[EmployeeResult]) -> None:
        with self._lock:
            stored = self._state.employees[upload_id]
            index = {e.row.row_number: i for i, e in enumerate(stored)}
            for r in results:
                i = index[r.row_number]
                stored[i] = replace(
                    stored[i],
                    fraud_score=r.fraud_score,
                    classification=r.classification,
                    red_flags=tuple(copy.deepcopy(f) for f in r.red_flags),
                    rules=r.rules,
                )
            self.write_calls += 1

    def list_employees(self, upload_id: str, query: EmployeeQuery) -> Page:
        with self._lock:
            rows = list(self._state.employees.get(upload_id, []))
        if query.classification:
            rows = [e for e in rows if e.classification == query.classification]
        if query.flagged_only:
            rows = [e for e in rows if e.classification not in (None, "VERIFIED")]
        if query.rule:
            rows = [e for e in rows if query.rule in e.rules]
        if query.review_status:
            rows = [e for e in rows if e.review_status == query.review_status]
        reverse = query.sort_order == "desc"
        if query.sort_by == "fraud_score":
            # Stable order for ties: row number ascending, like `order(fraud_score).order(row_number)`.
            rows.sort(key=lambda e: e.row.row_number)
            rows.sort(key=lambda e: e.fraud_score or 0, reverse=reverse)
        else:
            rows.sort(key=lambda e: e.row.row_number, reverse=reverse)
        return Page(
            items=tuple(rows[query.offset : query.offset + query.limit]),
            total=len(rows),
            limit=query.limit,
            offset=query.offset,
        )

    def all_employees(self, upload_id: str) -> List[StoredEmployee]:
        with self._lock:
            rows = list(self._state.employees.get(upload_id, []))
        return [replace(e, row=replace(e.row, name="")) for e in sorted(rows, key=lambda e: e.row.row_number)]

    def get_employee(self, employee_id: str) -> Optional[StoredEmployee]:
        with self._lock:
            for rows in self._state.employees.values():
                for e in rows:
                    if e.id == employee_id:
                        return e
        return None

    # reference data and audit

    def list_banks(self) -> List[Bank]:
        return list(self._banks)

    def append_audit(self, entry: AuditEntry) -> None:
        with self._lock:
            self._append_audit_locked(entry)

    def _append_audit_locked(self, entry: AuditEntry) -> None:
        self._state.audit.append(replace(copy.deepcopy(entry), created_at=entry.created_at or self._clock()))

    def review_employee(
        self, employee_id, expected, status, reason_code, note, reviewer_id, reviewed_at, audit
    ) -> bool:
        with self._lock:
            for rows in self._state.employees.values():
                for i, e in enumerate(rows):
                    if e.id != employee_id:
                        continue
                    if e.review_status != expected:
                        return False
                    rows[i] = replace(
                        e,
                        review_status=status,
                        review_reason=reason_code,
                        review_note=note,
                        reviewed_by=reviewer_id,
                        reviewed_at=reviewed_at,
                    )
                    self._append_audit_locked(audit)
                    return True
        return False

    def list_audit(self, target_type: str, target_id: str, action: str) -> List[AuditEntry]:
        with self._lock:
            return [
                copy.deepcopy(a)
                for a in self._state.audit
                if (a.target_type, a.target_id, a.action) == (target_type, target_id, action)
            ]

    @property
    def audit_log(self) -> List[AuditEntry]:
        with self._lock:
            return list(self._state.audit)

    # summaries

    def upsert_summary(self, upload_id: str, data: Dict, duration_seconds: float) -> None:
        with self._lock:
            self._state.summaries[upload_id] = Summary(
                upload_id, copy.deepcopy(data), round(duration_seconds, 3), self._clock()
            )

    def get_summary(self, upload_id: str) -> Optional[Summary]:
        with self._lock:
            return self._state.summaries.get(upload_id)
