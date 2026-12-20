"""Detection rules DR-001 to DR-005, scoring and summary (PRO-23, FR-010 to FR-015).

Boundaries follow docs/detection_rules.md §2. All data is synthetic.
"""

from __future__ import annotations

import csv
import time
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.domain.detection import (
    DR_001,
    DR_002,
    DR_003,
    DR_004,
    DR_005,
    PayrollRecord,
    RuleConfig,
    analyze,
)
from tests.privacy import assert_no_unmasked_accounts

AS_OF = date(2026, 12, 1)
SAMPLE = Path(__file__).resolve().parents[2] / "sample_data"

_counter = iter(range(1, 10**9))


def rec(**overrides) -> PayrollRecord:
    """A clean record that fires no rule; override fields to trigger one."""
    n = next(_counter)
    base = dict(
        employee_ref=f"EMP-{n}",
        row_number=n,
        department="Example Department",
        salary=250_000,
        bank_account=f"99{n:08d}",
        bank_code="TEST-001",
        biometric_id=f"BIO-{n}",
        attendance_rate=92.0,
        employment_date=date(2015, 3, 1),
    )
    base.update(overrides)
    return PayrollRecord(**base)


def rule_ids(result, index=0):
    return [f["rule_id"] for f in result.employees[index].red_flags]


def one(**overrides):
    return analyze([rec(**overrides)], AS_OF)


# --- Clean record ----------------------------------------------------------------------------


def test_clean_record_is_verified_with_no_flags():
    emp = one().employees[0]
    assert (emp.fraud_score, emp.classification, emp.rules, emp.red_flags) == (0, "VERIFIED", (), ())


# --- DR-001 GHOST_WORKER ------------------------------------------------------------------------


@pytest.mark.parametrize(("attendance", "fires"), [(99.0, False), (99.01, True), (100.0, True), (98.0, False)])
def test_dr001_boundary(attendance, fires):
    assert (DR_001 in rule_ids(one(biometric_id=None, attendance_rate=attendance))) is fires


@pytest.mark.parametrize("placeholder", [None, "", "  ", "0", "N/A", "null", "NONE", "-"])
def test_dr001_placeholders_count_as_missing_biometric(placeholder):
    assert DR_001 in rule_ids(one(biometric_id=placeholder, attendance_rate=99.4))


def test_dr001_needs_attendance():
    assert rule_ids(one(biometric_id=None, attendance_rate=None)) == []


def test_dr001_with_biometric_does_not_fire():
    assert DR_001 not in rule_ids(one(biometric_id="BIO-X1", attendance_rate=99.4))


# --- DR-002 DUPLICATE_IDENTITY --------------------------------------------------------------------


def test_dr002_pair_both_fire_and_name_each_other():
    a, b = rec(employee_ref="EMP-J", biometric_id="BIO_X7"), rec(employee_ref="EMP-K", biometric_id="bio_x7 ")
    result = analyze([a, b], AS_OF)
    for i, other in ((0, "EMP-K"), (1, "EMP-J")):
        flag = result.employees[i].red_flags[0]
        assert flag["rule_id"] == DR_002
        assert flag["description"] == "Biometric ID shared with 1 other record(s)"
        assert flag["evidence"] == f"Same biometric ID as {other}"


def test_dr002_large_group_evidence_is_truncated():
    group = [rec(employee_ref=f"G-{i}", biometric_id="BIO-SAME") for i in range(8)]
    evidence = analyze(group, AS_OF).employees[0].red_flags[0]["evidence"]
    assert evidence == "Same biometric ID as G-1, G-2, G-3, G-4, G-5 and 2 more"


def test_dr002_single_and_empty_ids_never_group():
    result = analyze([rec(biometric_id="BIO-ONLY"), rec(biometric_id=None), rec(biometric_id="N/A")], AS_OF)
    assert all(DR_002 not in rule_ids(result, i) for i in range(3))


# --- DR-003 SALARY_ANOMALY ------------------------------------------------------------------------


@pytest.mark.parametrize(("salary", "fires"), [(800_000, False), (800_001, True)])
def test_dr003_hard_limit(salary, fires):
    assert (DR_003 in rule_ids(one(salary=salary))) is fires


@pytest.mark.parametrize(("days", "fires"), [(364, True), (365, False)])
def test_dr003_new_hire_branch(days, fires):
    result = one(salary=600_001, employment_date=AS_OF - timedelta(days=days))
    assert (DR_003 in rule_ids(result)) is fires


def test_dr003_new_hire_boundary_salary():
    assert DR_003 not in rule_ids(one(salary=600_000, employment_date=AS_OF - timedelta(days=10)))


def test_dr003_texts_differ_by_branch():
    over = one(salary=850_000).employees[0].red_flags[0]
    new = one(salary=650_000, employment_date=AS_OF - timedelta(days=90)).employees[0].red_flags[0]
    assert over["description"] == "Salary above ₦800,000 limit" and over["evidence"] == "₦850,000/month"
    assert new["description"] == "Salary above ₦600,000 within first year"
    assert new["evidence"] == "₦650,000/month after 90 days"


def test_dr003_missing_date_still_applies_the_hard_limit():
    assert DR_003 not in rule_ids(one(salary=650_000, employment_date=None))
    assert DR_003 in rule_ids(one(salary=850_000, employment_date=None))


def test_dr003_future_employment_date_fires_the_new_hire_branch():
    flag = one(salary=650_000, employment_date=AS_OF + timedelta(days=30)).employees[0].red_flags[0]
    assert flag["rule_id"] == DR_003 and flag["evidence"].endswith("after 0 days")


def test_dr003_depends_on_as_of_not_the_clock():
    r = rec(salary=650_000, employment_date=date(2026, 6, 1))
    assert DR_003 in rule_ids(analyze([r], date(2026, 12, 1)))
    assert DR_003 not in rule_ids(analyze([r], date(2027, 6, 1)))


def test_dr003_needs_salary():
    assert rule_ids(one(salary=None)) == []


# --- DR-004 SHARED_ACCOUNT -------------------------------------------------------------------------


@pytest.mark.parametrize(("holders", "fires"), [(4, False), (5, True)])
def test_dr004_threshold(holders, fires):
    result = analyze([rec(bank_account="9900004821") for _ in range(holders)], AS_OF)
    assert all((DR_004 in rule_ids(result, i)) is fires for i in range(holders))


def test_dr004_evidence_is_masked():
    result = analyze([rec(bank_account="0099004821") for _ in range(7)], AS_OF)
    flag = result.employees[0].red_flags[0]
    assert flag["description"] == "Bank account receives 7 salaries"
    assert flag["evidence"] == "Account ******4821 linked to 7 employees"
    assert_no_unmasked_accounts([e.red_flags for e in result.employees])


def test_dr004_same_number_at_two_banks_is_two_accounts():
    records = [rec(bank_account="9900004821", bank_code="BANK-A") for _ in range(3)]
    records += [rec(bank_account="9900004821", bank_code="BANK-B") for _ in range(3)]
    result = analyze(records, AS_OF)
    assert all(DR_004 not in rule_ids(result, i) for i in range(6))


def test_dr004_ignores_separators_but_keeps_leading_zeros():
    records = [rec(bank_account=a) for a in ("0012345678", "0012 345 678", "0012-345-678", "0012345678", "0012345678")]
    records.append(rec(bank_account="12345678"))  # leading zeros lost: a different account
    result = analyze(records, AS_OF)
    assert [DR_004 in rule_ids(result, i) for i in range(6)] == [True] * 5 + [False]


def test_dr004_alone_reaches_high_risk_with_default_weights():
    emp = analyze([rec(bank_account="9900004821") for _ in range(5)], AS_OF).employees[0]
    assert emp.classification == "HIGH_RISK"  # DEC-028


# --- DR-005 ATTENDANCE_ANOMALY ---------------------------------------------------------------------


@pytest.mark.parametrize(("attendance", "fires"), [(99.5, False), (99.51, True)])
def test_dr005_boundary(attendance, fires):
    assert (DR_005 in rule_ids(one(attendance_rate=attendance))) is fires


def test_dr005_alone_adds_a_low_weight_and_stays_verified():
    emp = one(attendance_rate=99.8).employees[0]
    assert (emp.fraud_score, emp.classification, emp.rules) == (10, "VERIFIED", ("ATTENDANCE_ANOMALY",))


# --- Scoring --------------------------------------------------------------------------------------


def test_classic_ghost_scores_without_the_combo_bonus():
    emp = one(biometric_id=None, attendance_rate=99.8).employees[0]
    assert emp.rules == ("GHOST_WORKER", "ATTENDANCE_ANOMALY")
    assert (emp.fraud_score, emp.classification) == (60, "HIGH_RISK")


def test_combo_bonus_and_cap():
    records = [rec(biometric_id="BIO-RING", bank_account="9900004821") for _ in range(5)]
    emp = analyze(records, AS_OF).employees[0]
    assert emp.rules == ("DUPLICATE_IDENTITY", "SHARED_ACCOUNT")
    assert emp.fraud_score == 100  # 40 + 50 + 20 = 110, capped


@pytest.mark.parametrize(("salary", "expected"), [(850_000, "REVIEW_REQUIRED"), (250_000, "VERIFIED")])
def test_salary_alone_is_review_required(salary, expected):
    assert one(salary=salary).employees[0].classification == expected


def test_config_changes_weights_and_thresholds():
    config = RuleConfig(weights={DR_003: 60}, high_risk_min=60, review_min=20)
    emp = analyze([rec(salary=850_000)], AS_OF, config).employees[0]
    assert (emp.fraud_score, emp.classification) == (60, "HIGH_RISK")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"weights": {"DR-999": 10}},
        {"weights": {DR_001: -1}},
        {"review_min": 60, "high_risk_min": 50},
        {"review_min": 0},
        {"shared_account_min": 1},
        {"combo_rules": frozenset({"DR-999"})},
    ],
)
def test_config_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        RuleConfig(**kwargs)


# --- Skipped rules ----------------------------------------------------------------------------------


def test_rules_whose_column_is_absent_are_skipped_and_reported():
    columns = frozenset({"salary", "bank_account", "attendance_rate", "employment_date"})
    result = analyze([rec(biometric_id=None, attendance_rate=99.8)], AS_OF, columns=columns)
    assert result.summary["rules_skipped"] == [DR_001, DR_002]
    assert set(result.summary["fraud_breakdown"]) == {"SALARY_ANOMALY", "SHARED_ACCOUNT", "ATTENDANCE_ANOMALY"}
    assert rule_ids(result) == [DR_005]


# --- Summary ----------------------------------------------------------------------------------------


def test_summary_matches_the_contract_shape_and_counts():
    records = [
        rec(department="Works", biometric_id=None, attendance_rate=99.8, salary=300_000),  # HIGH_RISK
        rec(department="Works", salary=900_000),  # REVIEW_REQUIRED
        rec(department=None),  # VERIFIED, unknown department
        rec(department="Health"),  # VERIFIED
    ]
    summary = analyze(records, AS_OF).summary
    assert summary["total_employees"] == 4
    assert summary["flagged_count"] == 2
    assert summary["classification_counts"] == {"HIGH_RISK": 1, "REVIEW_REQUIRED": 1, "VERIFIED": 2}
    assert summary["estimated_annual_exposure"] == {"high_risk": 3_600_000.0, "review_required": 10_800_000.0}
    assert summary["fraud_breakdown"] == {
        "GHOST_WORKER": 1,
        "DUPLICATE_IDENTITY": 0,
        "SALARY_ANOMALY": 1,
        "SHARED_ACCOUNT": 0,
        "ATTENDANCE_ANOMALY": 1,
    }
    assert summary["department_breakdown"] == [
        {"department": "Health", "total_employees": 1, "flagged_count": 0},
        {"department": "Unknown", "total_employees": 1, "flagged_count": 0},
        {"department": "Works", "total_employees": 2, "flagged_count": 2},
    ]
    assert summary["as_of"] == "2026-12-01" and summary["rules_skipped"] == []
    assert summary["rule_config"]["weights"][DR_004] == 50


def test_exposure_is_uncapped():
    summary = analyze([rec(salary=2_000_000, biometric_id=None, attendance_rate=99.9)], AS_OF).summary
    assert summary["estimated_annual_exposure"]["high_risk"] == 24_000_000.0  # DEC-024: no ₦300,000 cap


def test_empty_input():
    summary = analyze([], AS_OF).summary
    assert summary["total_employees"] == 0 and summary["flagged_count"] == 0


# --- Determinism, privacy and speed -----------------------------------------------------------------


def _mixed(n: int):
    out = []
    for i in range(n):
        out.append(
            rec(
                biometric_id=None if i % 50 == 0 else f"BIO-{i % 9000}",
                attendance_rate=90 + (i % 100) / 10,
                salary=200_000 + (i % 40) * 20_000,
                bank_account=f"99{i % 9500:08d}",
                employment_date=AS_OF - timedelta(days=30 + i % 4000),
                department=f"Dept {i % 12}",
            )
        )
    return out


def test_same_input_gives_identical_output():
    records = _mixed(2000)
    assert analyze(records, AS_OF) == analyze(list(records), AS_OF)


def test_record_order_does_not_change_per_record_results():
    records = _mixed(500)
    forward = {e.employee_ref: e for e in analyze(records, AS_OF).employees}
    backward = {e.employee_ref: e for e in analyze(list(reversed(records)), AS_OF).employees}
    assert forward == backward


def test_no_unmasked_account_anywhere_in_the_result():
    result = analyze(_mixed(3000), AS_OF)
    # Naira totals above ₦999,999,999 look like account numbers to the scanner (a documented
    # false positive in tests/privacy.py), so the exposure figures are left out of the scan.
    summary = {k: v for k, v in result.summary.items() if k != "estimated_annual_exposure"}
    assert_no_unmasked_accounts([[e.red_flags for e in result.employees], summary])


def test_50000_records_run_well_under_ten_seconds():
    records = _mixed(50_000)
    start = time.perf_counter()
    result = analyze(records, AS_OF)
    elapsed = time.perf_counter() - start
    assert result.summary["total_employees"] == 50_000
    assert elapsed < 10, f"took {elapsed:.2f}s"


# --- Agreement with the sample generator's ground truth (DEC-022) -------------------------------------


def _load_sample(stem: str):
    payroll = list(csv.DictReader((SAMPLE / f"{stem}.csv").open(encoding="utf-8")))
    labels = list(csv.DictReader((SAMPLE / f"{stem}_labels.csv").open(encoding="utf-8")))
    records = [
        PayrollRecord(
            employee_ref=row["id"],
            row_number=i,
            department=row["ministry"] or None,
            salary=float(row["salary"]) if row["salary"] else None,
            bank_account=row["bank_account"] or None,
            bank_code=row["bank_name"] or None,
            biometric_id=row["biometric_id"] or None,
            attendance_rate=float(row["attendance_rate"]) if row["attendance_rate"] else None,
            employment_date=date.fromisoformat(row["employment_date"]) if row["employment_date"] else None,
        )
        for i, row in enumerate(payroll, start=1)
    ]
    return records, labels


def test_sample_rows_fire_exactly_their_labelled_baseline_rules():
    records, labels = _load_sample("payroll_100")
    result = analyze(records, AS_OF)
    baseline = {DR_001, DR_002, DR_003, DR_004}
    assert len(labels) == len(result.employees)
    for i, label in enumerate(labels):
        emp = result.employees[i]
        expected = {r for r in label["expected_rules"].split(";") if r in baseline}
        fired = {f["rule_id"] for f in emp.red_flags} & baseline
        assert fired == expected, f"row {label['row_number']} ({label['scenario']})"


def test_records_are_hashable_and_immutable():
    r = rec()
    with pytest.raises(AttributeError):
        r.salary = 1  # type: ignore[misc]
    assert replace(r, salary=1).salary == 1
