#!/usr/bin/env python3
"""Proof of concept: run Gotcha's detection rules on a synthetic payroll and measure them.

    python3 scripts/demo_detection.py                      # 10,000 generated employees
    python3 scripts/demo_detection.py --rows 50000         # bigger payroll
    python3 scripts/demo_detection.py --csv sample_data/payroll_100.csv
    python3 scripts/demo_detection.py --json results.json  # also write the results

With no --csv, it generates the standard seeded sample in memory
(scripts/make_sample.py), including fraud the rules should catch, fraud they
should miss, and legitimate records that look suspicious. The generator also
gives the ground truth, so the report shows precision and recall: how many of
the seeded ghosts were caught, and how many flags were right.

Everything is synthetic: invented names (never printed), account numbers in a
reserved 99xxxxxxxx range (only ever printed masked), and illustrative
thresholds that are not a claim about any real salary scale (DEC-028).
Standard library only: runs on any Python 3.9+ with nothing to install.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import make_sample  # noqa: E402
from app.domain.detection import (  # noqa: E402
    RULES,
    AnalysisResult,
    PayrollRecord,
    analyze,
)

BASELINE = ("DR-001", "DR-002", "DR-003", "DR-004")  # the rules the generator labels


# --- Input -------------------------------------------------------------------------------------


def _num(value: Optional[str]) -> Optional[float]:
    value = (value or "").strip()
    return float(value) if value else None


def _date(value: Optional[str]) -> Optional[date]:
    value = (value or "").strip()
    return date.fromisoformat(value) if value else None


def to_records(rows: List[Dict[str, str]]) -> List[PayrollRecord]:
    """Map generator/CSV columns to records. `ministry` is the old name for `department`."""
    records = []
    for i, row in enumerate(rows, start=1):
        records.append(
            PayrollRecord(
                employee_ref=row.get("id") or row.get("employee_id") or f"ROW-{i}",
                row_number=i,
                department=(row.get("department") or row.get("ministry") or "").strip() or None,
                salary=_num(row.get("salary")),
                bank_account=(row.get("bank_account") or "").strip() or None,
                bank_code=(row.get("bank_code") or row.get("bank_name") or "").strip() or None,
                biometric_id=(row.get("biometric_id") or "").strip() or None,
                attendance_rate=_num(row.get("attendance_rate")),
                employment_date=_date(row.get("employment_date")),
            )
        )
    return records


def load(args) -> Tuple[str, List[Dict[str, str]], Optional[List[Dict[str, str]]]]:
    if args.csv:
        path = Path(args.csv)
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        labels_path = path.with_name(f"{path.stem}_labels.csv")
        labels = None
        if labels_path.exists():
            with labels_path.open(encoding="utf-8", newline="") as f:
                labels = list(csv.DictReader(f))
        return str(path), rows, labels
    counts = make_sample.default_counts(args.rows, with_errors=False)
    rows, labels = make_sample.generate(args.rows, args.seed, args.as_of, counts)
    return f"generated sample ({args.rows:,} employees, seed {args.seed})", rows, labels


# --- Report ------------------------------------------------------------------------------------


def pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def naira(amount: float) -> str:
    return f"₦{amount:,.0f}"


def print_table(headers: List[str], rows: List[List[str]]) -> None:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    print("  " + line)
    print("  " + "  ".join("-" * w for w in widths))
    for row in rows:
        print("  " + "  ".join(str(c).ljust(w) for c, w in zip(row, widths)))


def report_summary(source: str, result: AnalysisResult, seconds: float) -> None:
    s = result.summary
    total = s["total_employees"]
    print("GOTCHA DETECTION PROOF OF CONCEPT")
    print("=" * 34)
    print(f"Input:    {source}")
    print(f"As of:    {s['as_of']}")
    print(f"Runtime:  {seconds:.2f}s for {total:,} employees\n")

    print("Results")
    cc = s["classification_counts"]
    print_table(
        ["Classification", "Employees", "Share"],
        [[c, f"{cc[c]:,}", pct(cc[c], total)] for c in ("HIGH_RISK", "REVIEW_REQUIRED", "VERIFIED")],
    )
    print(f"\n  Flagged for review: {s['flagged_count']:,} of {total:,} ({pct(s['flagged_count'], total)})")
    exp = s["estimated_annual_exposure"]
    print(
        f"  Estimated annual exposure: {naira(exp['high_risk'])} high risk, {naira(exp['review_required'])} to review"
    )
    print("  (gross monthly salary x 12 of flagged records: money at risk if they are ghosts, not proven loss)\n")

    print("Rule hits")
    print_table(
        ["Rule", "Code", "Records"],
        [[r.rule_id, r.code, f"{s['fraud_breakdown'].get(r.code, 0):,}"] for r in RULES],
    )
    print()


def report_evaluation(result: AnalysisResult, labels: List[Dict[str, str]]) -> None:
    print("Accuracy against the ground truth (synthetic data)")
    emps = result.employees
    ghost = [lb["is_ghost"] == "1" for lb in labels]
    flagged = [e.classification != "VERIFIED" for e in emps]
    high = [e.classification == "HIGH_RISK" for e in emps]
    n_ghost = sum(ghost)

    def scores(pred: List[bool]) -> Tuple[int, int, str, str]:
        tp = sum(1 for p, g in zip(pred, ghost) if p and g)
        return tp, sum(pred), pct(tp, sum(pred)), pct(tp, n_ghost)

    rows = []
    for name, pred in (("Flagged (any risk)", flagged), ("HIGH_RISK only", high)):
        tp, n, precision, recall = scores(pred)
        rows.append([name, f"{n:,}", f"{tp:,} of {n_ghost:,}", precision, recall])
    print_table(["Records", "Count", "Ghosts caught", "Precision", "Recall"], rows)
    print("  Precision: share of flags that are real ghosts. Recall: share of seeded ghosts that were flagged.\n")

    print("Per rule: does each rule fire exactly where the generator planted its pattern?")
    rule_rows = []
    for rule_id in BASELINE:
        code = next(r.code for r in RULES if r.rule_id == rule_id)
        expected = [rule_id in lb["expected_rules"].split(";") for lb in labels]
        fired = [code in e.rules for e in emps]
        tp = sum(1 for f, x in zip(fired, expected) if f and x)
        rule_rows.append([rule_id, code, f"{sum(fired):,}", pct(tp, sum(fired)), pct(tp, sum(expected))])
    print_table(["Rule", "Code", "Fired", "Precision", "Recall"], rule_rows)
    print(
        "  This checks the rules are implemented to spec. The generator plants each pattern on purpose,\n"
        "  so 100% here says nothing about accuracy on a real payroll.\n"
    )

    print("By scenario (what the rules catch, and what they miss)")
    # records, seeded ghosts, flagged, ghosts flagged
    groups: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for lb, f in zip(labels, flagged):
        g = groups[lb["scenario"]]
        is_ghost = lb["is_ghost"] == "1"
        g[0] += 1
        g[1] += int(is_ghost)
        g[2] += int(f)
        g[3] += int(f and is_ghost)
    rows = []
    for scenario, (n, ghosts, f, caught) in sorted(groups.items(), key=lambda kv: (-kv[1][1], kv[0])):
        rows.append([scenario, f"{n:,}", f"{ghosts:,}", f"{caught:,}", f"{f - caught:,}"])
    print_table(["Scenario", "Records", "Ghosts", "Ghosts flagged", "False alarms"], rows)
    print(
        "  Ghosts not flagged are what the baseline rules cannot see yet (e.g. noisy ghosts, small\n"
        "  shared accounts). False alarms are genuine staff a reviewer has to check and clear:\n"
        "  well-paid senior staff, and the genuine member of a shared account or identity group.\n"
    )


def report_examples(result: AnalysisResult, per_rule: int) -> None:
    print("Example flags (every flag says which rule fired and why; accounts are masked)")
    shown: Counter = Counter()
    for emp in sorted(result.employees, key=lambda e: (-e.fraud_score, e.row_number)):
        new = [code for code in emp.rules if shown[code] < per_rule]
        if not new or emp.classification == "VERIFIED":
            continue
        print(f"  {emp.employee_ref}  score {emp.fraud_score}  {emp.classification}")
        for flag in emp.red_flags:
            print(f"    {flag['rule_id']} {flag['rule']}: {flag['description']} ({flag['evidence']})")
        for code in emp.rules:
            shown[code] += 1
        if all(shown[r.code] >= per_rule for r in RULES):
            break
    print()


def write_json(path: Path, result: AnalysisResult) -> None:
    flagged = [
        {
            "employee_ref": e.employee_ref,
            "row_number": e.row_number,
            "fraud_score": e.fraud_score,
            "classification": e.classification,
            "rules": list(e.rules),
            "red_flags": list(e.red_flags),
        }
        for e in result.employees
        if e.classification != "VERIFIED"
    ]
    path.write_text(json.dumps({"summary": result.summary, "flagged": flagged}, indent=2, ensure_ascii=False))
    print(f"Wrote {len(flagged):,} flagged records and the summary to {path}\n")


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--csv", help="payroll CSV; a matching <name>_labels.csv is used if present")
    p.add_argument("--rows", type=int, default=make_sample.DEFAULT_ROWS, help="rows to generate (default 10,000)")
    p.add_argument("--seed", type=int, default=make_sample.DEFAULT_SEED, help="generator seed (default 42)")
    p.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=date.fromisoformat(make_sample.DEFAULT_AS_OF),
        help="analysis date, YYYY-MM-DD (default: the generator's)",
    )
    p.add_argument("--examples", type=int, default=1, help="example cases to show per rule (default 1)")
    p.add_argument("--json", type=Path, help="also write the summary and flagged records to this file")
    args = p.parse_args(argv)

    source, rows, labels = load(args)
    records = to_records(rows)
    start = time.perf_counter()
    result = analyze(records, args.as_of)
    seconds = time.perf_counter() - start

    report_summary(source, result, seconds)
    if labels is not None and len(labels) == len(records):
        report_evaluation(result, labels)
    else:
        print("No labels file found, so accuracy is not measured.\n")
    report_examples(result, args.examples)
    if args.json:
        write_json(args.json, result)
    print(
        "Note: synthetic data and illustrative thresholds. Results on generated data are not\n"
        "results on a real payroll; a pilot will measure that."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
