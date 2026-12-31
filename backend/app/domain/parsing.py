"""Payroll CSV parsing and data-quality checks (PRO-29).

Spec: docs/data_model.md §3 (DQ-01 to DQ-10). Requirements: FR-001 to FR-003,
NFR-004, NFR-008, DATA-001 to DATA-004, DATA-009, DATA-010. Decisions: DEC-019
(no silent defaults), DEC-026 (minimum fields; unknown banks warn).

Pure module: bytes in, rows or a rejection out. No I/O, no clock (the caller
passes `as_of`), no database (the caller passes the bank directory).

Privacy: errors and warnings carry a row number, a column name and an error
code, never a cell value, so they are safe to return to the browser and to
log (NFR-004). Use `describe()` for a human-readable line.

Outcomes:
- the file is over the size cap: `UploadTooLarge` (HTTP 413);
- anything that makes the file unusable (encoding, missing required columns,
  too many rows, any invalid required value): `UploadRejected` (HTTP 400) with
  every issue found, capped at `MAX_REPORTED_ERRORS`;
- otherwise `ParsedUpload`, possibly with warnings (unknown or inactive bank,
  salary of zero, employment date after `as_of`) that do not block the upload.
"""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple

from app.domain.detection import PayrollRecord

MAX_ROWS = 50_000
MAX_REPORTED_ERRORS = 200

# --- Columns ---------------------------------------------------------------------------------

REQUIRED = ("employee_ref", "name", "department", "salary", "bank_account")  # plus bank_name or bank_code
BANK_COLUMNS = ("bank_name", "bank_code")
OPTIONAL = ("biometric_id", "attendance_rate", "employment_date")
CANONICAL = REQUIRED + BANK_COLUMNS + OPTIONAL

# Accepted header spellings, after normalisation (lower case, spaces and dashes as "_").
# Only columns used by a rule or the payee-list export are kept (DATA-010); everything
# else is dropped before storage.
ALIASES: Dict[str, str] = {
    **{a: "employee_ref" for a in ("employee_ref", "employee_id", "id", "staff_id", "staff_no", "employee_no")},
    **{a: "name" for a in ("name", "full_name", "employee_name", "staff_name")},
    **{a: "department" for a in ("department", "dept", "ministry", "mda", "agency")},
    **{a: "salary" for a in ("salary", "gross_salary", "monthly_salary", "gross_pay", "gross_monthly_salary")},
    **{a: "bank_account" for a in ("bank_account", "account_number", "account_no", "nuban", "bank_account_number")},
    **{a: "bank_name" for a in ("bank_name", "bank")},
    **{a: "bank_code" for a in ("bank_code",)},
    **{a: "biometric_id" for a in ("biometric_id", "biometric")},
    **{a: "attendance_rate" for a in ("attendance_rate", "attendance", "attendance_pct", "attendance_percent")},
    **{a: "employment_date" for a in ("employment_date", "hire_date", "date_of_employment", "start_date")},
}

_EMPTY_BIOMETRIC = {"", "0", "N/A", "NA", "NULL", "NONE", "-"}  # DQ-08
_NUBAN = re.compile(r"^\d{10}$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONEY_NOISE = re.compile(r"[,\s₦]|^NGN", re.IGNORECASE)

# --- Issues ----------------------------------------------------------------------------------

MESSAGES: Dict[str, str] = {
    # file
    "encoding": "the file is not UTF-8 text; save it as 'CSV UTF-8' and upload again",
    "empty": "the file has no header row",
    "no_rows": "the file has a header but no data rows",
    "too_many_rows": f"the file has more than {MAX_ROWS:,} data rows",
    "missing_column": "required column is missing",
    "missing_bank_column": "a bank_name or bank_code column is required",
    "duplicate_column": "two columns in the header mean the same field",
    "malformed_csv": "the file is not valid CSV",
    # row
    "required": "value is required",
    "invalid_number": "not a number",
    "negative": "must not be negative",
    "not_10_digits": "must be a 10-digit account number (check leading zeros were not lost)",
    "invalid_date": "not a date in YYYY-MM-DD format",
    "out_of_range": "must be between 0 and 100",
    "duplicate_ref": "employee ID appears on more than one row",
    "extra_fields": "row has more fields than the header",
    # warnings
    "unknown_bank": "bank not found in the bank list; row accepted",
    "inactive_bank": "bank is marked inactive in the bank list; row accepted",
    "zero_salary": "salary is 0; row accepted and flagged for review",
    "future_date": "employment date is after the pay period; row accepted and flagged for review",
}


@dataclass(frozen=True)
class ParseIssue:
    code: str
    row: Optional[int] = None  # 1-based data row (the header is not counted)
    column: Optional[str] = None  # canonical column name


def describe(issue: ParseIssue) -> str:
    """One readable line, e.g. "Row 12, salary: not a number". Never includes a cell value."""
    where = ", ".join(p for p in (f"Row {issue.row}" if issue.row else "", issue.column or "") if p)
    message = MESSAGES.get(issue.code, issue.code)
    return f"{where}: {message}" if where else message[:1].upper() + message[1:]


class UploadTooLarge(Exception):
    """HTTP 413: the body passed the size cap while streaming (FR-001)."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(f"upload exceeds {max_bytes} bytes")
        self.max_bytes = max_bytes


class UploadRejected(Exception):
    """HTTP 400: the file cannot be used. `errors` lists issues found, capped; `total_errors` counts all."""

    def __init__(self, errors: List[ParseIssue], total_errors: Optional[int] = None) -> None:
        self.total_errors = total_errors if total_errors is not None else len(errors)
        self.errors: Tuple[ParseIssue, ...] = tuple(errors[:MAX_REPORTED_ERRORS])
        super().__init__(f"upload rejected: {self.total_errors} problem(s)")


# --- Banks -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Bank:
    code: str
    name: str
    active: bool = True
    aliases: Tuple[str, ...] = ()


def _bank_key(name: str) -> str:
    key = re.sub(r"[^a-z0-9 ]+", " ", name.casefold())
    key = re.sub(r"\b(plc|limited|ltd|nigeria|nig)\b", " ", key)
    return " ".join(key.split())


class BankDirectory:
    """Lookup over the `banks` table (DATA-009). Passed in so the parser stays pure."""

    def __init__(self, banks: Iterable[Bank]) -> None:
        self._by_code: Dict[str, Bank] = {}
        self._by_name: Dict[str, Bank] = {}
        for bank in banks:
            self._by_code[bank.code.strip().upper()] = bank
            for name in (bank.name, *bank.aliases):
                self._by_name[_bank_key(name)] = bank

    def resolve(self, code: Optional[str], name: Optional[str]) -> Optional[Bank]:
        if code:
            return self._by_code.get(code.strip().upper())
        if name:
            return self._by_name.get(_bank_key(name))
        return None


# --- Output ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class EmployeeRow:
    """One accepted row with every stored field. Missing optional values are None (DEC-019)."""

    row_number: int
    employee_ref: str
    name: str
    department: str
    salary: float
    bank_account: str  # exactly 10 digits, as text
    bank_name: Optional[str]
    bank_code: Optional[str]  # None when the bank could not be resolved (warning raised)
    biometric_id: Optional[str]
    attendance_rate: Optional[float]
    employment_date: Optional[date]

    def to_record(self) -> PayrollRecord:
        """The detection input. Unresolved banks group by their normalised name."""
        bank = self.bank_code or (_bank_key(self.bank_name).upper() if self.bank_name else None)
        return PayrollRecord(
            employee_ref=self.employee_ref,
            row_number=self.row_number,
            department=self.department,
            salary=self.salary,
            bank_account=self.bank_account,
            bank_code=bank,
            biometric_id=self.biometric_id,
            attendance_rate=self.attendance_rate,
            employment_date=self.employment_date,
        )


@dataclass(frozen=True)
class ParsedUpload:
    rows: Tuple[EmployeeRow, ...]
    columns: FrozenSet[str]  # canonical columns present; pass to detection.analyze(columns=...)
    dropped_columns: Tuple[str, ...]  # header names not stored (DATA-010)
    warnings: Tuple[ParseIssue, ...]  # capped at MAX_REPORTED_ERRORS
    quality: Dict[str, int]  # data-quality counts per upload (DATA-004)

    def records(self) -> List[PayrollRecord]:
        return [row.to_record() for row in self.rows]


# --- Reading ---------------------------------------------------------------------------------


def read_within_limit(chunks: Iterable[bytes], max_bytes: int) -> bytes:
    """Join an upload's chunks, stopping as soon as the total passes `max_bytes` (FR-001)."""
    buffer = bytearray()
    for chunk in chunks:
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise UploadTooLarge(max_bytes)
    return bytes(buffer)


def _normalise_header(header: str) -> str:
    h = header.strip().strip("%").strip().lower()
    return re.sub(r"[\s\-]+", "_", h)


def _map_header(header: List[str]) -> Tuple[Dict[int, str], List[str], List[ParseIssue]]:
    """Return (column index -> canonical name, dropped header names, file issues)."""
    mapping: Dict[int, str] = {}
    dropped: List[str] = []
    issues: List[ParseIssue] = []
    seen: Dict[str, int] = {}
    for index, raw in enumerate(header):
        canonical = ALIASES.get(_normalise_header(raw))
        if canonical is None:
            if raw.strip():
                dropped.append(raw.strip())
            continue
        if canonical in seen:
            issues.append(ParseIssue("duplicate_column", column=canonical))
            continue
        seen[canonical] = index
        mapping[index] = canonical
    for column in REQUIRED:
        if column not in seen:
            issues.append(ParseIssue("missing_column", column=column))
    if not any(c in seen for c in BANK_COLUMNS):
        issues.append(ParseIssue("missing_bank_column"))
    return mapping, dropped, issues


def _text(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def _salary(value: Optional[str], row: int, errors: List[ParseIssue]) -> Optional[float]:
    text = _text(value)
    if text is None:
        errors.append(ParseIssue("required", row, "salary"))
        return None
    try:
        amount = Decimal(_MONEY_NOISE.sub("", text))
    except InvalidOperation:
        errors.append(ParseIssue("invalid_number", row, "salary"))
        return None
    if not amount.is_finite():
        errors.append(ParseIssue("invalid_number", row, "salary"))
        return None
    if amount < 0:
        errors.append(ParseIssue("negative", row, "salary"))
        return None
    return float(amount)


def _attendance(value: Optional[str], row: int, errors: List[ParseIssue]) -> Optional[float]:
    text = _text(value)
    if text is None:
        return None
    try:
        rate = float(text.rstrip("%").strip())
    except ValueError:
        errors.append(ParseIssue("invalid_number", row, "attendance_rate"))
        return None
    if not math.isfinite(rate):
        errors.append(ParseIssue("invalid_number", row, "attendance_rate"))
        return None
    if not 0 <= rate <= 100:
        errors.append(ParseIssue("out_of_range", row, "attendance_rate"))
        return None
    return rate


def _employment_date(value: Optional[str], row: int, errors: List[ParseIssue]) -> Optional[date]:
    text = _text(value)
    if text is None:
        return None
    if not _ISO_DATE.match(text):
        errors.append(ParseIssue("invalid_date", row, "employment_date"))
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        errors.append(ParseIssue("invalid_date", row, "employment_date"))
        return None


def parse_payroll(data: bytes, as_of: date, banks: BankDirectory, max_rows: int = MAX_ROWS) -> ParsedUpload:
    """Parse and validate one payroll CSV. Raises `UploadRejected` if the file cannot be used."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadRejected([ParseIssue("encoding")]) from None
    if "\x00" in text:
        # Python 3.11+ csv accepts NUL, but Postgres text cannot store it: a binary file
        # would pass here and fail when the rows are saved. Refuse it up front (PRO-32).
        raise UploadRejected([ParseIssue("malformed_csv")])

    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader, None)
        if header is None or not any(h.strip() for h in header):
            raise UploadRejected([ParseIssue("empty")])
        mapping, dropped, file_issues = _map_header(header)
        if file_issues:
            raise UploadRejected(file_issues)

        errors: List[ParseIssue] = []
        warnings: List[ParseIssue] = []
        rows: List[EmployeeRow] = []
        first_row_for_ref: Dict[str, int] = {}
        quality = dict.fromkeys(
            (
                "missing_biometric",
                "missing_attendance",
                "missing_employment_date",
                "zero_salary",
                "unknown_bank",
                "inactive_bank",
                "future_employment_date",
                "blank_lines_skipped",
            ),
            0,
        )
        row_number = 0
        for cells in reader:
            if not any(c.strip() for c in cells):
                quality["blank_lines_skipped"] += 1
                continue
            row_number += 1
            if row_number > max_rows:
                raise UploadRejected([ParseIssue("too_many_rows")])
            if len(cells) > len(header) and any(c.strip() for c in cells[len(header) :]):
                errors.append(ParseIssue("extra_fields", row_number))
                continue
            values = {name: (cells[i] if i < len(cells) else "") for i, name in mapping.items()}
            row = _parse_row(values, row_number, as_of, banks, errors, warnings, quality)
            if row is None:
                continue
            if row.employee_ref in first_row_for_ref:  # DQ-09
                first = first_row_for_ref[row.employee_ref]
                if first > 0:
                    errors.append(ParseIssue("duplicate_ref", first, "employee_ref"))
                    first_row_for_ref[row.employee_ref] = 0  # report the first occurrence once
                errors.append(ParseIssue("duplicate_ref", row_number, "employee_ref"))
                continue
            first_row_for_ref[row.employee_ref] = row_number
            rows.append(row)
    except csv.Error:
        raise UploadRejected([ParseIssue("malformed_csv")]) from None

    if errors:
        errors.sort(key=lambda e: (e.row or 0, CANONICAL.index(e.column) if e.column in CANONICAL else 99))
        raise UploadRejected(errors)
    if row_number == 0:
        raise UploadRejected([ParseIssue("no_rows")])

    columns = frozenset(mapping.values())
    return ParsedUpload(
        rows=tuple(rows),
        columns=columns,
        dropped_columns=tuple(dropped),
        warnings=tuple(warnings[:MAX_REPORTED_ERRORS]),
        quality=quality,
    )


def _parse_row(
    values: Dict[str, str],
    row: int,
    as_of: date,
    banks: BankDirectory,
    errors: List[ParseIssue],
    warnings: List[ParseIssue],
    quality: Dict[str, int],
) -> Optional[EmployeeRow]:
    before = len(errors)

    ref, name, department = (_text(values.get(c)) for c in ("employee_ref", "name", "department"))
    for column, value in (("employee_ref", ref), ("name", name), ("department", department)):
        if value is None:
            errors.append(ParseIssue("required", row, column))

    salary = _salary(values.get("salary"), row, errors)

    account = re.sub(r"[\s\-]", "", values.get("bank_account") or "")
    if not account:
        errors.append(ParseIssue("required", row, "bank_account"))
    elif not _NUBAN.match(account):
        errors.append(ParseIssue("not_10_digits", row, "bank_account"))  # DQ-04

    bank_name, bank_code_in = _text(values.get("bank_name")), _text(values.get("bank_code"))
    if bank_name is None and bank_code_in is None:
        errors.append(ParseIssue("required", row, "bank_code" if "bank_code" in values else "bank_name"))

    attendance = _attendance(values.get("attendance_rate"), row, errors)
    employed = _employment_date(values.get("employment_date"), row, errors)

    if len(errors) > before:
        return None

    # DQ-05: resolve the bank; unknown or inactive banks warn and the row is kept (DEC-026).
    bank = banks.resolve(bank_code_in, bank_name)
    bank_column = "bank_code" if bank_code_in else "bank_name"
    if bank is None:
        warnings.append(ParseIssue("unknown_bank", row, bank_column))
        quality["unknown_bank"] += 1
    elif not bank.active:
        warnings.append(ParseIssue("inactive_bank", row, bank_column))
        quality["inactive_bank"] += 1

    if salary == 0:
        warnings.append(ParseIssue("zero_salary", row, "salary"))
        quality["zero_salary"] += 1
    if employed is not None and employed > as_of:  # DQ-06: accepted, raises DR-018 later
        warnings.append(ParseIssue("future_date", row, "employment_date"))
        quality["future_employment_date"] += 1

    biometric = _text(values.get("biometric_id"))
    if biometric is not None and biometric.upper() in _EMPTY_BIOMETRIC:  # DQ-08
        biometric = None
    quality["missing_biometric"] += int("biometric_id" in values and biometric is None)
    quality["missing_attendance"] += int("attendance_rate" in values and attendance is None)
    quality["missing_employment_date"] += int("employment_date" in values and employed is None)

    return EmployeeRow(
        row_number=row,
        employee_ref=ref,  # type: ignore[arg-type]  # checked above
        name=name,  # type: ignore[arg-type]
        department=department,  # type: ignore[arg-type]
        salary=salary,  # type: ignore[arg-type]
        bank_account=account,
        bank_name=bank.name if bank is not None else bank_name,
        bank_code=bank.code if bank is not None else None,
        biometric_id=biometric,
        attendance_rate=attendance,
        employment_date=employed,
    )
