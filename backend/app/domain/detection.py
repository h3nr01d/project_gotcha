"""Ghost-worker detection: rules DR-001 to DR-005, scoring and the analysis summary.

Spec: docs/detection_rules.md §1–§3. Requirements: FR-010 to FR-015, NFR-003,
NFR-019. Decisions: DEC-002 (explainable rules), DEC-028 (configurable scoring;
strong single signals may reach HIGH_RISK), DEC-024 (uncapped annual exposure),
DEC-018 (DR-005 carries a low weight).

Pure module: no I/O, no clock, no randomness. The same records, `as_of` and
`RuleConfig` always give the same result (FR-013, FR-015). Group rules count
each key once (O(n)), so 50,000 records take well under a second.

Full account numbers are read here to group shared accounts (DEC-030) but never
written into a flag: evidence shows only the masked form (NFR-003).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

from app.domain.masking import mask_account

# --- Rules ---------------------------------------------------------------------------------

DR_001, DR_002, DR_003, DR_004, DR_005 = "DR-001", "DR-002", "DR-003", "DR-004", "DR-005"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    code: str  # stored in employees.rules[] and each flag's `rule`
    type: str  # kept for schema compatibility; the UI labels flags by `rule`
    severity: str
    needs: Tuple[str, ...]  # record fields the rule cannot run without


RULES: Tuple[Rule, ...] = (
    Rule(DR_001, "GHOST_WORKER", "BIOMETRIC", "HIGH", ("biometric_id", "attendance_rate")),
    Rule(DR_002, "DUPLICATE_IDENTITY", "BIOMETRIC", "HIGH", ("biometric_id",)),
    Rule(DR_003, "SALARY_ANOMALY", "SALARY", "MEDIUM", ("salary",)),
    Rule(DR_004, "SHARED_ACCOUNT", "NETWORK", "HIGH", ("bank_account",)),
    Rule(DR_005, "ATTENDANCE_ANOMALY", "ATTENDANCE", "MEDIUM", ("attendance_rate",)),
)
RULE_BY_ID: Dict[str, Rule] = {r.rule_id: r for r in RULES}

CLASSIFICATIONS = ("HIGH_RISK", "REVIEW_REQUIRED", "VERIFIED")

# Placeholder values that mean "no biometric enrolment" (detection_rules.md DR-001).
_EMPTY_BIOMETRIC = {"", "0", "N/A", "NA", "NULL", "NONE", "-"}
_MAX_REFS_IN_EVIDENCE = 5


# --- Configuration -------------------------------------------------------------------------


@dataclass(frozen=True)
class RuleConfig:
    """Weights and thresholds for one deployment (DEC-028, NFR-019).

    The defaults are illustrative and unsourced: they are not a claim about any
    real government salary scale or audit standard. Each analysis stores the
    values it used (`RuleConfig.to_dict`).
    """

    weights: Dict[str, int] = field(
        default_factory=lambda: {DR_001: 50, DR_002: 40, DR_003: 30, DR_004: 50, DR_005: 10}
    )
    # Combo bonus: added when at least `combo_min_rules` of `combo_rules` fire on one record.
    # DR-005 is left out by default: a classic ghost (DR-001) nearly always has
    # improbable attendance too, so counting it would give every ghost the bonus.
    combo_bonus: int = 20
    combo_min_rules: int = 2
    combo_rules: FrozenSet[str] = frozenset({DR_001, DR_002, DR_003, DR_004})
    score_cap: int = 100
    high_risk_min: int = 50
    review_min: int = 25
    ghost_attendance_min: float = 99.0  # DR-001 fires above this (strictly greater)
    attendance_anomaly_min: float = 99.5  # DR-005 fires above this
    salary_hard_max: float = 800_000  # DR-003 branch 1, naira per month
    salary_new_hire_max: float = 600_000  # DR-003 branch 2, naira per month
    new_hire_days: int = 365  # DR-003 branch 2 applies below this tenure
    shared_account_min: int = 5  # DR-004 fires at this many records on one account

    def __post_init__(self) -> None:
        unknown = set(self.weights) - set(RULE_BY_ID)
        if unknown:
            raise ValueError(f"weights for unknown rules: {sorted(unknown)}")
        if any(w < 0 for w in self.weights.values()):
            raise ValueError("rule weights must not be negative")
        if not 0 < self.review_min <= self.high_risk_min <= self.score_cap:
            raise ValueError("need 0 < review_min <= high_risk_min <= score_cap")
        if self.shared_account_min < 2 or self.combo_min_rules < 1 or self.new_hire_days < 1:
            raise ValueError("shared_account_min >= 2, combo_min_rules >= 1 and new_hire_days >= 1")
        if not set(self.combo_rules) <= set(RULE_BY_ID):
            raise ValueError("combo_rules must name known rules")

    def to_dict(self) -> Dict:
        data = asdict(self)
        data["combo_rules"] = sorted(self.combo_rules)
        return data


# --- Input and output ----------------------------------------------------------------------


@dataclass(frozen=True)
class PayrollRecord:
    """One payroll row after parsing (PRO-29). Missing values are None, never a default."""

    employee_ref: str
    row_number: int
    department: Optional[str] = None
    salary: Optional[float] = None  # gross monthly, naira
    bank_account: Optional[str] = None  # full number, as text
    bank_code: Optional[str] = None  # bank code, or the bank name until codes are mapped
    biometric_id: Optional[str] = None
    attendance_rate: Optional[float] = None  # 0-100
    employment_date: Optional[date] = None


@dataclass(frozen=True)
class EmployeeResult:
    employee_ref: str
    row_number: int
    fraud_score: int
    classification: str
    rules: Tuple[str, ...]  # rule codes, in rule-ID order
    red_flags: Tuple[Dict[str, str], ...]


@dataclass(frozen=True)
class AnalysisResult:
    employees: Tuple[EmployeeResult, ...]
    summary: Dict


# --- Helpers -------------------------------------------------------------------------------


def _biometric_key(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    key = str(value).strip().upper()
    return None if key in _EMPTY_BIOMETRIC else key


def _account_key(record: PayrollRecord) -> Optional[Tuple[str, str]]:
    if record.bank_account is None:
        return None
    digits = "".join(ch for ch in str(record.bank_account) if ch.isdigit())
    if not digits:
        return None
    # Same number at two banks is two accounts (detection_rules.md DR-004, Proposed).
    bank = (record.bank_code or "").strip().upper()
    return bank, digits


# Public names for the network graph (PRO-39), so links match the rules exactly.
biometric_key = _biometric_key
account_key = _account_key


def _naira(amount: float) -> str:
    return f"₦{amount:,.0f}"


def _others(refs: List[str], own: str) -> str:
    others = [r for r in refs if r != own]
    shown = ", ".join(others[:_MAX_REFS_IN_EVIDENCE])
    extra = len(others) - _MAX_REFS_IN_EVIDENCE
    return f"{shown} and {extra} more" if extra > 0 else shown


def _flag(rule_id: str, description: str, evidence: str) -> Dict[str, str]:
    rule = RULE_BY_ID[rule_id]
    return {
        "rule": rule.code,
        "rule_id": rule.rule_id,
        "type": rule.type,
        "severity": rule.severity,
        "description": description,
        "evidence": evidence,
    }


def _skipped_rules(records: Sequence[PayrollRecord], columns: Optional[FrozenSet[str]]) -> List[str]:
    """Rules whose required column is absent from the upload (DATA-002, `rules_skipped`)."""
    if columns is None:
        return []
    return [r.rule_id for r in RULES if not set(r.needs) <= columns]


# --- Analysis ------------------------------------------------------------------------------


def analyze(
    records: Sequence[PayrollRecord],
    as_of: date,
    config: Optional[RuleConfig] = None,
    columns: Optional[FrozenSet[str]] = None,
) -> AnalysisResult:
    """Score every record and build the summary.

    `columns` is the set of record fields present in the upload. A rule that
    needs an absent field is skipped and listed in `summary["rules_skipped"]`;
    leave it as None when every field is present.
    """
    config = config or RuleConfig()
    skipped = set(_skipped_rules(records, columns))
    active = [r.rule_id for r in RULES if r.rule_id not in skipped]

    # Group counts, built once each.
    biometric_keys = [_biometric_key(r.biometric_id) for r in records]
    biometric_groups: Dict[str, List[str]] = defaultdict(list)
    for i, key in enumerate(biometric_keys):
        if key is not None:
            biometric_groups[key].append(records[i].employee_ref)
    account_keys = [_account_key(r) for r in records]
    account_counts = Counter(k for k in account_keys if k is not None)

    employees: List[EmployeeResult] = []
    for i, rec in enumerate(records):
        bio_key, acct_key = biometric_keys[i], account_keys[i]
        flags: List[Dict[str, str]] = []
        attendance = rec.attendance_rate

        ghost = bio_key is None and attendance is not None and attendance > config.ghost_attendance_min
        if DR_001 in active and ghost:
            flags.append(
                _flag(
                    DR_001,
                    "No biometric record with near-perfect attendance",
                    f"Missing biometric but {attendance:g}% attendance",
                )
            )

        if DR_002 in active and bio_key is not None and len(biometric_groups[bio_key]) >= 2:
            group = biometric_groups[bio_key]
            flags.append(
                _flag(
                    DR_002,
                    f"Biometric ID shared with {len(group) - 1} other record(s)",
                    f"Same biometric ID as {_others(group, rec.employee_ref)}",
                )
            )

        if DR_003 in active and rec.salary is not None:
            tenure = (as_of - rec.employment_date).days if rec.employment_date is not None else None
            if rec.salary > config.salary_hard_max:
                flags.append(
                    _flag(
                        DR_003,
                        f"Salary above {_naira(config.salary_hard_max)} limit",
                        f"{_naira(rec.salary)}/month",
                    )
                )
            elif rec.salary > config.salary_new_hire_max and tenure is not None and tenure < config.new_hire_days:
                flags.append(
                    _flag(
                        DR_003,
                        f"Salary above {_naira(config.salary_new_hire_max)} within first year",
                        f"{_naira(rec.salary)}/month after {max(tenure, 0)} days",
                    )
                )

        if DR_004 in active and acct_key is not None and account_counts[acct_key] >= config.shared_account_min:
            n = account_counts[acct_key]
            flags.append(
                _flag(
                    DR_004,
                    f"Bank account receives {n} salaries",
                    f"Account {mask_account(acct_key[1])} linked to {n} employees",
                )
            )

        if DR_005 in active and attendance is not None and attendance > config.attendance_anomaly_min:
            flags.append(_flag(DR_005, "Attendance statistically improbable", f"{attendance:g}% attendance"))

        fired = [f["rule_id"] for f in flags]
        score = sum(config.weights.get(rid, 0) for rid in fired)
        if sum(1 for rid in fired if rid in config.combo_rules) >= config.combo_min_rules:
            score += config.combo_bonus
        score = min(score, config.score_cap)
        if score >= config.high_risk_min:
            classification = "HIGH_RISK"
        elif score >= config.review_min:
            classification = "REVIEW_REQUIRED"
        else:
            classification = "VERIFIED"

        employees.append(
            EmployeeResult(
                employee_ref=rec.employee_ref,
                row_number=rec.row_number,
                fraud_score=score,
                classification=classification,
                rules=tuple(RULE_BY_ID[rid].code for rid in fired),
                red_flags=tuple(flags),
            )
        )

    return AnalysisResult(employees=tuple(employees), summary=_summary(records, employees, as_of, config, skipped))


def _summary(
    records: Sequence[PayrollRecord],
    employees: List[EmployeeResult],
    as_of: date,
    config: RuleConfig,
    skipped: set,
) -> Dict:
    classes = Counter(e.classification for e in employees)
    rule_hits = Counter(code for e in employees for code in e.rules)
    exposure = {"HIGH_RISK": 0.0, "REVIEW_REQUIRED": 0.0}
    departments: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    for i, emp in enumerate(employees):
        rec = records[i]
        flagged = emp.classification != "VERIFIED"  # FR-021
        if emp.classification in exposure and rec.salary is not None:
            exposure[emp.classification] += rec.salary * 12  # uncapped (DEC-024)
        dept = departments[(rec.department or "").strip() or "Unknown"]
        dept[0] += 1
        dept[1] += int(flagged)

    return {
        "as_of": as_of.isoformat(),
        "total_employees": len(employees),
        "flagged_count": len(employees) - classes["VERIFIED"],
        "classification_counts": {c: classes[c] for c in CLASSIFICATIONS},
        "estimated_annual_exposure": {
            "high_risk": round(exposure["HIGH_RISK"], 2),
            "review_required": round(exposure["REVIEW_REQUIRED"], 2),
        },
        "fraud_breakdown": {r.code: rule_hits[r.code] for r in RULES if r.rule_id not in skipped},
        "department_breakdown": [
            {"department": name, "total_employees": total, "flagged_count": flagged}
            for name, (total, flagged) in sorted(departments.items())
        ],
        "rules_skipped": sorted(skipped),
        "rule_config": config.to_dict(),
    }
