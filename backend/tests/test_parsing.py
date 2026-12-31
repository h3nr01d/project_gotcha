"""CSV parser and data-quality checks (PRO-29, FR-001 to FR-003, DQ-01 to DQ-10). Synthetic data only."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

from app.domain.detection import analyze
from app.domain.parsing import (
    MAX_REPORTED_ERRORS,
    Bank,
    BankDirectory,
    ParseIssue,
    UploadRejected,
    UploadTooLarge,
    describe,
    parse_payroll,
    read_within_limit,
)
from tests.privacy import assert_no_unmasked_accounts

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import make_sample  # noqa: E402

AS_OF = date(2026, 12, 1)
BANKS = BankDirectory(
    [
        Bank("TEST-001", "Example Bank", aliases=("EXB",)),
        Bank("TEST-002", "Sample Bank Plc"),
        Bank("TEST-009", "Closed Bank", active=False),
    ]
)
HEADER = "employee_id,name,department,salary,bank_account,bank_name,biometric_id,attendance_rate,employment_date"
GOOD = "EMP-1,Test Person A,Works,250000,9900001234,Example Bank,BIO-1,92.5,2015-03-01"


def csv_bytes(*rows: str, header: str = HEADER) -> bytes:
    return ("\n".join((header, *rows)) + "\n").encode("utf-8")


def parse(*rows: str, header: str = HEADER, **kwargs):
    return parse_payroll(csv_bytes(*rows, header=header), AS_OF, BANKS, **kwargs)


def rejected(*rows: str, header: str = HEADER, **kwargs) -> UploadRejected:
    with pytest.raises(UploadRejected) as info:
        parse(*rows, header=header, **kwargs)
    return info.value


def codes(error: UploadRejected):
    return [(e.code, e.row, e.column) for e in error.errors]


def row(**overrides) -> str:
    fields = dict(
        employee_id="EMP-1",
        name="Test Person A",
        department="Works",
        salary="250000",
        bank_account="9900001234",
        bank_name="Example Bank",
        biometric_id="BIO-1",
        attendance_rate="92.5",
        employment_date="2015-03-01",
    )
    fields.update(overrides)
    return ",".join(fields.values())


# --- A good file ------------------------------------------------------------------------------


def test_good_row_is_parsed_with_typed_values():
    result = parse(GOOD)
    (r,) = result.rows
    assert (r.row_number, r.employee_ref, r.name, r.department) == (1, "EMP-1", "Test Person A", "Works")
    assert (r.salary, r.bank_account, r.bank_code, r.bank_name) == (250000.0, "9900001234", "TEST-001", "Example Bank")
    assert (r.biometric_id, r.attendance_rate, r.employment_date) == ("BIO-1", 92.5, date(2015, 3, 1))
    assert result.warnings == () and result.dropped_columns == ()
    assert result.columns == frozenset(
        {"employee_ref", "name", "department", "salary", "bank_account", "bank_name"}
        | {"biometric_id", "attendance_rate", "employment_date"}
    )


def test_leading_zeros_in_accounts_are_kept():
    assert parse(row(bank_account="0012345678")).rows[0].bank_account == "0012345678"


def test_utf8_bom_and_windows_line_endings_are_accepted():
    data = ("﻿" + HEADER + "\r\n" + GOOD + "\r\n").encode("utf-8")
    assert parse_payroll(data, AS_OF, BANKS).rows[0].employee_ref == "EMP-1"


def test_quoted_fields_with_commas_and_money_formatting():
    result = parse('EMP-1,"Person, Test",Works,"₦1,250,000.50",9900001234,Example Bank,,,')
    r = result.rows[0]
    assert (r.name, r.salary) == ("Person, Test", 1250000.5)


@pytest.mark.parametrize("text", ["250000", "250,000", "NGN 250,000", "₦250,000.00", " 250000 "])
def test_salary_formats(text):
    assert parse(row(salary=f'"{text}"')).rows[0].salary == 250000.0


def test_blank_lines_are_skipped_and_counted():
    result = parse(GOOD, "", ",,,,,,,,", row(employee_id="EMP-2"))
    assert [r.row_number for r in result.rows] == [1, 2]
    assert result.quality["blank_lines_skipped"] == 2


# --- Header (DQ-01, DQ-10) -------------------------------------------------------------------


def test_header_aliases_map_to_canonical_columns():
    header = "Staff ID,Full Name,Ministry,Gross Salary,Account Number,Bank,Biometric,Attendance %,Hire Date"
    r = parse(GOOD, header=header).rows[0]
    assert (r.employee_ref, r.department, r.salary, r.bank_code) == ("EMP-1", "Works", 250000.0, "TEST-001")


def test_unused_columns_are_dropped_not_stored():
    result = parse(GOOD + ",X,Y", header=HEADER + ",Phone,Home Address")
    assert result.dropped_columns == ("Phone", "Home Address")
    assert not hasattr(result.rows[0], "phone")


def test_missing_required_columns_reject_the_file_with_their_names():
    error = rejected("EMP-1,Test Person,9900001234,Example Bank", header="employee_id,name,bank_account,bank_name")
    assert codes(error) == [("missing_column", None, "department"), ("missing_column", None, "salary")]


def test_a_bank_column_is_required():
    header = "employee_id,name,department,salary,bank_account"
    assert codes(rejected("EMP-1,A,Works,1,9900001234", header=header)) == [("missing_bank_column", None, None)]


def test_bank_code_column_alone_is_enough():
    header = "employee_id,name,department,salary,bank_account,bank_code"
    assert parse("EMP-1,A,Works,1,9900001234,test-002", header=header).rows[0].bank_code == "TEST-002"


def test_duplicate_columns_are_rejected():
    header = HEADER + ",Ministry"
    assert ("duplicate_column", None, "department") in codes(rejected(GOOD + ",Health", header=header))


def test_optional_columns_may_be_absent_and_rules_can_be_skipped():
    header = "employee_id,name,department,salary,bank_account,bank_name"
    result = parse("EMP-1,A,Works,250000,9900001234,Example Bank", header=header)
    r = result.rows[0]
    assert (r.biometric_id, r.attendance_rate, r.employment_date) == (None, None, None)
    summary = analyze(result.records(), AS_OF, columns=result.columns).summary
    assert summary["rules_skipped"] == ["DR-001", "DR-002", "DR-005"]


# --- Rows (DQ-03 to DQ-09) --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"employee_id": ""}, ("required", 1, "employee_ref")),
        ({"name": " "}, ("required", 1, "name")),
        ({"department": ""}, ("required", 1, "department")),
        ({"salary": ""}, ("required", 1, "salary")),
        ({"salary": "abc"}, ("invalid_number", 1, "salary")),
        ({"salary": "NaN"}, ("invalid_number", 1, "salary")),
        ({"salary": "-5"}, ("negative", 1, "salary")),
        ({"bank_account": ""}, ("required", 1, "bank_account")),
        ({"bank_account": "990000123"}, ("not_10_digits", 1, "bank_account")),
        ({"bank_account": "9.90000E+09"}, ("not_10_digits", 1, "bank_account")),
        ({"bank_name": ""}, ("required", 1, "bank_name")),
        ({"attendance_rate": "101"}, ("out_of_range", 1, "attendance_rate")),
        ({"attendance_rate": "-1"}, ("out_of_range", 1, "attendance_rate")),
        ({"attendance_rate": "high"}, ("invalid_number", 1, "attendance_rate")),
        ({"employment_date": "24/05/2005"}, ("invalid_date", 1, "employment_date")),
        ({"employment_date": "2026-02-30"}, ("invalid_date", 1, "employment_date")),
    ],
)
def test_invalid_required_or_malformed_values_reject_the_file(overrides, expected):
    assert codes(rejected(row(**overrides))) == [expected]


def test_salary_zero_is_accepted_with_a_warning():
    result = parse(row(salary="0"))
    assert result.rows[0].salary == 0.0  # not a silent default: the value was 0
    assert result.warnings == (ParseIssue("zero_salary", 1, "salary"),)
    assert result.quality["zero_salary"] == 1


def test_future_employment_date_is_accepted_with_a_warning():
    result = parse(row(employment_date="2027-01-15"))
    assert result.warnings == (ParseIssue("future_date", 1, "employment_date"),)


def test_missing_optional_values_stay_none_and_are_counted():
    result = parse(row(biometric_id="N/A", attendance_rate="", employment_date=""))
    r = result.rows[0]
    assert (r.biometric_id, r.attendance_rate, r.employment_date) == (None, None, None)  # no 95.0 default (DEC-019)
    q = result.quality
    assert (q["missing_biometric"], q["missing_attendance"], q["missing_employment_date"]) == (1, 1, 1)


@pytest.mark.parametrize("placeholder", ["0", "N/A", "null", "NONE", "-", " "])
def test_biometric_placeholders_become_empty(placeholder):
    assert parse(row(biometric_id=placeholder)).rows[0].biometric_id is None


def test_attendance_with_percent_sign():
    assert parse(row(attendance_rate="99.5%")).rows[0].attendance_rate == 99.5


def test_duplicate_employee_ids_list_every_row():
    error = rejected(row(), row(), row(employee_id="EMP-2"), row())
    assert codes(error) == [
        ("duplicate_ref", 1, "employee_ref"),
        ("duplicate_ref", 2, "employee_ref"),
        ("duplicate_ref", 4, "employee_ref"),
    ]


def test_extra_fields_reject_the_row():
    assert codes(rejected(GOOD + ",surprise")) == [("extra_fields", 1, None)]


def test_short_rows_are_treated_as_missing_values():
    assert codes(rejected("EMP-1,Test Person A,Works")) == [
        ("required", 1, "salary"),
        ("required", 1, "bank_account"),
        ("required", 1, "bank_name"),
    ]


def test_all_problems_are_reported_together_sorted_by_row():
    error = rejected(
        row(employee_id="A", salary="x"), GOOD, row(employee_id="B", bank_account="1", attendance_rate="200")
    )
    assert codes(error) == [
        ("invalid_number", 1, "salary"),
        ("not_10_digits", 3, "bank_account"),
        ("out_of_range", 3, "attendance_rate"),
    ]


def test_reported_errors_are_capped_but_counted():
    error = rejected(*[row(employee_id=f"E{i}", salary="x") for i in range(MAX_REPORTED_ERRORS + 50)])
    assert len(error.errors) == MAX_REPORTED_ERRORS and error.total_errors == MAX_REPORTED_ERRORS + 50


# --- Banks (DQ-05, FR-003) --------------------------------------------------------------------


@pytest.mark.parametrize("name", ["Example Bank", "example bank", "EXAMPLE BANK PLC", "Example  Bank Ltd.", "EXB"])
def test_bank_names_resolve_through_aliases_and_normalisation(name):
    assert parse(row(bank_name=f'"{name}"')).rows[0].bank_code == "TEST-001"


def test_unknown_bank_is_a_warning_not_a_rejection():
    result = parse(row(bank_name="Nowhere Bank"))
    r = result.rows[0]
    assert (r.bank_code, r.bank_name) == (None, "Nowhere Bank")
    assert result.warnings == (ParseIssue("unknown_bank", 1, "bank_name"),)
    assert r.to_record().bank_code == "NOWHERE BANK"  # still groups for DR-004


def test_inactive_bank_is_a_warning():
    result = parse(row(bank_name="Closed Bank"))
    assert result.rows[0].bank_code == "TEST-009"
    assert result.quality["inactive_bank"] == 1


# --- File limits (DQ-02, FR-001) --------------------------------------------------------------


def test_row_cap_rejects_one_row_over():
    ok = [row(employee_id=f"E{i}") for i in range(5)]
    assert len(parse(*ok, max_rows=5).rows) == 5
    assert codes(rejected(*ok, row(employee_id="E6"), max_rows=5)) == [("too_many_rows", None, None)]


def test_size_cap_stops_streaming_one_byte_over():
    limit = 10 * 1024 * 1024
    chunk = b"x" * (1024 * 1024)
    pulled = []

    def chunks():
        for _ in range(20):
            pulled.append(1)
            yield chunk

    assert len(read_within_limit([chunk] * 10, limit)) == limit
    with pytest.raises(UploadTooLarge):
        read_within_limit(iter([chunk] * 10 + [b"x"]), limit)
    with pytest.raises(UploadTooLarge):
        read_within_limit(chunks(), limit)
    assert len(pulled) == 11  # stopped as soon as the cap was passed, without reading the rest


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "empty"),
        (b"\n\n", "empty"),
        ((HEADER + "\n").encode(), "no_rows"),
        (HEADER.encode("utf-8") + b"\nEMP-1,Caf\xe9,Works,1,9900001234,Example Bank,,,\n", "encoding"),
        # NUL is valid UTF-8 and Python 3.11+ csv accepts it, but Postgres text cannot hold it (PRO-32)
        (HEADER.encode("utf-8") + b"\nEMP-1,Te\x00st,Works,1,9900001234,Example Bank,,,\n", "malformed_csv"),
    ],
)
def test_unusable_files(data, code):
    with pytest.raises(UploadRejected) as info:
        parse_payroll(data, AS_OF, BANKS)
    assert info.value.errors[0].code == code


# --- Privacy (FR-002, NFR-004) ---------------------------------------------------------------


def test_errors_and_messages_never_contain_cell_values():
    secret_name, secret_account = "Zainab Example", "9912345678"
    error = rejected(
        row(name=secret_name, salary="secret-salary", bank_account="99123456"),
        row(employee_id="EMP-2", name=secret_name, bank_account=secret_account, attendance_rate="250"),
    )
    text = " ".join([str(error), *(describe(e) for e in error.errors)])
    for value in (secret_name, "secret-salary", "99123456", secret_account, "250"):
        assert value not in text
    assert_no_unmasked_accounts(text, names=[secret_name])


def test_describe_reads_well():
    assert describe(ParseIssue("invalid_number", 12, "salary")) == "Row 12, salary: not a number"
    assert describe(ParseIssue("missing_column", column="salary")) == "salary: required column is missing"
    assert describe(ParseIssue("too_many_rows")).startswith("The file has more than 50,000")


# --- The sample generator's files ---------------------------------------------------------------


def generator_banks() -> BankDirectory:
    return BankDirectory(Bank(code, name) for name, code in make_sample.BANKS)


def test_committed_sample_parses_cleanly_and_detection_matches_its_labels():
    data = (ROOT / "sample_data" / "payroll_100.csv").read_bytes()
    result = parse_payroll(data, AS_OF, generator_banks())
    labels = (ROOT / "sample_data" / "payroll_100_labels.csv").read_text().splitlines()[1:]
    assert len(result.rows) == 100 and result.dropped_columns == ()
    # The sample plants zero salaries and future employment dates (DR-018): warnings, not rejections.
    planted = {
        (i + 1, {"zero_salary": "zero_salary", "future_employment_date": "future_date"}[line.split(",")[2]])
        for i, line in enumerate(labels)
        if line.split(",")[2] in ("zero_salary", "future_employment_date")
    }
    assert planted and {(w.row, w.code) for w in result.warnings} == planted
    analysis = analyze(result.records(), AS_OF, columns=result.columns)
    baseline = {"DR-001", "DR-002", "DR-003", "DR-004"}
    for i, line in enumerate(labels):
        expected = {r for r in line.split(",")[4].split(";") if r in baseline}
        fired = {f["rule_id"] for f in analysis.employees[i].red_flags} & baseline
        assert fired == expected, f"row {i + 1}"


def test_generator_error_rows_are_caught_where_they_were_planted():
    counts = make_sample.default_counts(2000, with_errors=True)
    payroll, labels = make_sample.generate(2000, 7, AS_OF, counts)
    columns = list(payroll[0])
    lines = [",".join(columns)] + [",".join(r[c] for c in columns) for r in payroll]
    data = ("\n".join(lines) + "\n").encode()
    error_rows = {int(lb["row_number"]) for lb in labels if lb["scenario"] == "out_of_range_attendance"}
    unknown_rows = {int(lb["row_number"]) for lb in labels if lb["scenario"] == "unknown_bank"}

    with pytest.raises(UploadRejected) as info:
        parse_payroll(data, AS_OF, generator_banks())
    assert {(e.row, e.column, e.code) for e in info.value.errors} == {
        (r, "attendance_rate", "out_of_range") for r in error_rows
    }

    keep = [i for i, lb in enumerate(labels) if lb["scenario"] != "out_of_range_attendance"]
    data = ("\n".join([lines[0]] + [lines[i + 1] for i in keep]) + "\n").encode()
    result = parse_payroll(data, AS_OF, generator_banks())
    new_number = {old + 1: new for new, old in enumerate(keep, start=1)}
    assert {w.row for w in result.warnings if w.code == "unknown_bank"} == {new_number[r] for r in unknown_rows}


def test_50000_rows_parse_well_under_ten_seconds():
    import time

    payroll, _ = make_sample.generate(50_000, 42, AS_OF, make_sample.default_counts(50_000, with_errors=False))
    columns = list(payroll[0])
    data = ("\n".join([",".join(columns)] + [",".join(r[c] for c in columns) for r in payroll]) + "\n").encode()
    start = time.perf_counter()
    result = parse_payroll(data, AS_OF, generator_banks())
    elapsed = time.perf_counter() - start
    assert len(result.rows) == 50_000
    assert elapsed < 10, f"took {elapsed:.2f}s"
