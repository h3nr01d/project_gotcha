"""Tests for scripts/make_sample.py (DATA-005, DEC-013, DEC-022).

The generator must be deterministic, use only obviously fake identities, and
seed each scenario so it hits (or misses) the baseline rules exactly as
labels.csv says. The rule checks below restate the DR-001..DR-004 thresholds
from docs/detection_rules.md §2; they test the data, not the detector.
"""

from __future__ import annotations

import csv
import importlib.util
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_sample.py"
_spec = importlib.util.spec_from_file_location("make_sample", SCRIPT)
make_sample = importlib.util.module_from_spec(_spec)
sys.modules["make_sample"] = make_sample  # dataclasses look the module up while it loads
_spec.loader.exec_module(make_sample)

AS_OF = date(2026, 12, 1)


def _generate(rows=10_000, seed=7, with_errors=False, **overrides):
    counts = make_sample.default_counts(rows, with_errors)
    counts.update(overrides)
    return make_sample.generate(rows, seed, AS_OF, counts)


@pytest.fixture(scope="module")
def big():
    payroll, labels = _generate()
    return payroll, labels


def _baseline_rules(payroll):
    """Which of DR-001..DR-004 fire on each row, using the documented thresholds."""
    bio_counts = Counter(r["biometric_id"] for r in payroll if r["biometric_id"])
    acct_counts = Counter((r["bank_name"], r["bank_account"]) for r in payroll)
    fired = []
    for r in payroll:
        rules = set()
        attendance = float(r["attendance_rate"])
        salary = int(r["salary"])
        tenure = (AS_OF - date.fromisoformat(r["employment_date"])).days
        if not r["biometric_id"] and attendance > 99.0:
            rules.add("DR-001")
        if r["biometric_id"] and bio_counts[r["biometric_id"]] >= 2:
            rules.add("DR-002")
        if salary > 800_000 or (salary > 600_000 and tenure < 365):
            rules.add("DR-003")
        if acct_counts[(r["bank_name"], r["bank_account"])] >= 5:
            rules.add("DR-004")
        fired.append(rules)
    return fired


def test_same_seed_gives_identical_output():
    assert _generate(rows=500, seed=3) == _generate(rows=500, seed=3)
    assert _generate(rows=500, seed=3) != _generate(rows=500, seed=4)


def test_shape_and_columns(big):
    payroll, labels = big
    assert len(payroll) == len(labels) == 10_000
    assert list(payroll[0]) == make_sample.PAYROLL_COLUMNS
    assert list(labels[0]) == make_sample.LABEL_COLUMNS
    assert [lab["row_number"] for lab in labels] == [str(i) for i in range(1, 10_001)]
    assert all(p["id"] == lab["employee_id"] for p, lab in zip(payroll, labels, strict=False))
    assert len({p["id"] for p in payroll}) == 10_000


def test_identities_are_obviously_fake(big):
    payroll, _ = big
    for r in payroll:
        assert re.fullmatch(r"99\d{8}", r["bank_account"])
        assert r["biometric_id"] == "" or r["biometric_id"].startswith("TEST-BIO-")
        assert r["id"].startswith("TEST-")


def test_realistic_structure(big):
    payroll, _ = big
    assert {r["ministry"] for r in payroll} == set(make_sample.MINISTRIES)
    assert {r["bank_name"] for r in payroll} == {name for name, _ in make_sample.BANKS}
    salaries = sorted(int(r["salary"]) for r in payroll)
    assert 250_000 <= salaries[len(salaries) // 2] <= 330_000  # median near 290,000
    assert salaries[-1] <= 1_500_000


def test_clean_rows_fire_no_rule(big):
    payroll, labels = big
    fired = _baseline_rules(payroll)
    for rules, lab in zip(fired, labels, strict=False):
        if lab["scenario"] == "clean":
            assert rules == set(), lab["employee_id"]


@pytest.mark.parametrize(
    "scenario",
    [
        "classic_ghost",
        "noisy_ghost",
        "duplicate_identity",
        "salary_over_limit",
        "salary_high_new_hire",
        "account_ring",
        "senior_high_pay",
        "new_hire_no_biometric",
        "small_shared_account",
        "spouse_shared_account",
    ],
)
def test_baseline_rules_match_labels(big, scenario):
    """Each seeded row fires exactly the baseline rules its label expects."""
    payroll, labels = big
    fired = _baseline_rules(payroll)
    rows = [(rules, lab) for rules, lab in zip(fired, labels, strict=False) if lab["scenario"] == scenario]
    assert rows, f"no {scenario} rows generated"
    baseline = {"DR-001", "DR-002", "DR-003", "DR-004"}
    for rules, lab in rows:
        expected = {r for r in lab["expected_rules"].split(";") if r} & baseline
        assert rules == expected, (lab["employee_id"], rules, expected)


def test_noisy_ghosts_are_ghosts_no_rule_catches(big):
    payroll, labels = big
    fired = _baseline_rules(payroll)
    noisy = [rules for rules, lab in zip(fired, labels, strict=False) if lab["scenario"] == "noisy_ghost"]
    assert noisy and all(rules == set() for rules in noisy)
    assert all(lab["is_ghost"] == "1" for lab in labels if lab["scenario"] == "noisy_ghost")


def test_lookalikes_are_not_ghosts(big):
    _, labels = big
    for lab in labels:
        if lab["scenario"] in {"senior_high_pay", "new_hire_no_biometric", "spouse_shared_account", "clean"}:
            assert lab["is_ghost"] == "0"


def test_groups_have_one_genuine_member(big):
    payroll, labels = big
    groups = {}
    for r, lab in zip(payroll, labels, strict=False):
        if lab["scenario"] == "account_ring":
            groups.setdefault(r["bank_account"], []).append(lab["is_ghost"])
        elif lab["scenario"] == "duplicate_identity":
            groups.setdefault(r["biometric_id"], []).append(lab["is_ghost"])
    assert groups
    for members in groups.values():
        assert members.count("0") == 1


def test_ring_sizes_and_combo_rows(big):
    payroll, labels = big
    ring_sizes = Counter(
        r["bank_account"] for r, lab in zip(payroll, labels, strict=False) if lab["scenario"] == "account_ring"
    )
    assert all(5 <= n <= 25 for n in ring_sizes.values())
    small = Counter(
        r["bank_account"] for r, lab in zip(payroll, labels, strict=False) if lab["scenario"] == "small_shared_account"
    )
    assert all(2 <= n <= 4 for n in small.values())
    combos = [lab for lab in labels if lab["expected_rules"] == "DR-004;DR-001"]
    assert combos  # some records hit two rules, so the combo bonus is exercised


def test_data_error_rows(big):
    payroll, labels = big
    by_scenario = {}
    for r, lab in zip(payroll, labels, strict=False):
        by_scenario.setdefault(lab["scenario"], []).append(r)
    assert all(r["salary"] == "0" for r in by_scenario["zero_salary"])
    assert all(date.fromisoformat(r["employment_date"]) > AS_OF for r in by_scenario["future_employment_date"])
    others = [r for r, lab in zip(payroll, labels, strict=False) if lab["scenario"] != "future_employment_date"]
    assert all(date.fromisoformat(r["employment_date"]) <= AS_OF for r in others)


def test_default_file_passes_upload_validation(big):
    """Without --with-errors, nothing the parser would reject (DQ-05, DQ-07)."""
    payroll, labels = big
    assert not {"out_of_range_attendance", "unknown_bank"} & {lab["scenario"] for lab in labels}
    bank_names = {name for name, _ in make_sample.BANKS}
    for r in payroll:
        assert 0.0 <= float(r["attendance_rate"]) <= 100.0
        assert r["bank_name"] in bank_names


def test_with_errors_adds_invalid_rows():
    payroll, labels = _generate(rows=1_000, with_errors=True)
    rows = {lab["scenario"]: r for r, lab in zip(payroll, labels, strict=False)}
    assert rows["unknown_bank"]["bank_name"] == make_sample.UNKNOWN_BANK
    assert not 0.0 <= float(rows["out_of_range_attendance"]["attendance_rate"]) <= 100.0


def test_small_file_has_every_default_scenario():
    _, labels = _generate(rows=100)
    expected = {s.name for s in make_sample.SCENARIOS if not s.errors_only} | {"clean"}
    assert {lab["scenario"] for lab in labels} == expected


def test_too_many_scenario_rows_is_an_error():
    with pytest.raises(ValueError, match="raise --rows"):
        _generate(rows=100, account_ring=50)


def test_cli_writes_both_files(tmp_path):
    assert make_sample.main(["--rows", "100", "--out-dir", str(tmp_path)]) == 0
    with (tmp_path / "payroll_100.csv").open(newline="") as f:
        assert len(list(csv.DictReader(f))) == 100
    with (tmp_path / "payroll_100_labels.csv").open(newline="") as f:
        assert len(list(csv.DictReader(f))) == 100


def test_cli_rejects_bad_scenario(tmp_path):
    assert make_sample.main(["--scenario", "nonsense=3", "--out-dir", str(tmp_path)]) == 2
