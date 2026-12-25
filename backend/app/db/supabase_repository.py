"""Supabase implementation of the repository (PRO-30), using the service-role client.

Schema: `supabase/migrations/0001_init.sql` to `0003_mvp_schema_alignment.sql`
(PRO-27), matching the MVP data model in `docs/data_model.md` (PR #16): `department`,
nullable `bank_code`, `uploads.pay_period`/`source_columns`, the summary columns
(`estimated_annual_exposure`, `department_breakdown`, `rules_skipped`,
`rule_config`, `as_of`) and the `banks` table ([ASSUMPTION] its columns, Q-025).
`tests/test_migrations.py` checks every column used here exists.

Not yet exercised against a live project (no Supabase project yet, PRO-20); the
tests check the queries it sends with a recording client.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

from app.db.repository import (
    RETRIES_EXHAUSTED,
    AuditEntry,
    Clock,
    EmployeeQuery,
    Page,
    StoredEmployee,
    Summary,
    Upload,
    utc_now,
)
from app.domain.detection import EmployeeResult, PayrollRecord
from app.domain.parsing import Bank, EmployeeRow

INSERT_CHUNK = 500
READ_PAGE = 1000  # PostgREST's default max rows per request

EMPLOYEE_COLUMNS = (
    "id,upload_id,row_number,employee_ref,name,department,salary,bank_account,bank_name,bank_code,"
    "biometric_id,attendance_rate,employment_date,fraud_score,classification,red_flags,rules,"
    "review_status,review_reason,review_note,reviewed_by,reviewed_at"
)
RECORD_COLUMNS = (
    "row_number,employee_ref,department,salary,bank_account,bank_code,bank_name,"
    "biometric_id,attendance_rate,employment_date"
)
# The network graph reads no names or review notes (PRO-39).
GRAPH_COLUMNS = (
    "id,upload_id,row_number,employee_ref,department,salary,bank_account,bank_name,bank_code,"
    "biometric_id,fraud_score,classification,rules,review_status"
)
SUMMARY_FIELDS = (
    "total_employees",
    "flagged_count",
    "classification_counts",
    "estimated_annual_exposure",
    "fraud_breakdown",
    "department_breakdown",
    "rules_skipped",
    "rule_config",
    "as_of",
)


def _dt(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _d(value: Optional[str]) -> Optional[date]:
    return date.fromisoformat(value[:10]) if value else None


def _num(value: Any) -> Optional[float]:
    return None if value is None else float(value)


def _upload(row: Dict) -> Upload:
    return Upload(
        id=row["id"],
        filename=row["filename"],
        pay_period=_d(row["pay_period"]),  # type: ignore[arg-type]
        total_rows=row["total_rows"],
        columns=frozenset(row.get("source_columns") or ()),
        status=row["status"],
        attempts=row["attempts"],
        lease_expires_at=_dt(row.get("lease_expires_at")),
        error=row.get("error"),
        created_by=row.get("created_by"),
        created_at=_dt(row.get("created_at")),
        completed_at=_dt(row.get("completed_at")),
    )


def _employee_row(row: Dict) -> EmployeeRow:
    return EmployeeRow(
        row_number=row["row_number"],
        employee_ref=row["employee_ref"],
        name=row.get("name") or "",
        department=row["department"],
        salary=float(row["salary"]),
        bank_account=row["bank_account"],
        bank_name=row.get("bank_name"),
        bank_code=row.get("bank_code"),
        biometric_id=row.get("biometric_id"),
        attendance_rate=_num(row.get("attendance_rate")),
        employment_date=_d(row.get("employment_date")),
    )


def _stored(r: Dict) -> StoredEmployee:
    return StoredEmployee(
        upload_id=r["upload_id"],
        row=_employee_row(r),
        fraud_score=None if r.get("fraud_score") is None else int(float(r["fraud_score"])),
        classification=r.get("classification"),
        red_flags=tuple(r.get("red_flags") or ()),
        rules=tuple(r.get("rules") or ()),
        review_status=r.get("review_status") or "OPEN",
        id=r["id"],
        review_note=r.get("review_note"),
        review_reason=r.get("review_reason"),
        reviewed_by=r.get("reviewed_by"),
        reviewed_at=_dt(r.get("reviewed_at")),
    )


class SupabaseRepository:
    def __init__(self, client, clock: Clock = utc_now) -> None:
        self._db = client
        self._clock = clock

    # --- uploads -----------------------------------------------------------------------------

    def create_upload(
        self,
        filename: str,
        pay_period: date,
        rows: Sequence[EmployeeRow],
        columns: FrozenSet[str],
        created_by: Optional[str] = None,
    ) -> Upload:
        inserted = (
            self._db.table("uploads")
            .insert(
                {
                    "filename": filename,
                    "pay_period": pay_period.isoformat(),
                    "total_rows": len(rows),
                    "source_columns": sorted(columns),
                    "status": "queued",
                    "created_by": created_by,
                }
            )
            .execute()
            .data[0]
        )
        upload = _upload(inserted)
        try:
            for start in range(0, len(rows), INSERT_CHUNK):
                chunk = rows[start : start + INSERT_CHUNK]
                self._db.table("employees").insert([self._employee_insert(upload.id, r) for r in chunk]).execute()
        except Exception:
            # Leave no half-stored upload behind; employees cascade.
            self._db.table("uploads").delete().eq("id", upload.id).execute()
            raise
        return upload

    @staticmethod
    def _employee_insert(upload_id: str, r: EmployeeRow) -> Dict:
        return {
            "upload_id": upload_id,
            "row_number": r.row_number,
            "employee_ref": r.employee_ref,
            "name": r.name,
            "department": r.department,
            "salary": r.salary,
            "bank_account": r.bank_account,
            "bank_name": r.bank_name,
            "bank_code": r.bank_code,
            "biometric_id": r.biometric_id,
            "attendance_rate": r.attendance_rate,
            "employment_date": r.employment_date.isoformat() if r.employment_date else None,
        }

    def get_upload(self, upload_id: str) -> Optional[Upload]:
        data = self._db.table("uploads").select("*").eq("id", upload_id).limit(1).execute().data
        return _upload(data[0]) if data else None

    def list_uploads(self, limit: int, offset: int) -> Tuple[List[Upload], int]:
        res = (
            self._db.table("uploads")
            .select("*", count="exact")
            .order("created_at", desc=True)
            .order("id", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
        return [_upload(r) for r in res.data], res.count or 0

    def claim(self, upload_id: str, lease_seconds: int, max_attempts: int) -> Optional[Upload]:
        data = (
            self._db.rpc(
                "claim_upload",
                {"p_upload_id": upload_id, "p_lease_seconds": lease_seconds, "p_max_attempts": max_attempts},
            )
            .execute()
            .data
        )
        return _upload(data[0]) if data else None

    def _update(self, upload_id: str, changes: Dict) -> None:
        self._db.table("uploads").update(changes).eq("id", upload_id).execute()

    def complete(self, upload_id: str) -> None:
        self._update(
            upload_id,
            {"status": "completed", "lease_expires_at": None, "error": None, "completed_at": self._clock().isoformat()},
        )

    def release(self, upload_id: str, error: str) -> None:
        self._update(upload_id, {"status": "queued", "lease_expires_at": None, "error": error})

    def fail(self, upload_id: str, error: str) -> None:
        self._update(
            upload_id,
            {"status": "failed", "lease_expires_at": None, "error": error, "completed_at": self._clock().isoformat()},
        )

    def recover_expired(self, max_attempts: int) -> Tuple[List[str], List[str]]:
        now = self._clock().isoformat()
        done = {"status": "failed", "lease_expires_at": None, "error": RETRIES_EXHAUSTED}
        failed = (
            self._db.table("uploads")
            .update({**done, "completed_at": now})
            .eq("status", "processing")
            .lt("lease_expires_at", now)
            .gte("attempts", max_attempts)
            .execute()
            .data
        )
        failed += (
            self._db.table("uploads")
            .update({**done, "completed_at": now})
            .eq("status", "queued")
            .gte("attempts", max_attempts)
            .execute()
            .data
        )
        requeued = (
            self._db.table("uploads")
            .update({"status": "queued", "lease_expires_at": None})
            .eq("status", "processing")
            .lt("lease_expires_at", now)
            .lt("attempts", max_attempts)
            .execute()
            .data
        )
        return sorted(r["id"] for r in requeued), sorted(r["id"] for r in failed)

    def queued_ids(self, max_attempts: int) -> List[str]:
        data = (
            self._db.table("uploads")
            .select("id")
            .eq("status", "queued")
            .lt("attempts", max_attempts)
            .order("created_at")
            .execute()
            .data
        )
        return [r["id"] for r in data]

    # --- employees ---------------------------------------------------------------------------

    def load_records(self, upload_id: str) -> List[PayrollRecord]:
        records: List[PayrollRecord] = []
        start = 0
        while True:
            page = (
                self._db.table("employees")
                .select(RECORD_COLUMNS)
                .eq("upload_id", upload_id)
                .order("row_number")
                .range(start, start + READ_PAGE - 1)
                .execute()
                .data
            )
            records.extend(_employee_row({**r, "name": ""}).to_record() for r in page)
            if len(page) < READ_PAGE:
                return records
            start += READ_PAGE

    def write_results(self, upload_id: str, results: Sequence[EmployeeResult]) -> None:
        rows = [
            {
                "row_number": r.row_number,
                "fraud_score": r.fraud_score,
                "classification": r.classification,
                "red_flags": list(r.red_flags),
                "rules": list(r.rules),
            }
            for r in results
        ]
        updated = self._db.rpc("write_analysis_results", {"p_upload_id": upload_id, "p_rows": rows}).execute().data
        if updated != len(rows):
            raise RuntimeError(f"wrote {updated} of {len(rows)} result rows")

    def list_employees(self, upload_id: str, query: EmployeeQuery) -> Page:
        q = self._db.table("employees").select(EMPLOYEE_COLUMNS, count="exact").eq("upload_id", upload_id)
        if query.classification:
            q = q.eq("classification", query.classification)
        if query.flagged_only:
            q = q.neq("classification", "VERIFIED")
        if query.rule:
            q = q.contains("rules", [query.rule])
        if query.review_status:
            q = q.eq("review_status", query.review_status)
        q = q.order(query.sort_by, desc=query.sort_order == "desc")
        if query.sort_by != "row_number":
            q = q.order("row_number")
        res = q.range(query.offset, query.offset + query.limit - 1).execute()
        items = tuple(_stored(r) for r in res.data)
        return Page(items=items, total=res.count or 0, limit=query.limit, offset=query.offset)

    def get_employee(self, employee_id: str) -> Optional[StoredEmployee]:
        data = self._db.table("employees").select(EMPLOYEE_COLUMNS).eq("id", employee_id).limit(1).execute().data
        return _stored(data[0]) if data else None

    def all_employees(self, upload_id: str) -> List[StoredEmployee]:
        rows: List[StoredEmployee] = []
        start = 0
        while True:
            page = (
                self._db.table("employees")
                .select(GRAPH_COLUMNS)
                .eq("upload_id", upload_id)
                .order("row_number")
                .range(start, start + READ_PAGE - 1)
                .execute()
                .data
            )
            rows.extend(_stored(r) for r in page)
            if len(page) < READ_PAGE:
                return rows
            start += READ_PAGE

    # --- reference data and audit ----------------------------------------------------------

    def list_banks(self) -> List[Bank]:
        data = self._db.table("banks").select("code,name,active,aliases").order("name").execute().data
        return [
            Bank(
                code=r["code"],
                name=r["name"],
                active=bool(r.get("active", True)),
                aliases=tuple(r.get("aliases") or ()),
            )
            for r in data
        ]

    def append_audit(self, entry: AuditEntry) -> None:
        self._db.table("audit_log").insert(
            {
                "actor_id": entry.actor_id,
                "action": entry.action,
                "target_type": entry.target_type,
                "target_id": entry.target_id,
                "before": entry.before,
                "after": entry.after,
            }
        ).execute()

    def review_employee(
        self, employee_id, expected, status, reason_code, note, reviewer_id, reviewed_at, audit
    ) -> bool:
        """Migration 0005's `review_employee`: conditional update and audit row in one transaction."""
        applied = (
            self._db.rpc(
                "review_employee",
                {
                    "p_employee_id": employee_id,
                    "p_expected": expected,
                    "p_status": status,
                    "p_reason": reason_code,
                    "p_note": note,
                    "p_reviewer": reviewer_id,
                    "p_reviewed_at": reviewed_at.isoformat(),
                    "p_audit_before": audit.before,
                    "p_audit_after": audit.after,
                },
            )
            .execute()
            .data
        )
        return applied is True

    def list_audit(self, target_type: str, target_id: str, action: str) -> List[AuditEntry]:
        data = (
            self._db.table("audit_log")
            .select("actor_id,action,target_type,target_id,before,after,created_at")
            .eq("target_type", target_type)
            .eq("target_id", target_id)
            .eq("action", action)
            .order("created_at")
            .order("id")
            .execute()
            .data
        )
        return [
            AuditEntry(
                action=r["action"],
                target_type=r["target_type"],
                target_id=r.get("target_id"),
                actor_id=r.get("actor_id"),
                before=r.get("before"),
                after=r.get("after"),
                created_at=_dt(r.get("created_at")),
            )
            for r in data
        ]

    # --- summaries ---------------------------------------------------------------------------

    def upsert_summary(self, upload_id: str, data: Dict, duration_seconds: float) -> None:
        row = {k: data[k] for k in SUMMARY_FIELDS}
        row.update(
            upload_id=upload_id,
            analysis_duration_seconds=round(duration_seconds, 3),
            processed_at=self._clock().isoformat(),
        )
        self._db.table("analysis_results").upsert(row, on_conflict="upload_id").execute()

    def get_summary(self, upload_id: str) -> Optional[Summary]:
        data = self._db.table("analysis_results").select("*").eq("upload_id", upload_id).limit(1).execute().data
        if not data:
            return None
        row = data[0]
        return Summary(
            upload_id=upload_id,
            data={k: row.get(k) for k in SUMMARY_FIELDS},
            analysis_duration_seconds=_num(row.get("analysis_duration_seconds")) or 0.0,
            processed_at=_dt(row.get("processed_at")),  # type: ignore[arg-type]
        )
