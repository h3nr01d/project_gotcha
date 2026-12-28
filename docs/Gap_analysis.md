# Gap analysis: reference vs target

**Compared:**

- **Current state:** the reference implementation, `reference/ghostbuster/` (paths below are relative to it unless they start with `docs/`, `backend/` or `supabase/` of this repo).
- **Target state:** the BRD and `requirements.csv`.

**Scales:**

- **Effort:** S < 1 day, M 1–3 days, L > 3 days.
- **Priority:** MoSCoW, from the linked requirement.
- **Status:** `Open`, `In Progress`, `Closed` (fixed in the rebuild and verified).

## Summary

| Priority | Count |
|---|---|
| Must | 18 |
| Should | 7 |

**Top 5 gaps** (impact × priority):

1. GAP-005: unsafe payouts.
2. GAP-001: no auth.
3. GAP-024: circular evaluation.
4. GAP-015: scoring that under-rates strong signals.
5. GAP-016: missing rule coverage for the core ghost-worker scenarios.

## Gaps

| ID | Area | Current state (reference) | Desired state | Impact | Effort | Priority | Recommended action | Linked | Status |
|---|---|---|---|---|---|---|---|---|---|
| GAP-001 | Security | No authentication or authorisation on any endpoint, including disbursement (`backend/app/routers/*.py`) | Sign-in, verified tokens, roles (auditor, approver, admin) | Anyone with the URL can read payroll data and trigger payments | M | Must | Implement FR-040–FR-042 in P3/P4 | FR-040, FR-041, FR-042, NFR-001 | Closed |
| GAP-002 | Audit | No audit trail | Append-only audit_log for every state change, viewer later | Decisions and payments cannot be proven or investigated | M | Must | Table done (P1); writer in P3; viewer P9 | FR-044, FR-045, NFR-005 | In Progress |
| GAP-003 | Review workflow | Case actions are a 1.4 s `setTimeout`; nothing saved (`frontend/src/app/case/[id]/page.tsx:269-273`) | Persisted review status, note, reviewer, time, audited | Core investigation feature is fake | M | Must | PATCH review endpoint + UI in P5 | FR-024 | Closed |
| GAP-004 | Network graph | Graph renders 8 hardcoded people with `alert()` popups (`frontend/src/components/FraudNetworkGraph.tsx`); `getNetworkGraph` never called | Graph from `/graph` endpoint with component ids, click to case | Misleads users and demo audiences | M | Should | Feed React Flow from real data in P5 | FR-025 | Closed |
| GAP-005 | Payouts | `bank_name` sent as Squad `bank_code` (`backend/app/routers/squad.py:105`); UI fires live `dry_run=false` with no preview, auth, cap or maker-checker (`frontend/src/app/results/page.tsx:325-337`); no persistence of payouts; references not stored; hardcoded merchant-specific reference prefix (`squad.py:104`) | No payout integration in MVP; retain these safeguards as future sandbox-only work if payouts return (DEC-029) | Real transfers fail or go wrong; double payment possible; no record of money moved | L | Could | Future sandbox only; no MVP implementation | FR-030, FR-031, FR-032, FR-033, FR-034, NFR-006 | Closed |
| GAP-006 | Jobs | Parsed rows held in process memory (`backend/app/routers/upload.py:29`); status in memory (`services/analysis_store.py`); restart strands upload in `processing` | Rows persisted first; DB lease job, retries, recovery | Lost uploads on free hosts that sleep | M | Must | P3 jobs service using `claim_upload()` | FR-004, NFR-009 | Closed |
| GAP-007 | Consistency | "Flagged" = not VERIFIED in backend, = HIGH_RISK on results page (`results/page.tsx:218-224`); UI guesses fraud type from flag type, so duplicate biometrics show as "Ghost Worker" (`cases/page.tsx:59-66`); risk badge threshold 80 unrelated to classification | One flagged definition; rule IDs on flags; shared `lib/fraud.ts` | Users see different numbers on different pages | S | Must | FR-011 (P2), FR-021 (P4) | FR-011, FR-021 | Closed |
| GAP-008 | Performance | `/analysis/results` returns every employee (10k rows) in one payload (`routers/analysis.py:100-102`); list endpoint loads all rows and sorts in Python (`routers/employees.py:79-103`); red flags built with per-row full scans (`fraud_detector.py:54,80`) | Server-side filter/sort/page; vectorised detection | Slow pages, memory spikes, timeouts at 50k rows | M | Must | FR-015, FR-022, NFR-008 | FR-015, FR-022, NFR-008 | Closed |
| GAP-009 | Privacy | Full account numbers in UI, API, CSV exports and red-flag evidence; Squad service logs account numbers (`services/squad_service.py:117-131`); skip warning logs account and bank (`routers/squad.py:120-126`) | Masked everywhere; full values are for backend processing only; no PD in logs | NDPA exposure; leak via logs | M | Must | Masking module P2; logging rules per module | NFR-003, NFR-004 | Closed |
| GAP-010 | Testing | No automated tests; `backend/test_fraud_detection.py` imports modules that don't resolve and reads a missing path | pytest suite for rules, guards, jobs; CI | Regressions invisible | M | Must | Tests per phase; CI in P7 | NFR-014 | Closed |
| GAP-011 | Build hygiene | `pandas==2.03` invalid (install fails); `httpx` missing; two networkx pins (root 3.6.1, backend 3.3); dead `services/analysis_service.py` (also reads wrong key, so flagged_count would be 0); stray empty `backend/mkdir`; duplicate `synthetic_payroll.csv.xls` (identical CSV) | Installable pinned deps; no dead code | Fresh setup fails | S | Must | Clean in rebuild (P1 done for backend deps) | NFR-020 | In Progress |
| GAP-012 | Security | CORS hardcoded to `*` ignoring config (`backend/app/main.py:39-45`); `ALLOWED_ORIGINS` in `.env.example` is JSON while README says comma-separated | CORS from env, explicit methods/headers | Any site can call the API | S | Must | Done in P1 (`backend/app/main.py`) | NFR-001 | Closed |
| GAP-013 | Ingestion | Upload page lists columns "Employee ID, Name, Ministry, Grade Level, Bank Account, Monthly Salary, NIN" and downloads a sample with those headers (`frontend/src/app/upload/page.tsx:40-62`); parser requires `name, ministry, salary, bank_account, bank_name, employment_date` | One template that matches the parser | First-time users fail at the first step | S | Must | FR-006 in P4 | FR-006, DATA-001 | In Progress |
| GAP-014 | Detection | `pd.Timestamp.now()` per call (`fraud_detector.py:17,71`); thresholds hardcoded | as_of date; RuleConfig stored with result | Results change by date run; cannot tune per client | S | Must | FR-013, NFR-019 in P2 | FR-013, NFR-019, BR-012 | Closed |
| GAP-015 | Scoring design | Only DR-001 reaches HIGH_RISK alone; 23 salaries into one account = 45 (REVIEW_REQUIRED); DR-005 shown but weight 0; combo bonus fired on 2 of 10,000 sample rows | Calibrated weights where strong single signals can be HIGH_RISK; consistent display | Real rings under-prioritised | S (code) / M (calibration) | Should | Keep parity in P2 (DEC-003), decide Q-006, recalibrate in P9 | FR-012, Q-006, DEC-018 | Open |
| GAP-016 | Rule coverage | 4 scored rules over 8 columns; no HR, termination, identity (NIN/BVN), contact, address, grade, name-similarity or period-change checks; README claims name similarity | Rules DR-006–DR-018 using new data sources | Misses the most common ghost types (paid after exit, not in HR) | L | Should | P8 after Q-003 | BR-011, FR-050–FR-054 | Open |
| GAP-017 | Data quality | Missing attendance → 95.0, invalid salary → 0 (`utils/csv_parser.py:53-57`); CSV `id` overwritten with UUID (`routers/upload.py:65-67`); pandas error text echoed to user (may contain values) | NULLs, row-number errors, employee_ref kept, DQ counts | Rules silently off; records untraceable to source | S | Must | DEC-019; P3 parser | DATA-002, DATA-004, FR-002 | Closed |
| GAP-018 | Limits | No file size limit; no rate limiting | 10 MB streaming cap; per-user rate limits | Memory exhaustion, abuse | S | Must | P3 | FR-001, NFR-011 | Closed |
| GAP-019 | Deployment | `render.yaml` with `ALLOWED_ORIGINS="*"`; frontend `.env.production` committed pointing at a Railway API; README "Live links TBD"; no CI | DEPLOY.md, CI, one documented target | Cannot reproduce deployment | M | Must | P7 | NFR-014, NFR-015 | In Progress |
| GAP-020 | Reporting | Ad-hoc CSV downloads only (full account numbers); no audit report; no quality metrics | Masked exports (P4), audit report and metrics (P9) | Hard to use for audit files | M | Should | FR-026, FR-060, FR-061 | FR-026, FR-060, FR-061 | In Progress |
| GAP-021 | Compliance | No privacy notice, DPIA, retention or deletion | NDPA basics before real data | Legal exposure | M | Must | NFR-012, NFR-013 in P9 (before real data) | NFR-012, NFR-013 | Open |
| GAP-022 | Navigation | Current upload id stored in `localStorage`; no upload history (`results/page.tsx:167-180`) | Routes carry `uploadId`; `/uploads` list | Results lost between devices/sessions | S | Must | FR-005 (P3), routes in P4 | FR-005 | Closed |
| GAP-023 | Branding | Sidebar footer names a national government and ministry (`components/sidebar.tsx:100-104`); "GhostBuster" name | Neutral branding | Implied endorsement; trademark risk | S | Should | DEC-020 | DEC-020, Q-015 | Open |
| GAP-024 | Evaluation | Sample data has no labels; every missing-biometric row has >99% attendance, i.e. generated to match DR-001; 14 shared accounts all ≥5 holders and single-ministry | Labelled synthetic data with noise; real pilot data | Quality claims are circular | M | Should | DEC-022; DATA-005 | DATA-005, FR-061, BR-013 | In Progress |
| GAP-025 | Loss estimate | Flagged salaries capped at ₦300,000 × 12, including REVIEW_REQUIRED, formula hidden | Documented, agreed formula shown on screen | Misleading headline number | S | Should | Q-005 | BR-005, FR-014 | In Progress |
