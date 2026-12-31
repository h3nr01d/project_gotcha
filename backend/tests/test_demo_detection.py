"""The detection proof of concept script (PRO-23): runs, reports accuracy, never leaks names or accounts."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

from tests.privacy import assert_no_unmasked_accounts

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "demo_detection.py"
sys.path.insert(0, str(ROOT / "scripts"))

import make_sample  # noqa: E402


def run(*args: str) -> str:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def generated_names(rows: int) -> list:
    counts = make_sample.default_counts(rows, with_errors=False)
    payroll, _ = make_sample.generate(
        rows, make_sample.DEFAULT_SEED, date.fromisoformat(make_sample.DEFAULT_AS_OF), counts
    )
    return [r["name"] for r in payroll]


def test_generated_run_reports_results_accuracy_and_examples():
    out = run("--rows", "2000")
    for heading in ("Results", "Rule hits", "Accuracy against the ground truth", "By scenario", "Example flags"):
        assert heading in out
    assert "Recall" in out and "Precision" in out
    assert "synthetic data" in out


def test_output_never_contains_names_or_full_account_numbers():
    out = run("--rows", "2000")
    assert_no_unmasked_accounts(out, names=generated_names(2000))


def test_csv_input_uses_its_labels_file():
    out = run("--csv", str(ROOT / "sample_data" / "payroll_100.csv"))
    assert "payroll_100.csv" in out and "Accuracy against the ground truth" in out


def test_json_output_holds_the_summary_and_masked_flagged_records(tmp_path):
    target = tmp_path / "results.json"
    run("--rows", "1000", "--json", str(target))
    data = json.loads(target.read_text())
    assert data["summary"]["total_employees"] == 1000
    assert data["flagged"] and all(r["classification"] != "VERIFIED" for r in data["flagged"])
    # Exposure totals can exceed ₦999,999,999 and look like account numbers to the scanner.
    data["summary"].pop("estimated_annual_exposure")
    assert_no_unmasked_accounts(data, names=generated_names(1000))
