# Detection rules: detailed specification

This file goes deeper than the summary catalogue in [BRD.md §7](BRD.md#7-detection-rules-catalogue): exact logic, worked examples, edge cases and the test cases each rule needs. Rule IDs (`DR-xxx`) and codes (`GHOST_WORKER`, …) are stable. Code stores the **code** in `employees.rules[]` and in each red flag's `rule` field. Docs use the **ID**.

Status: **Existing** means implemented in `reference/ghostbuster/backend/app/services/fraud_detector.py` (abbreviated `fraud_detector.py` below). **Proposed** means new. All examples use invented, anonymised values.

## 1. Scoring model

| Item | Value | Origin |
|---|---|---|
| Weights | Per-deployment RuleConfig; strong single signals may reach HIGH_RISK; DR-005 has low weight | DEC-028, DEC-018 |
| Combo bonus | Configured bonus when the configured minimum number of scored rules fire | RuleConfig |
| Cap | 100 | Existing `fraud_detector.py:40` |
| HIGH_RISK | Per-deployment RuleConfig threshold | DEC-028 |
| REVIEW_REQUIRED | Per-deployment RuleConfig threshold | DEC-028 |
| VERIFIED | Below the configured review threshold | DEC-028 |
| Flagged | classification ≠ VERIFIED | Approved (FR-021) |

**Worked examples**

| Record | Rules fired | Calculation | Score | Class |
|---|---|---|---|---|
| EMP-A | DR-001 | RuleConfig weight | Configured score | Depends on configured thresholds |
| EMP-B | DR-004 | RuleConfig weight | May meet HIGH_RISK threshold alone | HIGH_RISK when configured to do so |
| EMP-C | DR-002 + DR-004 | Configured weights + combo bonus, capped at 100 | Configured score | Depends on configured thresholds |
| EMP-D | DR-003 | RuleConfig weight | Configured score | Depends on configured thresholds |
| EMP-E | DR-005 only | Low RuleConfig weight | Configured score | Depends on configured thresholds |

**Rule configuration (`RuleConfig`, P2):** weights and classification thresholds are deployment-specific. Generic defaults, including salary thresholds such as `salary_hard_max=800000` and `salary_new_hire_max=600000`, are illustrative and unsourced, not a claim about a real government scale. Other thresholds include `ghost_attendance_min=99.0`, `attendance_anomaly_min=99.5`, `new_hire_days=365`, and `shared_account_min=5`. Store the configuration with each result (NFR-019). Annual exposure uses uncapped gross monthly salary × 12, by risk class (DEC-024).

**Measured on the reference synthetic file (10,000 rows, as-of 2026-12-02):**

| Rule | Hits | Notes |
|---|---|---|
| DR-001 | 312 | equals the number of rows without a biometric ID: every such row has attendance > 99% (data built to match the rule) |
| DR-002 | 200 | 86 groups |
| DR-003 | 156 | all via the > ₦800,000 branch |
| DR-004 | 181 | 14 accounts, 5 to 23 holders each, every group within one ministry |
| ≥ 2 rules | 2 | combo bonus almost never applies |
| Classes | 9,153 VERIFIED / 533 REVIEW_REQUIRED / 314 HIGH_RISK | |

## 2. Rule specifications

Each rule lists: purpose, data required, logic, red-flag text, examples, edge cases, false positives, required tests.

---

### DR-001 GHOST_WORKER: missing biometric with near-perfect attendance

- **Status:** Existing (`fraud_detector.py:8-9`, flag `:45-51`). Phase P2.
- **Purpose:** someone who never enrolled biometrically yet is recorded as almost always present is likely not a real attendee.
- **Data:** `biometric_id`, `attendance_rate`.
- **Logic:** `biometric_id IS NULL AND attendance_rate > ghost_attendance_min (99.0)`.
- **Flag:** severity HIGH, "No biometric record with perfect attendance", evidence "Missing biometric but 99.6% attendance".
- **Examples:** EMP-F, biometric empty, attendance 99.4 → fires. EMP-G, biometric empty, attendance 99.0 → does not fire (strictly greater). EMP-H, biometric `BIO_X1`, attendance 100 → does not fire (DR-005 may).
- **Edge cases:**
  - Attendance missing: the reference replaced it with 95.0 (`csv_parser.py:53,57`). The rebuild stores NULL, so the rule cannot be evaluated; count it under data quality (DATA-004).
  - Biometric placeholder strings (`""`, `"0"`, `"N/A"`, `"NULL"`) count as empty. **Proposed:** normalise in the parser.
  - `biometric_id` column absent: the rule is skipped and reported (DATA-002).
- **False positives:** new hires awaiting enrolment; data lost in migration; manual registers defaulting to 100%.
- **Tests:** boundary at 99.0 (no fire) and 99.01 (fire); placeholder handling; missing column → skipped; missing attendance → not fired and counted.

### DR-002 DUPLICATE_IDENTITY: biometric ID shared by several records

- **Status:** Existing (`fraud_detector.py:11-13`, flag `:53-61`). Phase P2.
- **Purpose:** one biometric identity should map to one payroll record; duplicates suggest one person drawing several salaries.
- **Data:** `biometric_id`.
- **Logic:** `count(biometric_id) over upload ≥ 2` for non-empty IDs.
- **Flag:** severity HIGH, "Biometric ID shared with N other(s)".
- **Examples:** EMP-J and EMP-K share `BIO_X7` → both fire, each "shared with 1 other". EMP-L alone with `BIO_X8` → no fire.
- **Edge cases:**
  - Case and whitespace differences (`bio_x7 ` vs `BIO_X7`). **Proposed:** trim and upper-case before counting.
  - The reference builds this flag per row with a full scan (`(df["biometric_id"] == row[...]).sum()`), which is O(n²). Use `value_counts` once (FR-015).
- **False positives:** copy-paste errors; re-hire listed twice; the genuine holder is flagged along with the impostor. The case page must show the whole group so reviewers can decide which record is genuine.
- **Tests:** pair, triple, normalisation, empty IDs never grouped, group listed in evidence with masked other-record refs.

### DR-003 SALARY_ANOMALY: salary above range, or high salary with short tenure

- **Status:** Existing (`fraud_detector.py:15-18`, flag `:63-78`). Phase P2; superseded by DR-012 when grade data exists (P8).
- **Purpose:** inflated salaries, or new entries placed straight on high pay, are classic padding.
- **Data:** `salary` (monthly, naira), `employment_date`, run `as_of` date.
- **Logic:** `salary > 800000 OR (salary > 600000 AND (as_of - employment_date).days < 365)`.
- **Flag:** severity MEDIUM, "Salary exceeds civil service range". The reference uses the same text for both branches. **Proposed:** separate texts: "Salary above ₦800,000 limit" and "Salary above ₦600,000 within first year".
- **Examples:** EMP-M, ₦850,000, hired 2019 → fires (branch 1). EMP-N, ₦650,000, hired 3 months before as-of → fires (branch 2). EMP-P, ₦650,000, hired 2 years before → no fire.
- **Edge cases:**
  - `pd.Timestamp.now()` in the reference makes results change day by day (FR-013); use `as_of`.
  - Missing or invalid `employment_date`: branch 2 cannot be evaluated; branch 1 still applies.
  - A future employment date gives negative tenure, so branch 2 fires; also raise DR-018.
- **False positives:** senior grades and special scales; arrears; allowances bundled in.
- **Tests:** 800,000 exactly (no), 800,001 (yes); 600,001 with 364 and 365 days; as_of determinism.

### DR-004 SHARED_ACCOUNT: bank account receives 5 or more salaries

- **Status:** Existing (`fraud_detector.py:20-22`, flag `:80-87`). Phase P2.
- **Purpose:** many salaries into one account is the strongest single sign of an insider collecting ghost salaries.
- **Data:** `bank_account`; rebuild adds `bank_code`.
- **Logic (Existing):** `count(bank_account) ≥ 5`. **Proposed:** group by (`bank_code`, `bank_account`).
- **Flag:** severity HIGH, "Bank account receives N salaries". Evidence must use the masked number (`******1234`, NFR-003). The reference prints the full account (`fraud_detector.py:86`).
- **Examples:** five records with account `…4821` at the same bank → all five fire. Four records → no fire (see DR-006).
- **Edge cases:** leading zeros lost if the account is parsed as a number. Keep it as text (DATA-003; the reference casts to `str` after pandas has already parsed it, `csv_parser.py:58`).
- **False positives:** payroll paying a cooperative or loan account directly.
- **Weight:** configurable and may reach the HIGH_RISK threshold on its own (DEC-028).
- **Tests:** 4 vs 5 holders; same number at two banks (Proposed: not grouped); leading zeros preserved; evidence masked; a configured weight can independently reach HIGH_RISK.

### DR-005 ATTENDANCE_ANOMALY: attendance statistically improbable

- **Status:** Existing rule, weighted in the rebuild (DEC-018). Phase P2.
- **Logic:** `attendance_rate > 99.5`; low configurable weight. In the sample, 361 rows exceed 99.5%.
- **Tests:** low weight contributes to score when the rule fires.

### DR-006 SHARED_ACCOUNT_SMALL: bank account shared by 2–4 records

- **Status:** Proposed. Phase P8 (data already available, so it could move earlier).
- **Logic:** `2 ≤ count(bank_code, bank_account) < shared_account_min`.
- **Why:** DR-004 ignores pairs and small groups. The network graph only links flagged records (`network_builder.py:9`), so these links are invisible today.
- **False positives:** spouses or joint accounts. Medium severity; weight 25 [ASSUMPTION] gives REVIEW_REQUIRED.
- **Tests:** 1, 2, 4, 5 holders (5 goes to DR-004, not both).

### DR-007 DUPLICATE_NATIONAL_ID: NIN or BVN shared

- **Status:** Proposed, P8. Data: `nin` (11 digits), `bvn` (11 digits).
- **Logic:** count per normalised NIN ≥ 2, or per BVN ≥ 2. Validate format; invalid values go to DR-018, not to this rule.
- **Example:** EMP-Q and EMP-R in different departments share a NIN → both HIGH (weight 50).
- **Privacy:** NIN and BVN are sensitive identifiers. Store a keyed hash (HMAC) for matching rather than the raw value [Proposed, DEC to raise in P8], and never display them in full.
- **Tests:** duplicates across departments; invalid formats; hashing gives the same match result.

### DR-008 DUPLICATE_CONTACT: phone or email shared

- **Status:** Proposed, P8. Normalise phone to E.164 (`+234…`), lower-case email.
- **Logic:** count ≥ 2 per normalised value. Low weight (15) because sharing is common; mainly strengthens other rules via the combo bonus and graph edges.
- **Tests:** `0803…` and `+234803…` treated as equal.

### DR-009 PAID_AFTER_EXIT: paid after termination, retirement or death

- **Status:** Proposed, P8. Needs HR master (DATA-006) and pay period (DATA-008).
- **Logic:** `hr.exit_date < period_start` OR `hr.employment_status IN (terminated, retired, deceased, dismissed)`.
- **Example:** HR shows EMP-S retired 2026-06-30. The 2026-09 payroll includes EMP-S → HIGH (weight 60, HIGH_RISK alone).
- **False positives:** last pro-rated salary, terminal benefits or arrears; a late HR update. Allow a configurable grace period (default 0 days).
- **Tests:** exit before, on and after the period start; status-only exits; grace period.

### DR-010 NOT_IN_HR_MASTER: no matching HR record

- **Status:** Proposed, P8.
- **Logic:** left-join payroll to HR on `employee_ref`; for unmatched rows, retry on NIN; still unmatched → fire.
- **False positives:** ID format differences (`EMP_000123` vs `123`). **Proposed:** configurable ID normalisation, plus a report of the unmatched rate. If more than 20% are unmatched, warn that the join keys are probably wrong instead of flagging everyone.
- **Tests:** match on ref, fallback NIN, mass-mismatch warning.

### DR-011 NO_ATTENDANCE_RECORD: no attendance in the pay period

- **Status:** Proposed, P8. Data: attendance register (DATA-007).
- **Logic:** no register row for the period, or `days_present = 0` while `days_expected > 0`.
- **False positives:** approved leave, secondment, field work. Allow HR leave status to suppress the rule.
- **Tests:** absent, zero days, on leave (suppressed).

### DR-012 GRADE_SALARY_MISMATCH: salary outside grade/step band

- **Status:** Proposed, P8. Data: `grade_level`, `step`, salary scale (DATA-011).
- **Logic:** `salary < band_min × (1 - tol)` OR `salary > band_max × (1 + tol)`, with `tol` default 5% [ASSUMPTION]. Replaces DR-003 when grade data is present; DR-003 then switches off to avoid double counting.
- **False positives:** allowances inside the amount, arrears, special scales.
- **Tests:** inside the band, just outside, unknown grade (DR-018), DR-003 switched off.

### DR-013 NEAR_DUPLICATE_NAME: similar names plus a shared attribute

- **Status:** Proposed, P8.
- **Logic:**
  1. Normalise names: lower-case, remove titles (Mr, Mrs, Dr, Alhaji, Chief), strip punctuation, sort tokens.
  2. Block candidates (same first letter or same DOB) to avoid O(n²) comparisons.
  3. Compute Jaro-Winkler similarity; fire at ≥ 0.92 [ASSUMPTION] AND at least one of: same DOB, same account, same phone, same address.
- **Why the second attribute:** names repeat heavily. The reference sample has 168 distinct names over 10,000 rows, and real Nigerian payrolls share many common names.
- **Tests:** token reorder, one-letter variation, common name without shared attribute (no fire), performance on 50,000 rows.

### DR-014 SHARED_ADDRESS: many records at one address

- **Status:** Proposed, P8. Low weight (10).
- **Logic:** normalised address shared by ≥ 4 [ASSUMPTION] records. Use an allow-list of known staff quarters and barracks to suppress.
- **Tests:** normalisation (`No. 5` vs `5`), allow-listed address.

### DR-015 ABNORMAL_PAY_CHANGE: unexplained change between periods

- **Status:** Proposed, P8. Needs at least two periods (FR-052).
- **Logic:** fires on any of these:
  - `|salary_t - salary_{t-1}| / salary_{t-1} > 25%` with an unchanged grade or step;
  - the record is absent in t-1 but present in t-2 ("reactivated");
  - unit headcount grows by more than 10% with no hiring batch [ASSUMPTION thresholds].
- **False positives:** promotions, organisation-wide reviews, arrears.
- **Tests:** each trigger, and the promotion case (no fire).

### DR-016 SERVICE_LIMIT_EXCEEDED: past retirement age or maximum service

- **Status:** Proposed, P8.
- **Logic:** at period start, compare age or service years with generic, configurable limits. Defaults are illustrative and unsourced; do not claim they match a real government scale (DEC-028).
- **Tests:** birthday on period start, sector override.

### DR-017 ACCOUNT_NAME_MISMATCH: bank account name differs from payroll name

- **Status:** Proposed, P8. The Squad lookup client exists in the reference (`squad_service.py:63-139`) but no flow calls it.
- **Logic:** for a future sandbox-only integration, lookup per candidate (rate-limited, cached per upload); token-set similarity < 0.8 [ASSUMPTION] fires. A failed lookup gives "unknown" and does not fire.
- **Scope note:** this integration is outside the MVP (DEC-029).
- **Tests:** reordered names (no fire), different person (fire), lookup failure (unknown).

### DR-018 DATA_INTEGRITY: implausible or missing key values

- **Status:** Proposed, part in P3 (parser) and part in P8 (DOB-based checks).
- **Logic:** fires on any of these:
  - future `employment_date`;
  - `employment_date` before age 16 (needs DOB);
  - salary = 0 (negative or non-numeric salaries are rejected at upload, DQ-03);
  - attendance outside 0–100;
  - NIN or BVN not 11 digits;
  - unknown grade.

  Invalid required values reject the row at upload (FR-002); the rest are flags.
- **Weight:** 0. A zero salary makes a record ineligible for payout.
- **Tests:** each condition.

## 3. Red flag format (Approved, FR-011)

```json
{
  "rule": "SHARED_ACCOUNT",
  "rule_id": "DR-004",
  "type": "NETWORK",
  "severity": "HIGH",
  "description": "Bank account receives 7 salaries",
  "evidence": "Account ******4821 linked to 7 employees"
}
```

`type` (ATTENDANCE, BIOMETRIC, SALARY, NETWORK) is kept for compatibility with the reference schema (`backend/app/models/schemas.py:20-24`). The UI must use `rule`, never `type`, to label fraud types.

## 4. Adding or changing a rule

1. Add or modify the spec here and the summary in BRD §7. Rules need an ID, code, data, logic, weight, false positives and tests.
2. Add or adjust its row(s) in `requirements.csv` (`Linked_Rule_ID`).
3. Record a decision in `decisions.md` if a weight or threshold changes.
4. Implement in `backend/app/domain/detection.py` with tests, then update `changelog.md` and `progress.md`.
