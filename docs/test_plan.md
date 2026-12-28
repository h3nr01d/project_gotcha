# Test plan

Covers the MVP rebuild (P1–P5 and P7) and the test data needed for P8. P6 payouts are deferred from the MVP. The strategy summary and Definition of Done are in `QA_Log.md`; findings and test runs are logged there.

## 1. Scope

**In scope:**

- Detection rules and scoring.
- Parsing and validation.
- Jobs and recovery.
- API authorisation.
- Review workflow.
- Network graph.
- Approved/blocked payee export.
- Masking and privacy.
- Audit log.
- Database security (RLS, append-only).
- Frontend build and main flows.
- Deployment smoke tests.

**Out of scope (for now):**

- Load testing beyond 50,000 rows.
- Penetration testing (Proposed before real data, P9).
- Browser matrix testing beyond current Chrome, Firefox and Safari.
- Payout preview/execution and Squad integration.

## 2. Approach by level

| Level | Target | Technique | Phase |
|---|---|---|---|
| Unit: domain | `domain/detection.py`, `network.py`, `masking.py`, `parsing.py` | Table-driven pytest with tiny DataFrames; property checks (score within 0–100, determinism) | P2, P3 |
| Unit: services | jobs, audit | pytest with fakes; no network | P3 |
| API | MVP endpoints | FastAPI TestClient + in-memory repository + signed test JWTs (JWKS and HS256) | P3–P5 |
| Database | Migration, RLS, triggers, `claim_upload` | SQL scripts against a scratch Supabase project or local Postgres | P1, each new migration |
| Frontend | Lint, types, build | eslint, tsc, `next build` in CI | P4+ |
| End-to-end | Full user journey | Manual script (§6) on local and deployed stacks | P5, P7 |
| Privacy | No account numbers or names leak | Helper that scans response bodies, CSV exports, audit rows and captured logs for 10-digit sequences and sample names | P2+ |
| Quality | Precision and recall per rule | Benchmark test on labelled synthetic data | P2+, P8 |
| Performance | 50,000-row detection < 10 s | Timed pytest (marked `slow`) | P2 |

## 3. Requirement coverage

Every in-scope Must requirement in `requirements.csv` needs at least one test named after its ID (e.g. `test_fr002_rejects_missing_required_column`). Key mappings:

| Requirement | Test focus |
|---|---|
| FR-010, FR-012 | Each rule's boundaries; weights; combo; cap; class boundaries 24/25/49/50 |
| FR-011, NFR-003 | Every flag has `rule`; evidence masked |
| FR-013, FR-015 | Same input + as_of produces identical output |
| FR-001, FR-002, FR-003, DATA-004 | 413 on size; 400 on rows; row-number-only errors; unknown bank; no silent defaults |
| FR-004, NFR-009 | Run twice gives same state; lease expiry leads to re-queue; max attempts leads to failed |
| FR-021 | Flagged count equal across summary, list and export |
| FR-024, FR-044 | Review persists; audit row with before/after |
| FR-030–FR-034 | Deferred from the MVP; test only if sandbox payouts return |
| FR-041, FR-042, NFR-001 | Valid, expired, wrong-aud and wrong-key tokens; role checks; revocation within 60 s |
| NFR-002, NFR-005 | Anon key denied on all tables; UPDATE/DELETE/TRUNCATE audit_log fails |
| NFR-011 | 6th upload in a minute returns 429 |
| NFR-001, NFR-003, NFR-004, FR-044 | Sweeps over every route, built from `app.routes` (`tests/test_api_sweeps.py`): role matrix; no unmasked account in any response, error or log line; one audit row per write; malformed uploads refused |

## 4. Test data

### 4.1 Synthetic payroll generator (`scripts/make_sample.py`, P2, DEC-013, DEC-022)

**Requirements for the generator:**

- **Deterministic:** `--seed`, `--rows` (default 10,000), `--as-of`.
- **Obviously fake identities:** names built from a fixed list of invented syllables or "Test Person 00123"; account numbers in a reserved range (e.g. starting `99`); biometric IDs `TEST-BIO-…`. No real names, NINs or accounts, and nothing copied from `reference/`.
- **Generic payroll structure:**
  - about 10 departments;
  - 5–10 banks represented in the maintained bank table (verified official codes before use);
  - log-normal salary around ₦290,000 median, range ₦80,000–₦1,500,000;
  - employment dates over 10 years;
  - attendance mostly 85–99%.
- **Seeded scenarios**, with counts configurable and each written to the labels file (`row_number, employee_id, scenario, is_ghost, expected_rules`). `is_ghost = 1` marks a fraudulent record that should be flagged (a ghost or a padded salary). In a shared-account or shared-biometric group, the first record is the genuine one (`is_ghost = 0`).
- **Built (PRO-25):** `python3 scripts/make_sample.py [--rows N] [--seed S] [--as-of YYYY-MM-DD] [--scenario NAME=COUNT] [--with-errors]` writes `sample_data/payroll_<rows>.csv` and `payroll_<rows>_labels.csv`. Only the 100-row pair is committed; regenerate the 10,000-row pair locally. Rows that fail upload validation (out-of-range attendance, unknown bank) appear only with `--with-errors`, so the default file always uploads. On the default 10,000-row file, the baseline thresholds flag 826 records: precision 0.83, recall 0.81. The detector benchmark (PRO-26) must reproduce these numbers.

| Scenario | Seeds | Expected rule |
|---|---|---|
| Classic ghost | no biometric + attendance > 99 | DR-001 |
| Ghost with realistic attendance (noise) | no biometric + attendance 92–98 | none in P2 (tests recall gap honestly) |
| Duplicate identity | 2–3 rows share a biometric ID, different names | DR-002 |
| Salary padding | salary > ₦800k; or > ₦600k with < 1 year tenure | DR-003 |
| Account ring | 5–25 rows into one account, spread across ministries | DR-004 |
| Small shared account | 2–4 rows into one account | DR-006 (P8) |
| Legitimate lookalikes (false-positive bait) | senior staff on high pay; new hire without biometric and 95% attendance; spouses sharing an account | should **not** be HIGH_RISK |
| Data errors | future employment date, zero salary, out-of-range attendance, unknown bank | DR-018 or validation errors |

The noise scenarios break the circular evaluation found in the reference (GAP-024).

### 4.2 P8 test data

The generator gains optional outputs:

- an HR master with statuses and exit dates (some exited staff still in payroll: DR-009; some payroll rows absent from HR: DR-010);
- shared NIN, phone and address groups;
- an attendance register with zero-presence staff, including staff on leave (suppression case);
- a salary scale with out-of-band records;
- a second pay period with salary jumps, promotions (no fire) and reactivated records.

### 4.3 Edge-case fixtures (small hand-written CSVs in `backend/tests/fixtures/`)

- Empty file.
- Header only.
- Missing each required column.
- 50,000 and 50,001 rows (generated in the test).
- BOM-prefixed UTF-8.
- Account numbers with leading zeros.
- Placeholder biometric values.
- Duplicate `id` values.

## 5. Environments

| Environment | Database | Squad | Use |
|---|---|---|---|
| Unit/API tests | In-memory fake | Not used | Every commit, CI |
| Local dev | Personal Supabase project | Not used | Synthetic-data development, E2E by hand |
| Staging (P7) | Separate Supabase free project | Not used | E2E before demo or pilot |
| Pilot | Client-approved project | Not used in MVP | Only after legal advice and a data processing agreement (DEC-025) |

## 6. End-to-end script (manual, P5–P7)

`scripts/e2e_check.py` runs steps 1, 2 and 4–8 through the deployed API as user A and user B and checks step 9's mock mode (PRO-48). It prints PASS or FAIL per step, then the steps left to do by hand: 3, the browser parts of 5, 6 and 9, and 10, for which it prints the SQL to run. Usage is in the script's docstring. `backend/tests/test_e2e_script.py` runs it against the app in memory, so it is known to pass on a correct backend.

1. Sign in as user A (auditor) and user B (approver).
2. As A, upload the 10,000-row synthetic file with its monthly pay period. Status goes queued → processing.
3. Kill the backend during processing, then restart it. The upload reaches `completed` (attempts = 2).
4. Numbers on results equal `analysis_results`. The flagged count is equal on results and cases.
5. In the browser network tab and the CSV export, no full account number appears.
6. The graph shows the real seeded account rings; clicking a node opens the case.
7. As A, clear one flagged record with a note, confirm another as a ghost, and escalate a third with a note. As B, resolve the escalated case with a note. Reload: decisions persist and the audit log records each transition.
8. Export the approved/blocked payee list and verify the included records match their review outcomes; no full account number appears.
9. Confirm no payment or payout request is sent in the MVP flow.
10. `audit_log` lists every step above.

## 7. Entry and exit criteria

- **Entry (per phase):** previous phase done; acceptance criteria known; test data available.
- **Exit (per phase):**
  - all phase acceptance criteria pass;
  - no open Critical or High QA entries for the phase;
  - privacy scan clean;
  - results logged in `QA_Log.md`.
