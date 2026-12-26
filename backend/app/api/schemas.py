"""Response models (docs/api_contract.md as updated in PR #16).

Projections are built here from repository objects, so internal fields (lease,
creator, source columns) never leak, and `bank_account` is always masked (NFR-003).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.db.repository import AuditEntry, StoredEmployee, Summary, Upload
from app.domain.masking import mask_account, mask_accounts_in_text
from app.domain.parsing import Bank, ParseIssue, describe


class IssueOut(BaseModel):
    """A row/column problem in an uploaded file. Never carries the cell value."""

    row: Optional[int] = None
    column: Optional[str] = None
    type: str
    message: str

    @classmethod
    def of(cls, issue: ParseIssue) -> IssueOut:
        return cls(row=issue.row, column=issue.column, type=issue.code, message=describe(issue))


class UploadOut(BaseModel):
    id: str
    filename: str
    pay_period: date
    total_rows: int
    status: str
    error: Optional[str] = None
    attempts: int
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    @classmethod
    def of(cls, u: Upload) -> UploadOut:
        return cls(
            id=u.id,
            filename=u.filename,
            pay_period=u.pay_period,
            total_rows=u.total_rows,
            status=u.status,
            error=u.error,
            attempts=u.attempts,
            created_at=u.created_at,
            completed_at=u.completed_at,
        )


class UploadCreated(UploadOut):
    """202 body: the queued upload plus what the parser accepted with a warning (FR-003, DATA-004)."""

    warnings: List[IssueOut] = []  # first 200; `quality` has the full counts
    quality: Dict[str, int] = {}
    dropped_columns: List[str] = []


class UploadPage(BaseModel):
    items: List[UploadOut]
    total: int
    limit: int
    offset: int


class AnalysisOut(BaseModel):
    upload_id: str
    as_of: Optional[str] = None
    total_employees: int
    flagged_count: int
    estimated_annual_exposure: Dict[str, float]
    classification_counts: Dict[str, int]
    fraud_breakdown: Dict[str, int]
    department_breakdown: List[Dict[str, Any]]
    rules_skipped: List[str] = []
    rule_config: Optional[Dict[str, Any]] = None
    analysis_duration_seconds: float
    processed_at: Optional[datetime] = None

    @classmethod
    def of(cls, s: Summary) -> AnalysisOut:
        d = s.data
        as_of = d.get("as_of")
        return cls(
            upload_id=s.upload_id,
            as_of=as_of.isoformat() if isinstance(as_of, date) else as_of,
            total_employees=d["total_employees"],
            flagged_count=d["flagged_count"],
            estimated_annual_exposure=d["estimated_annual_exposure"],
            classification_counts=d["classification_counts"],
            fraud_breakdown=d["fraud_breakdown"],
            department_breakdown=d["department_breakdown"],
            rules_skipped=list(d.get("rules_skipped") or ()),
            rule_config=d.get("rule_config"),
            analysis_duration_seconds=s.analysis_duration_seconds,
            processed_at=s.processed_at,
        )


def _masked_flag(flag: Dict[str, Any]) -> Dict[str, Any]:
    return {k: mask_accounts_in_text(v) if isinstance(v, str) else v for k, v in flag.items()}


class EmployeeOut(BaseModel):
    id: str
    upload_id: str
    row_number: int
    employee_ref: str
    name: str
    department: str
    salary: float
    bank_account: str  # always masked, ******1234
    bank_name: Optional[str] = None
    bank_code: Optional[str] = None
    biometric_id: Optional[str] = None
    attendance_rate: Optional[float] = None
    employment_date: Optional[date] = None
    fraud_score: Optional[float] = None
    classification: Optional[str] = None
    red_flags: List[Dict[str, Any]] = []
    rules: List[str] = []
    review_status: str
    review_note: Optional[str] = None
    review_reason: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None

    @classmethod
    def of(cls, e: StoredEmployee) -> EmployeeOut:
        r = e.row
        return cls(
            id=e.id or "",
            upload_id=e.upload_id,
            row_number=r.row_number,
            employee_ref=r.employee_ref,
            name=r.name,
            department=r.department,
            salary=r.salary,
            bank_account=mask_account(r.bank_account),
            bank_name=r.bank_name,
            bank_code=r.bank_code,
            biometric_id=r.biometric_id,
            attendance_rate=r.attendance_rate,
            employment_date=r.employment_date,
            fraud_score=e.fraud_score,
            classification=e.classification,
            # Evidence is masked by detection; mask again so a stored row can never leak one.
            red_flags=[_masked_flag(f) for f in e.red_flags],
            rules=list(e.rules),
            review_status=e.review_status,
            review_note=mask_accounts_in_text(e.review_note) if e.review_note else e.review_note,
            review_reason=e.review_reason,
            reviewed_by=e.reviewed_by,
            reviewed_at=e.reviewed_at,
        )


class EmployeePage(BaseModel):
    items: List[EmployeeOut]
    total: int
    limit: int
    offset: int


class BankOut(BaseModel):
    code: str
    name: str

    @classmethod
    def of(cls, b: Bank) -> BankOut:
        return cls(code=b.code, name=b.name)


class BankList(BaseModel):
    items: List[BankOut]


ReviewStatus = Literal["OPEN", "CLEARED", "CONFIRMED_GHOST", "ESCALATED"]


class ReviewIn(BaseModel):
    """PATCH body (FR-024). `expected_status` is the status the reviewer saw, so a stale
    screen cannot overwrite someone else's decision (409)."""

    status: ReviewStatus
    expected_status: ReviewStatus
    note: str
    reason_code: Optional[str] = Field(None, max_length=64)  # required for every decision except a reopen (PRO-53)


class ReviewEntryOut(BaseModel):
    """One review decision, read back from the append-only audit log."""

    from_status: Optional[str] = None
    to_status: Optional[str] = None
    reason_code: Optional[str] = None
    note: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None

    @classmethod
    def of(cls, a: AuditEntry) -> ReviewEntryOut:
        before, after = a.before or {}, a.after or {}
        note = after.get("review_note")
        return cls(
            from_status=before.get("review_status"),
            to_status=after.get("review_status"),
            reason_code=after.get("review_reason"),
            note=mask_accounts_in_text(note) if isinstance(note, str) else None,
            reviewed_by=a.actor_id,
            reviewed_at=after.get("reviewed_at") or a.created_at,
        )


class ReviewHistory(BaseModel):
    items: List[ReviewEntryOut]


class ReasonCodeOut(BaseModel):
    code: str
    label: str


class ReasonCodesOut(BaseModel):
    """The fixed reason codes for each review decision (PRO-53), for the review form."""

    statuses: Dict[str, List[ReasonCodeOut]]


class GraphComponentOut(BaseModel):
    id: int
    employees: int
    accounts: int
    biometrics: int
    flagged: int
    high_risk: int
    max_score: Optional[int] = None


class GraphNodeOut(BaseModel):
    """An employee, a shared account (masked) or a shared biometric ID (value never sent)."""

    id: str
    kind: Literal["employee", "account", "biometric"]
    component: int
    label: str
    employee_id: Optional[str] = None
    row_number: Optional[int] = None
    department: Optional[str] = None
    classification: Optional[str] = None
    fraud_score: Optional[int] = None
    review_status: Optional[str] = None
    rules: List[str] = []
    holders: Optional[int] = None
    bank: Optional[str] = None


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    kind: Literal["account", "biometric"]
    component: int


class NetworkOut(BaseModel):
    """GET /api/uploads/{id}/network (FR-025)."""

    upload_id: str
    include_unflagged: bool
    total_components: int
    components: List[GraphComponentOut]
    nodes: List[GraphNodeOut]
    edges: List[GraphEdgeOut]

    @classmethod
    def of(cls, upload_id: str, include_unflagged: bool, graph: Any) -> NetworkOut:
        return cls(
            upload_id=upload_id,
            include_unflagged=include_unflagged,
            total_components=graph.total_components,
            components=[GraphComponentOut(**vars(c)) for c in graph.components],
            nodes=[GraphNodeOut(**{**vars(n), "rules": list(n.rules)}) for n in graph.nodes],
            edges=[GraphEdgeOut(**vars(e)) for e in graph.edges],
        )
