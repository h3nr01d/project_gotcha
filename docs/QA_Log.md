# QA log

One row per finding or test run worth remembering. Entries QA-001 to QA-020 and QA-023 to QA-025 come from a code review and data analysis of `reference/ghostbuster/` on 2026-12-02. They record defects the rebuild must **not** reproduce; each turns into a regression test in the phase shown. QA-021 and QA-022 track the current rebuild.

**Values used:**

- **Status:** `Open`, `In Progress`, `Fixed` (code changed, test pending), `Verified` (test passes), `Won't Fix`.
- **Severity:**
  - `Critical`: money or data at risk.
  - `High`: core feature wrong.
  - `Medium`: wrong in some cases or degraded.
  - `Low`: cosmetic or minor.

## Test strategy (summary)

The full plan is in `test_plan.md`.

| Level | What | Tool | When |
|---|---|---|---|
| Unit | Detection rules, scoring, masking, parser, payout guards, auth helpers | pytest | Every commit (P2 onward) |
| API | Endpoints against an in-memory repository fake | pytest + FastAPI TestClient | Every commit (P3 onward) |
| Database | Migration applies; RLS denies browser roles; audit_log append-only; `claim_upload` semantics | SQL against a Supabase project or local Postgres | When migrations change |
| Frontend | Lint, type-check, build; key flows by hand | eslint, tsc, next build | Every PR (P4 onward) |
| End-to-end | Upload → kill backend → recovery → results → review → payout preview/execute (mock) | Manual script (`test_plan.md` §6) | End of P5, P6, P7 |
| Privacy | Scan responses, exports, logs for full account numbers and names | pytest helper + grep on captured logs | Every commit (P2 onward) |
| Quality | Precision/recall per rule on labelled synthetic data | pytest benchmark | P2 onward (labels: DEC-022) |

## Definition of Done (per change)

- [ ] Linked requirement IDs named in the commit or PR description.
- [ ] Acceptance criteria from `requirements.csv` met and demonstrated by a test, or by a manual check recorded here.
- [ ] New or changed rules have positive, negative and boundary tests.
- [ ] `pytest` and `ruff` pass locally; frontend `npm run lint && npm run build` pass if touched.
- [ ] No full account number, name or other personal data in logs, errors, exports or audit rows (privacy scan passes).
- [ ] State-changing actions write an audit row.
- [ ] `progress.md`, `changelog.md` and the requirement `Status` in `requirements.csv` updated; new decisions in `decisions.md`.
- [ ] Reviewed by the other founder (or a /code-review pass when working solo).

## Log

| ID | Date | Area / feature | Test type | Description | Expected | Actual | Status | Severity | Linked req | Tester | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| QA-001 | 2026-12-02 | Payouts: bank code | Code review | Transfer request built from employee row | `bank_code` is the bank's numeric code (e.g. 3 digits) | `bank_name` ("Zenith") used as `bank_code` (`backend/app/routers/squad.py:105`) | Open | Critical | FR-003, FR-031 | Claude (review) | Reference defect; regression test in P6 |
| QA-002 | 2026-12-02 | Payouts: confirmation | Code review | Disburse button on results page | Preview, approval by a second user, cap | Confirm dialog posts `dry_run=false` directly; no auth (`frontend/src/app/results/page.tsx:325-337`) | Open | Critical | FR-030, FR-031 | Claude (review) | P6 |
| QA-003 | 2026-12-02 | Case review | Code review | Click "Confirm ghost" / "Clear" / "Escalate" | Status saved, visible after reload, audited | `setTimeout` shows "done"; nothing sent or saved (`frontend/src/app/case/[id]/page.tsx:269-273`) | Open | High | FR-024 | Claude (review) | P5 |
| QA-004 | 2026-12-02 | Network graph | Code review | Open results or case page | Graph of the upload's linked records | Same 8 hardcoded people on every page; `alert()` on click (`frontend/src/components/FraudNetworkGraph.tsx:37-119,299-311`) | Open | High | FR-025 | Claude (review) | P5 |
| QA-005 | 2026-12-02 | Flagged count | Data analysis | Run reference rules on the 10,000-row sample | Same flagged count on every surface | Backend flagged = 847 (533 REVIEW_REQUIRED + 314 HIGH_RISK); results page counts 314 (HIGH_RISK only) | Open | High | FR-021 | Claude (analysis) | P4 regression test: counts equal |
| QA-006 | 2026-12-02 | Fraud type labels | Code review | Record with shared biometric ID (DR-002) | Labelled "Duplicate identity" | Labelled "Ghost Worker" because both DR-001 and DR-002 use flag type BIOMETRIC (`frontend/src/app/cases/page.tsx:59-66`) | Open | Medium | FR-011 | Claude (review) | P2/P4 |
| QA-007 | 2026-12-02 | Analysis job | Code review | Restart backend during analysis | Upload resumes and completes | Rows only in memory (`employee_cache`); upload stays `processing`; status store lost (`backend/app/routers/upload.py:29,125-131`) | Open | High | FR-004, NFR-009 | Claude (review) | P3 test: lease expiry → re-queue |
| QA-008 | 2026-12-02 | Results API | Code review | GET results for 10,000-row upload | Summary only; employees paginated | Every employee row returned in one response (`backend/app/routers/analysis.py:100-102`) | Open | Medium | NFR-008, FR-022 | Claude (review) | P3 |
| QA-009 | 2026-12-02 | Privacy | Code review | Inspect UI, API, exports, red-flag evidence, logs | Masked account numbers only | Full numbers in case page, CSV exports, DR-004 evidence (`fraud_detector.py:86`) and Squad logs (`services/squad_service.py:117-131`, `routers/squad.py:120-126`) | Open | Critical | NFR-003, NFR-004 | Claude (review) | Privacy scan test from P2 |
| QA-010 | 2026-12-02 | Setup | Static analysis | `pip install -r backend/requirements.txt` | Installs | `pandas==2.03` is not a valid release | Open | High | NFR-020 | Claude (review) | Rebuild pins valid versions (P1) |
| QA-011 | 2026-12-02 | Setup | Static analysis | Import `services/squad_service.py` | Imports | `httpx` used but not in requirements | Open | High | NFR-020 | Claude (review) | Rebuild includes httpx (P1) |
| QA-012 | 2026-12-02 | Tests | Static analysis | Run `backend/test_fraud_detection.py` | Test passes | Imports `fraud_detector` from cwd and reads `generated_data/…`, which doesn't exist; not a pytest test | Open | Medium | NFR-014 | Claude (review) | Replaced by pytest suite (P2) |
| QA-013 | 2026-12-02 | Upload template | Code review | Download sample from upload page and upload it | Accepted | Sample headers (`Employee ID, Name, … NIN, Last Biometric`) lack required `salary`, `bank_account`, `bank_name`, `employment_date` (`frontend/src/app/upload/page.tsx:40-62`) → 400 | Open | High | FR-006 | Claude (review) | P4 |
| QA-014 | 2026-12-02 | Parser | Code review | CSV without `attendance_rate` | Value unknown; DR-001 reported as skipped | Filled with 95.0, so DR-001 can never fire, silently (`utils/csv_parser.py:52-53,57`) | Open | Medium | DATA-002, DATA-004 | Claude (review) | P3 |
| QA-015 | 2026-12-02 | Parser | Code review | Salary "abc" in one row | Row rejected with row number | Salary becomes 0; record looks valid (`utils/csv_parser.py:56`) | Open | Medium | DATA-004, FR-002 | Claude (review) | P3 |
| QA-016 | 2026-12-02 | Detection determinism | Code review | Same file analysed on two dates | Identical result for same as_of | Tenure uses `pd.Timestamp.now()` (`fraud_detector.py:17,71`) | Open | Medium | FR-013 | Claude (review) | P2 |
| QA-017 | 2026-12-02 | Analysis summary | Code review | Store fraud_breakdown | JSON object in jsonb | `json.dumps` stores a JSON string in jsonb; readers must re-parse (`routers/upload.py:207`, `routers/analysis.py:31-50`) | Open | Low | FR-014 | Claude (review) | P3 |
| QA-018 | 2026-12-02 | CORS | Code review | Request from unlisted origin | Rejected | `allow_origins=["*"]` hardcoded (`backend/app/main.py:39-45`) | Fixed | Medium | NFR-001 | Claude (review) | Rebuild `backend/app/main.py` reads ALLOWED_ORIGINS (P1, c4f5637); verify with QA-021 |
| QA-019 | 2026-12-02 | Squad mock | Code review | Mock account lookup for same account after restart | Same mock name | Python `hash()` is salted per process (`services/squad_service.py:52`) | Open | Low | FR-033 | Claude (review) | Use hashlib in P6 |
| QA-020 | 2026-12-02 | Analysis summary | Code review | Analysis runs twice for one upload | One analysis_results row | Plain insert, no unique key, so duplicate rows; reader picks `data[0]` | In Progress | Medium | FR-004 | Claude (review) | `analysis_results.upload_id` unique in `0001_init.sql`; upsert in P3 |
| QA-021 | 2026-12-02 | Rebuild P1 | Unit | Run `backend/tests/` (test_app.py, test_config.py) | All pass | Not run: dependencies not installed in `backend/.venv` (Python 3.9, pip only) | Open | Medium | NFR-017, NFR-006, NFR-001 | – | Decide Python version first (Q-014) |
| QA-022 | 2026-12-02 | Rebuild P1 | Database | Apply `supabase/migrations/0001_init.sql` to a Supabase project; query tables with anon key; UPDATE audit_log | Applies; anon denied; UPDATE fails | Not yet run | Open | Medium | NFR-002, NFR-005 | – | Needs a Supabase project |
| QA-023 | 2026-12-02 | Network graph | Code review | Two employees share an account (2 holders) | Visible link for investigators | Graph only includes flagged records and DR-004 needs ≥5, so pairs never appear (`services/network_builder.py:9`) | Open | Low | FR-025, DR-006 | Claude (review) | P5/P8 |
| QA-024 | 2026-12-02 | Results API | Code review | GET results for an unknown upload id | 404 | Returns 202 "processing" forever; client polls indefinitely (`routers/analysis.py:94-98`) | Open | Medium | FR-005 | Claude (review) | P3 |
| QA-025 | 2026-12-02 | Validation errors | Code review | Upload malformed CSV | Message with row/column only | pandas exception text returned to the user, which can include cell content (`utils/csv_parser.py:42-43`) | Open | Medium | FR-002, NFR-004 | Claude (review) | P3 |
| QA-029 | 2026-12-05 | Frontend shell (P4) | Lint, type-check, build, smoke | `npm run lint`; `tsc --noEmit`; `npm run build`; `next start` then fetch /, /upload, /uploads, /cases, /network, /payouts; WCAG contrast calc on theme colours | Lint/type/build clean; each route 200 with skip link, `main` landmark, labelled nav, exactly one `aria-current` on its own link; / redirects to /upload; contrast ≥ 4.5:1 | All as expected: 7 static routes; `/` → 307 /upload; muted text 7.64:1 (was 4.51:1 in reference), accent-on-active 8.64:1, skip link 11.86:1; no Supabase references in `frontend/src` | Verified | – | NFR-016 | Claude | PRO-33. Automated axe check and keyboard run-through still to do once real screens exist (PRO-36/37) |
| QA-032 | 2026-12-05 | Frontend sign-in (P4) | Unit, build, smoke | `npm test` (vitest); lint; `tsc --noEmit`; build; `next start` without Supabase env, fetch each route, /login, /auth/callback | Unauthenticated → /login with safe `next`; expired session flagged; valid session passes; callback rejects off-site `next`; Bearer header on backend calls; 401 → sign-out + /login | 48/48 tests pass; lint/type/build clean; built app: all 6 app routes 307 → /login (fail closed), /login renders form without the sidebar, callback 307 → /login, static assets not guarded | Verified | – | FR-040 | Claude | PRO-34. Live magic-link round trip not run: needs a Supabase project (PRO-20) |
| QA-027 | 2026-12-05 | CI workflow | Static + local run | `.github/workflows/ci.yml`: actionlint; the same backend commands run locally (Python 3.9, pinned requirements-dev) | Workflow valid; tests pass; lint clean | actionlint clean; `pytest -m "not slow"` 8 passed; `ruff format --check` clean; `ruff check` fails on 2 pre-existing UP011 findings (`app/config.py`, `app/db/client.py`), so the backend job is red until PRO-19 fixes them; gitleaks runs only in CI. First CI run: Python 3.9 is not available on ubuntu-latest (26.04), and gitleaks-action needs a paid licence for organisation repos, so CI now uses Python 3.12 and the gitleaks CLI image | Open | Medium | NFR-014, NFR-018 | Claude | Confirm the PR's own CI run; making CI a required check on main needs a repo admin |

| QA-028 | 2026-12-05 | Auth dependencies | Unit | `backend/tests/test_deps.py` (37 cases): no/malformed token 401; expired, wrong audience/issuer, missing sub/exp, unknown kid, foreign signature, alg none, HS256 without secret, algorithm confusion 401; RS256/ES256 via JWKS and HS256 with secret 200; wrong role 403; role cache TTL and revocation; role lookup failure 503; 6th upload/min and 4th payout/min 429, per user | All pass | 37 passed; full backend suite 45 passed (Python 3.9, pinned deps); ruff clean on changed files | Passed | Medium | FR-041, FR-042, NFR-001, NFR-011 | Claude | Roles follow the schema (auditor, approver, admin), not the issue text's 'reviewer' (Q-010) |
| QA-026 | 2026-12-05 | Synthetic data generator | Unit | `backend/tests/test_make_sample.py` (26 cases: determinism, fake identities, scenario-to-rule match, lookalikes, error rows, CLI) | All pass | 26 passed (pytest 8.3.5, Python 3.9); full backend suite 34 passed; ruff 0.11.8 clean on changed files | Passed | Low | DATA-005 | Claude | Pre-existing UP011 lint in `app/config.py` and `app/db/client.py` left for PRO-19 |
| QA-032 | 2026-12-06 | PRO-31 API contract | Documentation validation | Validate JSON examples, schema field names, and masked synthetic examples in `docs/api_contract.md` | All examples valid and privacy-safe | Eight JSON examples parsed; field names cross-checked against the migration and docs; bank accounts masked; no 10-digit account-like values | Verified | Low | FR-005, FR-022, FR-035, NFR-003, NFR-017 | Henry | |
| QA-031 | 2026-12-06 | Python 3.12 Ruff target | Ruff + unit | `ruff check .`; `ruff format --check .`; full backend `pytest` on Python 3.12 | Ruff clean; all tests pass | Ruff checks passed; 71 passed on Python 3.12.16; two third-party deprecation warnings | Verified | Low | NFR-020 | Henry | QA-030 is recorded on still-open PR #11 |
| QA-030 | 2026-12-06 | Python version and lint (PRO-19/PRO-12) | Ruff + unit | `ruff check .`, `ruff format --check .`, full backend `pytest` on Python 3.12 | Ruff clean; all tests pass | Ruff checks passed; 71 passed on Python 3.12.16; two third-party deprecation warnings | Verified | Low | NFR-020 | Henry | |
| QA-034 | 2026-12-06 | Frontend API client (P4) | Unit, build | `npm test` (vitest); lint; build; `tsc --noEmit` | Contract paths and query params; ApiError carries error_id and safe text; GETs retry on network/502–504 only; writes sent once; page size ≤ 500; flagged = not VERIFIED; DR-001/DR-002 labelled differently; accounts never shown unmasked | 80/80 tests pass (32 new); lint, build, type-check clean | Verified | – | FR-021, FR-022, NFR-003, NFR-008 | Claude | PRO-35. Shapes follow draft `docs/api_contract.md` (PR #13); no live backend yet (PRO-31) |
| QA-033 | 2026-12-06 | Deploy files (P7) | Unit, rehearsal | `pytest tests/test_deploy_files.py`; full backend `pytest`; run the Dockerfile CMD (`sh -c 'exec uvicorn … --port "${PORT}"'`) with `backend/.env.example` loaded, then the HEALTHCHECK command | Env examples list every setting/public var with placeholders and MOCK_SQUAD=true; image is 3.12-slim, non-root, copies no .env/tests, bakes in no secrets; app starts on $PORT | 14/14 new tests pass; 85 passed in full suite; `/` 200, healthcheck command OK, `/api/health` 503 degraded with mock Squad (placeholder DB, as expected). `docker build` not run: no Docker locally; rehearsal used Python 3.9, image uses 3.12 | Verified | – | NFR-018, NFR-020 | Claude | PRO-46. Run `docker build -t gotcha-api backend` once on a machine with Docker |
