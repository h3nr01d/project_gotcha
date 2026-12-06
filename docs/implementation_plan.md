# Implementation plan

This file is the in-repo home of the rebuild plan the founders approved on 2026-12-02. That plan was first kept outside the repository, in the Claude Code plans folder; this file now supersedes it (DEC-015).

Phases P1–P7 equal build steps 1–7 and Linear issues PRO-5 to PRO-11. P8 and P9 are **Proposed**.

Rule of work: one phase per working session. Before each one, read `progress.md`. After it, update `progress.md`, `changelog.md`, `requirements.csv` statuses and the Linear issue.

## 1. Architecture overview

```
Browser (Next.js 16)  --bearer token-->  FastAPI backend  --service role-->  Supabase Postgres
      |                                     |   |                              (RLS on, no browser grants)
      +-- Supabase Auth (sign-in only)      |   +--> Squad API (payouts; mock by default)
                                            +--> job runner (BackgroundTasks behind an interface)
```

- **Frontend:** UI only. It holds a Supabase session for sign-in and calls the backend API with the access token. It never queries tables (DEC-007).
- **Backend:** does all reads and writes, authorisation, detection, jobs and payouts.
- **Detection** (`app/domain/`): pure functions with no I/O, unit-tested in isolation.
- **Postgres:** the source of truth for jobs (leases), results, reviews, payouts and the audit log.

Diagrams are in `architecture.md`.

## 2. Tech stack

| Layer | Choice | Kept / changed vs reference | Why |
|---|---|---|---|
| Backend framework | FastAPI | Kept (`reference/ghostbuster/backend/app/main.py`) | Typed, fast to build, OpenAPI docs |
| Python | 3.12 (Accepted, DEC-021) | Changed: reference 3.11.9; step-1 venv 3.9 (EOL) | Supported runtime |
| Data processing | pandas, networkx | Kept, pins fixed (`pandas==2.03` was invalid) | Vectorised rules, graph components |
| Database / auth | Supabase (Postgres + Auth) | Kept; now service-role backend only, RLS locked | Free tier, Postgres, managed auth |
| Token verification | PyJWT with JWKS (HS256 fallback) | New | Supabase asymmetric keys (DEC-008) |
| HTTP client | httpx | Kept (was missing from requirements) | Async Squad calls |
| Rate limiting | slowapi | New | NFR-011 |
| Payments | Squad payout API | Kept; mock default true | DEC-004 |
| Frontend | Next.js 16 App Router, React 19, Tailwind 4, shadcn/ui | Kept (`frontend/package.json`) | Existing components and theme |
| Charts / graph | Recharts, @xyflow/react | Kept | Existing visuals, now fed real data |
| Tests | pytest, ruff; eslint, tsc | New (reference had none) | NFR-014 |
| CI | GitHub Actions | New | NFR-014 |
| Hosting | Vercel/Netlify, Render or Cloud Run, Supabase free | Clarified (reference had Render + Railway) | DEC-014, Q-013 |

## 3. Module breakdown

```
backend/app/
  main.py, config.py, deps.py        settings, CORS, auth + role dependencies, rate limiter
  api/uploads.py                     POST/GET uploads, status + lazy recovery
  api/analysis.py                    summary, graph
  api/employees.py                   list (server-side filters), detail
  api/reviews.py                     PATCH review
  api/payouts.py                     preview, execute, refresh
  api/banks.py, api/webhooks.py      bank list, Squad webhook
  domain/detection.py                RuleConfig, rules, scoring, summary  (pure)
  domain/network.py                  graph + components                   (pure)
  domain/masking.py                  account masking                      (pure)
  domain/parsing.py                  CSV validation and normalisation     (pure)
  services/jobs.py                   enqueue / run_analysis / recover
  services/squad.py                  Squad client + mock
  services/audit.py                  audit_log writer
  db/repository.py                   Repository protocol + Supabase implementation
  schemas.py                         Pydantic request/response models
backend/tests/                       pytest; in-memory repository fake
frontend/src/
  lib/api.ts, fraud.ts, format.ts, csv.ts, errors.ts, supabase.ts
  components/ui/*, charts/*, network-graph.tsx, sidebar.tsx, layout-shell.tsx, skeletons.tsx
  app/login, upload, uploads, results/[uploadId], cases/[uploadId], case/[id], payouts/[uploadId]
supabase/migrations/                 0001_init.sql (P1), later migrations per phase
scripts/                             check_jwt_mode.py (P1), make_sample.py (P2)
```

## 4. Data model outline

Implemented in `supabase/migrations/0001_init.sql` (P1). Details are in `data_model.md`.

| Table | Purpose |
|---|---|
| `uploads` | Payroll file + analysis job (status, attempts, lease) |
| `employees` | One row per CSV row; scores, rules, review fields |
| `analysis_results` | One summary per upload (unique) |
| `payout_previews` | Expiring, hashed payout previews |
| `payouts` | One per (upload, employee); idempotent references |
| `user_roles` | auditor / approver / admin |
| `audit_log` | Append-only action log |

Planned additions:

- **P2:** `analysis_results.rule_config` and `as_of` (NFR-019).
- **P8:** `uploads.payroll_period`, `hr_records`, `attendance_records`, `salary_scales`.

## 5. Phases

Each phase lists tasks, dependencies and acceptance criteria. A phase is done when all its acceptance criteria pass and the Definition of Done (`QA_Log.md`) holds.

### P0 Documentation bootstrap (done 2026-12-02)

- **Tasks:** analyse `reference/`; create `docs/` (BRD, requirements, plan, logs) and root `CLAUDE.md`.
- **Acceptance:** all files in `docs/README.md` exist and cross-references resolve; `resource/BRD.pdf` matches `BRD.md`.

### P1 Foundation: repo skeleton, schema, backend shell (build step 1, PRO-5)

- **Tasks:**
  - Repo skeleton and `.gitignore`.
  - Migration with all tables, RLS lockdown, append-only audit log and `claim_upload()`.
  - Settings with safe defaults.
  - FastAPI shell (logging, error handler with `error_id`, health).
  - `scripts/check_jwt_mode.py`.
- **Depends on:** nothing.
- **Acceptance:**
  - `pytest` passes (`test_app.py`, `test_config.py`).
  - The migration applies to a Supabase project.
  - The anon key cannot read any table.
  - UPDATE on `audit_log` fails.
  - `/api/health` returns 503 when the DB is unreachable.
  - The JWT mode of the project is checked and recorded.
- **Status:** code committed (c4f5637). Tests and migration not yet run (QA-021, QA-022).
- **Requirements:** NFR-002, NFR-004, NFR-005, NFR-006, NFR-017, NFR-018.

### P2 Detection core (build step 2, PRO-6)

- **Tasks:**
  - `domain/detection.py`: RuleConfig, DR-001–DR-005 vectorised, rule IDs on flags, `rules[]`, `as_of`, classification counts, per-rule and per-ministry breakdown, estimated loss.
  - `domain/masking.py`.
  - `scripts/make_sample.py`: fake names, reserved-range accounts, seed, plus `labels.csv` (DEC-022).
  - pytest suite.
  - Migration 0002: `analysis_results.rule_config`, `as_of`.
- **Depends on:** P1.
- **Acceptance:**
  - Each rule has boundary tests (detection_rules.md §2).
  - Score and classification boundaries pass at 24, 25, 49, 50 and the cap.
  - On a fixed sample and as_of, per-rule and per-class counts equal those of the reference algorithm.
  - 50,000 rows score in < 10 s.
  - No unmasked account in any flag evidence.
  - Precision and recall per rule printed by the benchmark test.
- **Requirements:** FR-010–FR-015, NFR-003, NFR-019, DATA-005, BR-012.

### P3 Ingestion, jobs and API (build step 3, PRO-7)

- **Tasks:**
  - `deps.py` (JWKS/HS256 verification, `require_role`, slowapi).
  - Parser with streaming size cap, row cap, bank mapping, row-number errors, NULLs not defaults.
  - Repository with server-side list.
  - Jobs: enqueue, claim, chunked writes, upsert summary, recovery on startup and poll.
  - Endpoints: uploads, analysis summary, employees, banks.
  - Audit writer.
- **Depends on:** P2.
- **Acceptance:**
  - Upload of 10 MB + 1 byte returns 413; 50,001 rows returns 400.
  - Unknown bank returns 400 with row numbers.
  - Running `run_analysis` twice gives identical state.
  - An expired lease is re-queued, then the upload fails after the maximum attempts.
  - Unauthenticated calls return 401; a wrong role returns 403.
  - Rate limit returns 429.
  - `upload.created` is audited.
  - Unknown upload id returns 404.
- **Requirements:** FR-001–FR-005, FR-022, FR-035, FR-041, FR-042, FR-044, NFR-001, NFR-007–NFR-009, NFR-011, DATA-001–DATA-004, DATA-009, DATA-010.

### P4 Frontend core (build step 4, PRO-8)

- **Tasks:**
  - Scaffold Next.js 16 and shadcn. Read `node_modules/next/dist/docs/` first (RISK-012).
  - Port the theme tokens and layout components.
  - Supabase magic-link login and route guard.
  - `lib/api.ts` with the bearer token; `lib/fraud.ts` with rule labels and colours.
  - Pages: upload (status polling, validation errors, correct template), uploads list, results (split components, server-paginated table), cases, case detail.
  - Masked CSV export.
- **Depends on:** P3.
- **Acceptance:**
  - Sign in, upload the sample, see results; the flagged count is identical on results and cases.
  - The sample download is accepted by the parser.
  - No full account number in the UI or the network tab.
  - `npm run lint && npm run build` pass.
- **Requirements:** FR-006, FR-020, FR-021, FR-023, FR-026, FR-040, NFR-010, NFR-016.

### P5 Reviews and network graph (build step 5, PRO-9)

- **Tasks:**
  - `PATCH /api/employees/{id}/review` with audit.
  - Case actions call it and show the persisted state, reviewer and time.
  - Review history from the audit log.
  - Graph endpoint with component ids; React Flow fed from it; click opens the case.
- **Depends on:** P4.
- **Acceptance:**
  - A review survives reload and restart.
  - An audit row holds before and after values.
  - The graph shows the sample's real shared-account groups.
  - No hardcoded people remain.
- **Requirements:** FR-024, FR-025, BR-003, BR-008.

### P6 Payouts (build step 6, PRO-10)

- **Tasks:**
  - Preview: eligibility, 15-minute expiry, hash.
  - Execute with every guard: preview validity, maker-checker, cap, mode.
  - Pending rows before the Squad call; deterministic references.
  - Refresh and requery, also at startup.
  - Webhook with signature check.
  - Squad client ported, with redaction and a `hashlib` mock.
  - Payout UI: preview dialog with countdown and mode badge; transactions table.
- **Depends on:** P5. Q-004 must be answered first: if the answer is "no payouts", replace this phase with an approved-payee export.
- **Acceptance:**
  - Expired, consumed and tampered previews are rejected.
  - Uploader or clearing reviewer gets 403.
  - Over the cap is rejected.
  - Executing twice pays nobody new.
  - A bad webhook signature returns 401.
  - A fresh install runs in mock mode.
- **Requirements:** FR-030–FR-034, BR-004, NFR-006.

### P7 Deployment and CI (build step 7, PRO-11)

- **Tasks:**
  - Backend Dockerfile; frontend and backend `.env.example`.
  - GitHub Actions: pytest, ruff, secret scan, frontend lint and build.
  - `DEPLOY.md`: free-tier hosts, first admin SQL, switching off mock, free-tier caveats.
  - README local setup.
- **Depends on:** P6.
- **Acceptance:**
  - CI is green on a PR.
  - A person deploys from DEPLOY.md alone.
  - The end-to-end script (`test_plan.md` §6) passes on the deployed stack.
- **Requirements:** FR-043, NFR-014, NFR-015, NFR-018, NFR-020, BR-010.

### P8 Extended data and detection rules (Proposed)

- **Tasks:**
  - Migration: `payroll_period`, `hr_records`, `attendance_records`, `salary_scales`.
  - HR and attendance upload flows, reusing the parser and jobs.
  - Rules DR-006–DR-018, each skipped and reported when its data is missing.
  - Squad account-name check (DR-017).
  - Period comparison.
  - Update the synthetic generator to seed each new scenario.
- **Depends on:** P7; Q-003 answered; DEC-017 accepted.
- **Acceptance:**
  - Each new rule has positive, negative and edge tests.
  - Skipped rules are listed in the summary.
  - Benchmark precision and recall are reported per rule.
- **Requirements:** BR-011, FR-050–FR-054, DATA-006–DATA-008, DATA-011.

### P9 Pilot readiness (Proposed)

- **Tasks:**
  - Per-upload audit report (PDF/CSV).
  - Detection-quality metrics.
  - Rule config admin UI (if Q-007 says so).
  - Audit log viewer; notifications.
  - Retention job.
  - NDPA documents: privacy notice, DPIA, processing agreement.
  - Weight recalibration (new DEC).
- **Depends on:** P7 (P8 optional); Q-008 and Q-009 answered.
- **Acceptance:**
  - The report reconciles to the tables.
  - The metrics page matches review counts.
  - The retention job is tested.
  - Legal documents are signed off before any real data is processed.
- **Requirements:** BR-009, BR-013, FR-045, FR-060–FR-063, NFR-012, NFR-013.

## 6. Dependencies between phases

```
P0 ─ P1 ─ P2 ─ P3 ─ P4 ─ P5 ─ P6 ─ P7 ─┬─ P8
                                        └─ P9 (real data only after NFR-012)
External gates: Q-014 before P1 sign-off; Q-006 before weight changes; Q-004 before P6;
                Q-003 before P8; Q-008/Q-009 before P9 and any real data.
```

## 7. Testing approach

Strategy and Definition of Done are in `QA_Log.md`; scope, test data and the end-to-end script are in `test_plan.md`.

- **Pure domain code:** unit tests with fixed data.
- **API:** tests against an in-memory repository fake, so no network is needed.
- **Database behaviour:** RLS, triggers and claims are checked against a real Supabase or Postgres instance when migrations change.

## 8. Migration and reuse strategy from `reference/`

`reference/` is read-only and git-ignored. Copy code deliberately, never whole folders. Never copy data rows or identifiers.

| Reference asset | Action | Target |
|---|---|---|
| `backend/app/main.py` (logging middleware, error handler, health) | Ported in P1 with PD-safe logging | `backend/app/main.py` |
| `backend/app/config.py` | Rewritten (safe defaults, comma-separated origins) | `backend/app/config.py` |
| `services/fraud_detector.py` | Logic ported and vectorised; constants into RuleConfig; rule IDs; as_of | `domain/detection.py` (P2) |
| `services/network_builder.py` | Ported; add component ids; use masked data | `domain/network.py` (P5) |
| `utils/csv_parser.py` | Column check, row cap and NaN clean-up reused; defaults removed; size cap, bank mapping and row-number errors added | `domain/parsing.py` (P3) |
| `services/database_service.py` (`_select_all` pagination) | Ported into the repository | `db/repository.py` (P3) |
| `services/squad_service.py` | Ported nearly as-is (timeouts, 424 → requery); redact logs; `hashlib` mock | `services/squad.py` (P6) |
| `routers/squad.py` bank list | Moved to a versioned bank table | DATA-009 (P3) |
| `models/schemas.py` | Shapes reused where compatible (RedFlag gains `rule`) | `schemas.py` |
| `services/analysis_service.py`, `services/analysis_store.py`, `backend/mkdir`, `test_fraud_detection.py`, `synthetic_payroll.csv.xls` | Discarded | – |
| `frontend/src/app/globals.css` (`--color-gb-*` tokens), `components/layout-shell.tsx`, `sidebar.tsx` (branding removed), `skeletons.tsx`, `components/ui/*` | Copied in P4 | `frontend/src/...` |
| `frontend/src/lib/api.ts` (`request`, `ApiError`), `lib/errors.ts`, `lib/csv.ts` | Ported; add auth header and masking | `frontend/src/lib/` |
| `frontend/src/app/upload/page.tsx` polling | Ported against the new status endpoint; template fixed | P4 |
| `frontend/src/app/results/page.tsx` | Split into components; server-paginated | P4 |
| `frontend/src/components/FraudNetworkGraph.tsx` | Styling kept; data replaced | P5 |
| Sample CSVs | Not copied; regenerated (DEC-013) | `scripts/make_sample.py` |
| HANDOFF.md credentials, `.env.production` URL | Not copied (RISK-014) | – |
