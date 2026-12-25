"""Approved/blocked payee list for one upload (PRO-54, FR-026, DEC-029, DEC-030).

The MVP does not move money (DEC-029): its output is this list, which the client's
own payroll system pays from. A record is APPROVED when detection verified it, or a
reviewer cleared it; every other record is BLOCKED, with a fixed reason. Review
decisions win over the detection result.

Account numbers are always masked (`******1234`, NFR-003): full numbers never leave
the backend (DEC-030), so payroll staff match rows on `employee_ref`. Cells that a
spreadsheet would run as a formula are neutralised (CSV injection).
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass, replace
from typing import Dict, Iterator, Optional, Tuple

from app.db.repository import MAX_PAGE, EmployeeQuery, Repository, StoredEmployee
from app.domain.masking import mask_account

APPROVED = "APPROVED"
BLOCKED = "BLOCKED"

# Review decisions first; OPEN records fall through to their classification.
_BY_REVIEW: Dict[str, Tuple[str, str]] = {
    "CLEARED": (APPROVED, "Cleared by a reviewer"),
    "CONFIRMED_GHOST": (BLOCKED, "Confirmed ghost worker by a reviewer"),
    "ESCALATED": (BLOCKED, "Escalated; awaiting an approver"),
}
_BY_CLASSIFICATION: Dict[Optional[str], Tuple[str, str]] = {
    "VERIFIED": (APPROVED, "Verified; no rule reached the review threshold"),
    "REVIEW_REQUIRED": (BLOCKED, "Flagged for review; not yet reviewed"),
    "HIGH_RISK": (BLOCKED, "High risk; not yet reviewed"),
}
NOT_ANALYSED = (BLOCKED, "Not analysed")
UNKNOWN_REVIEW = (BLOCKED, "Unknown review status")

COLUMNS = (
    "row_number",
    "employee_ref",
    "name",
    "department",
    "salary",
    "bank_name",
    "bank_code",
    "bank_account",
    "payee_status",
    "reason",
    "classification",
    "fraud_score",
    "rules",
    "review_status",
)

# A spreadsheet runs a cell starting with one of these as a formula (OWASP CSV injection).
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def decide(classification: Optional[str], review_status: str) -> Tuple[str, str]:
    """(APPROVED or BLOCKED, reason). Anything unexpected fails closed: BLOCKED."""
    if review_status in _BY_REVIEW:
        return _BY_REVIEW[review_status]
    if review_status != "OPEN":
        return UNKNOWN_REVIEW
    return _BY_CLASSIFICATION.get(classification, NOT_ANALYSED)


def safe_cell(value: object) -> object:
    """Prefix text a spreadsheet would run as a formula with `'`, so it stays text."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def to_row(e: StoredEmployee) -> Tuple[object, ...]:
    status, reason = decide(e.classification, e.review_status)
    r = e.row
    values = (
        r.row_number,
        r.employee_ref,
        r.name,
        r.department,
        f"{r.salary:.2f}",
        r.bank_name or "",
        r.bank_code or "",
        mask_account(r.bank_account),
        status,
        reason,
        e.classification or "",
        "" if e.fraud_score is None else e.fraud_score,
        ";".join(e.rules),
        e.review_status,
    )
    return tuple(safe_cell(v) for v in values)


@dataclass(frozen=True)
class Export:
    """A filtered read of one upload in row order, fetched one page at a time (no full load)."""

    repo: Repository
    upload_id: str
    query: EmployeeQuery  # only its filters are used; paging and order are fixed here

    def __post_init__(self) -> None:
        fixed = replace(self.query, limit=MAX_PAGE, offset=0, sort_by="row_number", sort_order="asc")
        object.__setattr__(self, "query", fixed)

    def total(self) -> int:
        """Matching rows, from a one-row read. Run before streaming, so a failing store is a 500, not a cut file."""
        return self.repo.list_employees(self.upload_id, replace(self.query, limit=1)).total

    def employees(self) -> Iterator[StoredEmployee]:
        offset = 0
        while True:
            page = self.repo.list_employees(self.upload_id, replace(self.query, offset=offset))
            yield from page.items
            offset += len(page.items)
            if not page.items or offset >= page.total:
                return

    def csv_chunks(self) -> Iterator[str]:
        """A UTF-8 BOM (so Excel reads names correctly) and the header, then one chunk per page."""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")

        def take() -> str:
            text = buf.getvalue()
            buf.seek(0)
            buf.truncate()
            return text

        writer.writerow(COLUMNS)
        yield "﻿" + take()
        for n, e in enumerate(self.employees(), start=1):
            writer.writerow(to_row(e))
            if n % MAX_PAGE == 0:
                yield take()
        rest = take()
        if rest:
            yield rest

    def summary(self) -> Dict[str, object]:
        """Counts for the export screen (PRO-44): approved, blocked, and each reason."""
        statuses: Counter = Counter()
        reasons: Counter = Counter()
        for e in self.employees():
            status, reason = decide(e.classification, e.review_status)
            statuses[status] += 1
            reasons[(status, reason)] += 1
        ordered = sorted(reasons.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1]))
        return {
            "total": sum(statuses.values()),
            "approved": statuses[APPROVED],
            "blocked": statuses[BLOCKED],
            "reasons": [{"payee_status": s, "reason": r, "count": n} for (s, r), n in ordered],
        }
