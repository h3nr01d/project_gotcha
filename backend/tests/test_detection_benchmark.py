"""Detection test suite additions (PRO-26, FR-010 to FR-015, NFR-003).

Covers what test_detection.py does not: classification boundaries at 24/25/49/50,
the shape of every flag, and a benchmark against the generator's ground truth
(DEC-022) that reproduces the figures in docs/test_plan.md §4. All data is synthetic.

Parity with the GhostBuster scores is no longer a goal: DEC-028 changed the
weights on purpose (DR-004 alone now reaches HIGH_RISK). Agreement with the
labelled ground truth replaces it.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Dict, List

import pytest

from app.domain.detection import (
    CLASSIFICATIONS,
    DR_003,
    RULE_BY_ID,
    RULES,
    RuleConfig,
    analyze,
)
from tests.test_detection import AS_OF, one, rec

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import demo_detection  # noqa: E402
import make_sample  # noqa: E402

BASELINE = ("DR-001", "DR-002", "DR-003", "DR-004")
FLAG_KEYS = {"rule", "rule_id", "type", "severity", "description", "evidence"}


# --- Classification boundaries (docs/detection_rules.md §1) ----------------------------------------


@pytest.mark.parametrize(
    ("score", "expected"),
    [(24, "VERIFIED"), (25, "REVIEW_REQUIRED"), (49, "REVIEW_REQUIRED"), (50, "HIGH_RISK")],
)
def test_classification_boundaries_at_default_thresholds(score, expected):
    # DR-003 alone fires on salary; give it exactly the score under test.
    config = RuleConfig(weights={DR_003: score})
    emp = analyze([rec(salary=850_000)], AS_OF, config).employees[0]
    assert (emp.fraud_score, emp.classification) == (score, expected)


def test_default_thresholds_are_the_documented_ones():
    config = RuleConfig()
    assert (config.review_min, config.high_risk_min, config.score_cap) == (25, 50, 100)


# --- Every flag carries its rule (FR-012) ------------------------------------------------------------


def _every_rule_fires() -> List:
    ring = [rec(bank_account="9900007777", biometric_id="BIO-SHARED") for _ in range(5)]
    return ring + [
        rec(biometric_id=None, attendance_rate=99.9),  # DR-001 and DR-005
        rec(salary=900_000),  # DR-003
    ]


def test_every_flag_names_a_known_rule_and_matches_its_definition():
    result = analyze(_every_rule_fires(), AS_OF)
    seen = set()
    for emp in result.employees:
        assert emp.rules == tuple(f["rule"] for f in emp.red_flags)
        for flag in emp.red_flags:
            assert set(flag) == FLAG_KEYS
            rule = RULE_BY_ID[flag["rule_id"]]
            assert (flag["rule"], flag["type"], flag["severity"]) == (rule.code, rule.type, rule.severity)
            assert flag["description"] and flag["evidence"]
            seen.add(flag["rule_id"])
    assert seen == set(RULE_BY_ID)


def test_flags_are_listed_in_rule_id_order():
    emp = one(biometric_id=None, attendance_rate=99.9, salary=900_000).employees[0]
    ids = [f["rule_id"] for f in emp.red_flags]
    assert ids == sorted(ids) == ["DR-001", "DR-003", "DR-005"]


def test_summary_counts_add_up():
    result = analyze(_every_rule_fires(), AS_OF)
    s = result.summary
    assert sum(s["classification_counts"][c] for c in CLASSIFICATIONS) == s["total_employees"]
    assert s["flagged_count"] == s["total_employees"] - s["classification_counts"]["VERIFIED"]
    assert sum(d["total_employees"] for d in s["department_breakdown"]) == s["total_employees"]
    assert sum(d["flagged_count"] for d in s["department_breakdown"]) == s["flagged_count"]
    for r in RULES:
        assert s["fraud_breakdown"][r.code] == sum(r.code in e.rules for e in result.employees)


# --- Benchmark against the generator's ground truth (DEC-022, docs/test_plan.md §4) -------------------


def _scores(pred: List[bool], truth: List[bool]) -> Dict[str, float]:
    tp = sum(p and t for p, t in zip(pred, truth, strict=True))
    return {
        "count": sum(pred),
        "true_positives": tp,
        "precision": tp / sum(pred) if any(pred) else 0.0,
        "recall": tp / sum(truth) if any(truth) else 0.0,
    }


@pytest.fixture(scope="module")
def benchmark():
    rows = 10_000
    as_of = date.fromisoformat(make_sample.DEFAULT_AS_OF)
    counts = make_sample.default_counts(rows, with_errors=False)
    payroll, labels = make_sample.generate(rows, make_sample.DEFAULT_SEED, as_of, counts)
    result = analyze(demo_detection.to_records(payroll), as_of)
    ghost = [lb["is_ghost"] == "1" for lb in labels]
    overall = _scores([e.classification != "VERIFIED" for e in result.employees], ghost)
    per_rule = {}
    for rule_id in BASELINE:
        code = RULE_BY_ID[rule_id].code
        expected = [rule_id in lb["expected_rules"].split(";") for lb in labels]
        per_rule[rule_id] = _scores([code in e.rules for e in result.employees], expected)
    return overall, per_rule


def test_benchmark_reproduces_the_documented_precision_and_recall(benchmark):
    overall, per_rule = benchmark
    print("\nDetection benchmark: 10,000-row seeded sample (synthetic data)")
    print(f"  Flagged {overall['count']:,}: precision {overall['precision']:.3f}, recall {overall['recall']:.3f}")
    for rule_id, s in per_rule.items():
        print(f"  {rule_id}: fired {s['count']:,}, precision {s['precision']:.3f}, recall {s['recall']:.3f}")
    # docs/test_plan.md §4: 826 flagged, precision 0.83, recall 0.81.
    assert overall["count"] == 826
    assert overall["precision"] == pytest.approx(0.83, abs=0.005)
    assert overall["recall"] == pytest.approx(0.81, abs=0.005)


def test_each_baseline_rule_fires_exactly_where_the_generator_planted_it(benchmark):
    # The generator plants each pattern on purpose, so this checks the rules match
    # their spec; it says nothing about accuracy on a real payroll.
    _, per_rule = benchmark
    for rule_id, s in per_rule.items():
        assert s["count"] > 0, rule_id
        assert (s["precision"], s["recall"]) == (1.0, 1.0), rule_id
