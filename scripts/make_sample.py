#!/usr/bin/env python3
"""Generate a synthetic payroll CSV plus a separate ground-truth labels file.

Every identity is obviously fake: invented names, account numbers starting
with 99, biometric IDs starting with TEST-BIO-. Nothing comes from reference/.

The labels file lets tests measure precision and recall per rule (DEC-022,
GAP-024). It seeds fraud the baseline rules catch, fraud they miss (noisy
ghosts), and legitimate records that look suspicious (lookalikes).

Usage:
    python3 scripts/make_sample.py                    # 10,000 rows
    python3 scripts/make_sample.py --rows 100         # quick-test file
    python3 scripts/make_sample.py --scenario account_ring=20 --with-errors

Spec: docs/test_plan.md §4.1. Requirement: DATA-005. Decisions: DEC-013, DEC-022.
Standard library only, so it runs on any Python 3.9+ without installing anything.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = ROOT / "sample_data"
DEFAULT_AS_OF = "2026-12-01"
DEFAULT_SEED = 42
DEFAULT_ROWS = 10_000

PAYROLL_COLUMNS = [
    "id",
    "name",
    "ministry",
    "salary",
    "bank_account",
    "bank_name",
    "biometric_id",
    "attendance_rate",
    "employment_date",
]
LABEL_COLUMNS = ["row_number", "employee_id", "scenario", "is_ghost", "expected_rules"]

MINISTRIES = [
    "Ministry of Agriculture",
    "Ministry of Education",
    "Ministry of Finance",
    "Ministry of Health",
    "Ministry of Power",
    "Ministry of Water Resources",
    "Ministry of Works",
    "Civil Service Commission",
    "Customs Service",
    "Roads Maintenance Agency",
]

# Public CBN bank codes; the parser maps bank_name to these (FR-003, DATA-009).
BANKS = [
    ("Access", "044"),
    ("First Bank", "011"),
    ("Fidelity", "070"),
    ("GTBank", "058"),
    ("Keystone", "082"),
    ("Polaris", "076"),
    ("Sterling", "232"),
    ("UBA", "033"),
    ("Wema", "035"),
    ("Zenith", "057"),
]
UNKNOWN_BANK = "Test Unknown Bank"

# Invented syllables, so generated names cannot match real people by accident.
SYLLABLES = ["Zor", "Vex", "Quil", "Brax", "Tov", "Mib", "Ral", "Kesh", "Ulo", "Dwin", "Fep", "Yarn", "Gli", "Oxa"]

# Baseline thresholds the scenarios aim at (docs/detection_rules.md §2).
GHOST_ATTENDANCE_MIN = 99.0  # DR-001 fires above this
SALARY_LIMIT = 800_000  # DR-003 branch 1 fires above this
SALARY_NEW_HIRE_LIMIT = 600_000  # DR-003 branch 2 fires above this ...
NEW_HIRE_DAYS = 365  # ... when tenure is below this
SHARED_ACCOUNT_MIN = 5  # DR-004 fires at this many records on one account


@dataclass(frozen=True)
class Scenario:
    name: str
    is_group: bool  # count means groups, not rows
    per_10k: int  # default count for 10,000 rows (scaled linearly, minimum 1)
    group_size: Tuple[int, int] = (1, 1)
    errors_only: bool = False  # only with --with-errors: makes the file fail validation
    description: str = ""


SCENARIOS = [
    Scenario("classic_ghost", False, 250, description="no biometric, attendance > 99 (DR-001)"),
    Scenario("noisy_ghost", False, 100, description="no biometric, attendance 92-98: no baseline rule fires"),
    Scenario("duplicate_identity", True, 70, (2, 3), description="2-3 records share a biometric ID (DR-002)"),
    Scenario("salary_over_limit", False, 80, description="salary above 800,000 (DR-003)"),
    Scenario("salary_high_new_hire", False, 60, description="salary 600k-800k, tenure under a year (DR-003)"),
    Scenario("account_ring", True, 12, (5, 25), description="5-25 records paid into one account (DR-004)"),
    Scenario("small_shared_account", True, 30, (2, 4), description="2-4 records paid into one account (DR-006, P8)"),
    Scenario("senior_high_pay", False, 60, description="legitimate long-serving staff above 800,000"),
    Scenario("new_hire_no_biometric", False, 40, description="legitimate new hire awaiting enrolment"),
    Scenario("spouse_shared_account", True, 25, (2, 2), description="legitimate couple sharing one account"),
    Scenario("zero_salary", False, 5, description="salary 0: accepted, flagged by DR-018"),
    Scenario("future_employment_date", False, 5, description="employment date after as_of (DR-018)"),
    Scenario("out_of_range_attendance", False, 5, errors_only=True, description="attendance outside 0-100"),
    Scenario("unknown_bank", False, 5, errors_only=True, description="bank name not in the bank table"),
]
SCENARIO_BY_NAME = {s.name: s for s in SCENARIOS}

# Share of account-ring members (not the owner) that are also classic ghosts,
# so some records hit two rules and the combo bonus gets exercised.
RING_GHOST_SHARE = 0.25


@dataclass
class Record:
    scenario: str
    is_ghost: bool
    expected_rules: List[str]
    name: str
    ministry: str
    salary: int
    bank_account: str
    bank_name: str
    biometric_id: str
    attendance_rate: str
    employment_date: str


def default_counts(rows: int, with_errors: bool) -> Dict[str, int]:
    counts = {}
    for s in SCENARIOS:
        if s.errors_only and not with_errors:
            continue
        counts[s.name] = max(1, round(s.per_10k * rows / DEFAULT_ROWS))
    return counts


class Generator:
    def __init__(self, seed: int, as_of: date) -> None:
        self.rng = random.Random(seed)
        self.as_of = as_of
        self._seen_accounts: set = set()
        self._seen_bio: set = set()

    def _unique(self, seen: set, upper: int) -> int:
        while True:
            n = self.rng.randrange(upper)
            if n not in seen:
                seen.add(n)
                return n

    # ---- field helpers -------------------------------------------------
    def name(self) -> str:
        first = "".join(self.rng.sample(SYLLABLES, 2))
        last = "".join(self.rng.sample(SYLLABLES, 2)) + self.rng.choice(["a", "o", "ix", "en"])
        return f"{first} {last}"

    def ministry(self) -> str:
        return self.rng.choice(MINISTRIES)

    def bank(self) -> str:
        return self.rng.choice(BANKS)[0]

    def account(self) -> str:
        """10-digit NUBAN-shaped number in a reserved fake range: 99xxxxxxxx."""
        return f"99{self._unique(self._seen_accounts, 10**8):08d}"

    def biometric(self) -> str:
        return f"TEST-BIO-{self._unique(self._seen_bio, 10**7):07d}"

    def normal_salary(self) -> int:
        """Log-normal around a 290,000 median, kept below every DR-003 threshold."""
        value = math.exp(self.rng.gauss(math.log(290_000), 0.35))
        return int(round(min(max(value, 80_000), 780_000), -2))

    def hire_date(self, min_days: int, max_days: int) -> str:
        return (self.as_of - timedelta(days=self.rng.randint(min_days, max_days))).isoformat()

    def normal_hire_date(self, salary: int) -> str:
        # A normal record above 600,000 must not look like a padded new hire.
        min_days = NEW_HIRE_DAYS + 35 if salary > SALARY_NEW_HIRE_LIMIT else 30
        return self.hire_date(min_days, 3650)

    def normal_attendance(self) -> str:
        return f"{min(self.rng.triangular(85.0, GHOST_ATTENDANCE_MIN, 96.0), GHOST_ATTENDANCE_MIN):.1f}"

    def ghost_attendance(self) -> str:
        return f"{self.rng.uniform(GHOST_ATTENDANCE_MIN + 0.1, 100.0):.1f}"

    # ---- records ---------------------------------------------------------
    def record(self, scenario: str, is_ghost: bool, rules: List[str], **overrides) -> Record:
        """Fill every field not given in overrides; only draw what is needed."""
        salary = overrides["salary"] if "salary" in overrides else self.normal_salary()
        defaults = {
            "name": self.name,
            "ministry": self.ministry,
            "bank_account": self.account,
            "bank_name": self.bank,
            "biometric_id": self.biometric,
            "attendance_rate": self.normal_attendance,
            "employment_date": lambda: self.normal_hire_date(salary),
        }
        fields = {key: overrides[key] if key in overrides else make() for key, make in defaults.items()}
        return Record(scenario=scenario, is_ghost=is_ghost, expected_rules=rules, salary=salary, **fields)

    def single(self, scenario: str) -> Record:
        r = self.rng
        if scenario == "clean":
            return self.record("clean", False, [])
        if scenario == "classic_ghost":
            return self.record(scenario, True, ["DR-001"], biometric_id="", attendance_rate=self.ghost_attendance())
        if scenario == "noisy_ghost":
            return self.record(scenario, True, [], biometric_id="", attendance_rate=f"{r.uniform(92.0, 98.0):.1f}")
        if scenario == "salary_over_limit":
            salary = int(round(r.uniform(SALARY_LIMIT + 1_000, 1_500_000), -2))
            return self.record(scenario, True, ["DR-003"], salary=salary)
        if scenario == "salary_high_new_hire":
            salary = int(round(r.uniform(SALARY_NEW_HIRE_LIMIT + 1_000, SALARY_LIMIT - 1_000), -2))
            return self.record(scenario, True, ["DR-003"], salary=salary, employment_date=self.hire_date(30, 330))
        if scenario == "senior_high_pay":
            salary = int(round(r.uniform(SALARY_LIMIT + 1_000, 1_500_000), -2))
            return self.record(scenario, False, ["DR-003"], salary=salary, employment_date=self.hire_date(3650, 9000))
        if scenario == "new_hire_no_biometric":
            return self.record(
                scenario,
                False,
                [],
                salary=int(round(r.uniform(90_000, 400_000), -2)),
                biometric_id="",
                attendance_rate=f"{r.uniform(93.0, 97.0):.1f}",
                employment_date=self.hire_date(14, 120),
            )
        if scenario == "zero_salary":
            return self.record(scenario, False, ["DR-018"], salary=0)
        if scenario == "future_employment_date":
            future = (self.as_of + timedelta(days=r.randint(10, 400))).isoformat()
            salary = int(round(r.uniform(90_000, 400_000), -2))  # stays clear of DR-003 branch 2
            return self.record(scenario, False, ["DR-018"], salary=salary, employment_date=future)
        if scenario == "out_of_range_attendance":
            value = r.choice([r.uniform(100.5, 140.0), r.uniform(-20.0, -0.5)])
            return self.record(scenario, False, ["VALIDATION"], attendance_rate=f"{value:.1f}")
        if scenario == "unknown_bank":
            return self.record(scenario, False, ["VALIDATION"], bank_name=UNKNOWN_BANK)
        raise ValueError(f"not a single-record scenario: {scenario}")

    def group(self, scenario: str, size: int) -> List[Record]:
        """The first record of each group is the genuine one; the rest are fraud."""
        if scenario == "duplicate_identity":
            bio = self.biometric()
            return [self.record(scenario, i > 0, ["DR-002"], biometric_id=bio) for i in range(size)]

        account, bank = self.account(), self.bank()
        if scenario == "account_ring":
            members = []
            for i in range(size):
                if i > 0 and self.rng.random() < RING_GHOST_SHARE:
                    members.append(
                        self.record(
                            scenario,
                            True,
                            ["DR-004", "DR-001"],
                            bank_account=account,
                            bank_name=bank,
                            biometric_id="",
                            attendance_rate=self.ghost_attendance(),
                        )
                    )
                else:
                    members.append(self.record(scenario, i > 0, ["DR-004"], bank_account=account, bank_name=bank))
            return members
        if scenario == "small_shared_account":
            return [self.record(scenario, i > 0, ["DR-006"], bank_account=account, bank_name=bank) for i in range(size)]
        if scenario == "spouse_shared_account":
            return [self.record(scenario, False, ["DR-006"], bank_account=account, bank_name=bank) for _ in range(size)]
        raise ValueError(f"not a group scenario: {scenario}")


def generate(
    rows: int, seed: int, as_of: date, counts: Dict[str, int]
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Return (payroll rows, label rows). Same arguments always give the same output."""
    gen = Generator(seed, as_of)
    records: List[Record] = []
    for s in SCENARIOS:  # fixed order keeps the random sequence deterministic
        n = counts.get(s.name, 0)
        for _ in range(n):
            if s.is_group:
                records.extend(gen.group(s.name, gen.rng.randint(*s.group_size)))
            else:
                records.append(gen.single(s.name))
    if len(records) > rows:
        raise ValueError(f"scenarios need {len(records)} rows but --rows is {rows}; raise --rows or lower the counts")
    records.extend(gen.single("clean") for _ in range(rows - len(records)))
    gen.rng.shuffle(records)

    payroll, labels = [], []
    width = max(6, len(str(rows)))
    for i, rec in enumerate(records, start=1):
        emp_id = f"TEST-{i:0{width}d}"
        payroll.append(
            {
                "id": emp_id,
                "name": rec.name,
                "ministry": rec.ministry,
                "salary": str(rec.salary),
                "bank_account": rec.bank_account,
                "bank_name": rec.bank_name,
                "biometric_id": rec.biometric_id,
                "attendance_rate": rec.attendance_rate,
                "employment_date": rec.employment_date,
            }
        )
        labels.append(
            {
                "row_number": str(i),
                "employee_id": emp_id,
                "scenario": rec.scenario,
                "is_ghost": "1" if rec.is_ghost else "0",
                "expected_rules": ";".join(rec.expected_rules),
            }
        )
    return payroll, labels


def write_csv(path: Path, columns: List[str], rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def parse_overrides(items: List[str]) -> Dict[str, int]:
    out = {}
    for item in items:
        name, sep, value = item.partition("=")
        if not sep or name not in SCENARIO_BY_NAME or not value.isdigit():
            raise argparse.ArgumentTypeError(f"bad --scenario {item!r}; use NAME=COUNT with NAME one of the scenarios")
        out[name] = int(value)
    return out


def build_parser() -> argparse.ArgumentParser:
    scenario_help = "\n".join(
        f"  {s.name:<24} {'groups' if s.is_group else 'rows  '} {s.per_10k:>4}/10k  {s.description}"
        + ("  [--with-errors]" if s.errors_only else "")
        for s in SCENARIOS
    )
    p = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Scenarios (default count per 10,000 rows, scaled with --rows):\n" + scenario_help,
    )
    p.add_argument("--rows", type=int, default=DEFAULT_ROWS, help="data rows to write (default 10000)")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed (default 42)")
    p.add_argument("--as-of", default=DEFAULT_AS_OF, help="run date the data is relative to (default 2026-12-01)")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="output folder (default sample_data/)")
    p.add_argument("--name", help="file stem (default payroll_<rows>)")
    p.add_argument(
        "--with-errors",
        action="store_true",
        help="add rows that fail upload validation (out-of-range attendance, unknown bank)",
    )
    p.add_argument("--scenario", action="append", default=[], metavar="NAME=COUNT", help="override a scenario count")
    return p


def main(argv: List[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of)
        counts = default_counts(args.rows, args.with_errors)
        counts.update(parse_overrides(args.scenario))
        payroll, labels = generate(args.rows, args.seed, as_of, counts)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    stem = args.name or f"payroll_{args.rows}"
    payroll_path = args.out_dir / f"{stem}.csv"
    labels_path = args.out_dir / f"{stem}_labels.csv"
    write_csv(payroll_path, PAYROLL_COLUMNS, payroll)
    write_csv(labels_path, LABEL_COLUMNS, labels)

    per_scenario: Dict[str, int] = {}
    for row in labels:
        per_scenario[row["scenario"]] = per_scenario.get(row["scenario"], 0) + 1
    ghosts = sum(row["is_ghost"] == "1" for row in labels)
    print(f"wrote {payroll_path} and {labels_path}: {len(payroll)} rows, {ghosts} fraudulent (seed {args.seed})")
    for name in sorted(per_scenario):
        print(f"  {name:<24} {per_scenario[name]:>6}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
