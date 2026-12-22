# Changelog

All notable changes to this project and its documentation. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow phases until the first release: `0.<phase>.<n>`.

**How to update:**

- Add your change under **[Unreleased]** in the right group: Added, Changed, Deprecated, Removed, Fixed, Security, Docs.
- One line per change. Name the requirement or decision IDs, e.g. "Added payout preview endpoint (FR-030)."
- When a phase is done, rename [Unreleased] to the phase version with the date and start a new [Unreleased].
- Never edit past entries; add a correcting entry instead.

## [Unreleased]

### Added
- `DEPLOY.md`: first deploy checklist, database check step and post-deploy checks on a synthetic upload, review, payee list and network graph; `supabase/checks/verify_deploy.sql`, a read-only check that the migrations ran and the browser can reach no table or backend function (PRO-47; NFR-001, NFR-005, FR-043).
- Network page `/network/[uploadId]`: React Flow graph with one cluster per linked group (shared account or biometric ID in the middle, its records around it, coloured by classification), masked account labels, click a record to open its case; a group list with the same records and case links; toggle for groups with no flagged record (`?all=1`, Q-027); links from Uploads and Results; `/network` points to the uploads list. Adds `@xyflow/react` (PRO-41, FR-025, BR-008, NFR-003, QA-056).
- Case review on `/case/[id]`: the current decision with reviewer and time, buttons only for the changes the user's role allows, a required note (2,000 characters), the status the reviewer saw sent as `expected_status` with a reload prompt on 409, one send per click, and the history from the audit log; notes shown masked. New `GET /api/me` returns the user's roles and allowed review changes, so the browser never reads `user_roles` (PRO-40, FR-024, FR-042, FR-044, BR-003, NFR-003, DEC-027, QA-054).
- Payee-list export in the UI: a Payee list panel on Results (approved/blocked counts, reasons, unreviewed note, CSV download) and "Export these cases" on Cases with the current filters; downloads are sent once and never retried (PRO-44, FR-026, FR-044, NFR-003, QA-052).
- Upload page: payroll CSV and pay month form, browser checks for type and size, header-only template download, warnings and rejection problems shown by row and column (PRO-36, FR-001, FR-002, FR-003, DEC-026, QA-050).
- Network graph endpoint `GET /api/uploads/{id}/network`: records linked by a shared bank account or biometric ID, grouped with the detection rules' own keys, numbered components largest first (`limit` ≤ 200), groups with a flagged record by default and every shared group with `include_unflagged` (Q-027); masked account labels, no biometric values or names; pure `domain/network.py`; FR-025 set In Progress (UI in PRO-41) (PRO-39, FR-025, BR-008, NFR-003, DEC-030, QA-055).
- Review endpoint `PATCH /api/employees/{id}/review` (mandatory note, `expected_status` guard, role rules per Q-026, escalations resolved by approvers) and history `GET /api/employees/{id}/reviews` from the audit log; migration 0004 `review_employee()` writes the change and its audit row in one transaction; FR-024 set In Progress (UI in PRO-40) (PRO-38, FR-024, FR-044, NFR-003, DEC-027, QA-053).
- Payee-list export: `GET /api/uploads/{id}/payee-list.csv` (streamed, masked accounts, formula-safe, audited as `payee_list.exported`) and `GET /api/uploads/{id}/payee-list` counts; APPROVED = VERIFIED or reviewer-CLEARED, everything else BLOCKED with a reason; FR-026 set In Progress (UI in PRO-44) (PRO-54, FR-026, FR-044, NFR-003, DEC-029, DEC-030, QA-051).
- `supabase/migrations/0003_mvp_schema_alignment.sql`: `uploads.pay_period` (month start, backfilled from `created_at`) and `source_columns`; `employees.ministry` → `department`, `bank_code` nullable, GIN index on `rules`; `analysis_results.estimated_loss` → `estimated_annual_exposure {high_risk, review_required}`, `ministry_breakdown` → `department_breakdown`, new `rule_config`, `as_of`, `rules_skipped`; new locked-down `banks` table (empty; seeding step in DEPLOY.md). `backend/tests/test_migrations.py` applies every migration to a throwaway Postgres database with Supabase stand-ins and checks repository columns, constraints, `claim_upload`/`write_analysis_results` as `service_role`, browser-role lockdown, append-only `audit_log` and the 0001 upgrade path; CI's backend job now runs a Postgres 16 service (PRO-27, NFR-019, FR-013, FR-003, FR-035, DATA-009, DEC-024, DEC-026).
- API endpoints (PRO-31): `POST /api/uploads` (auditor; multipart `file` + `pay_period` `YYYY-MM-01`; size cap by Content-Length and while streaming, 413; rejected files 400 with `errors[{row, column, type, message}]` and `total_errors`, never cell values; 202 with accepted-row `warnings`, `quality` counts and `dropped_columns`; 5/min per user; audits `upload.created`; analysis queued in the background), `GET /api/uploads` (newest first, limit ≤ 100), `GET /api/uploads/{id}` (recovers an expired lease or a stranded queued job, FR-005), `GET /api/uploads/{id}/analysis` (409 until completed), `GET /api/uploads/{id}/employees` (classification, rule, review status, flagged filters; row or score sort; limit ≤ 500), `GET /api/employees/{id}`, `GET /api/banks` (active banks by name). Accounts masked in every response. `services/audit.py` writes masked, append-only rows for a fixed action list. Every error now carries `{detail, status_code, error_id}`, including 401/403/404/422/429; startup runs job recovery in a background thread (FR-001 to FR-005, FR-022, FR-035, FR-044, NFR-003, NFR-004, NFR-008, NFR-011, NFR-017).
- `backend/app/db/repository.py`: `Repository` protocol, upload/employee/summary types, validated `EmployeeQuery` (limit 1–500, filters by class, rule, review status, flagged; sort by row or score) and a thread-safe `InMemoryRepository` with the same claim rules as `claim_upload`. `backend/app/db/supabase_repository.py`: service-role implementation (chunked inserts with cleanup, paginated reads, RPC writes, upsert summary on `upload_id`). `backend/app/services/jobs.py`: `JobRunner` that claims with a lease, analyses with `as_of` = last day of the pay period, writes results in chunks of 500, retries up to `JOB_MAX_ATTEMPTS`, then fails with a generic message and `error_id`; `recover()` re-queues expired leases and runs leftover queued jobs. `supabase/migrations/0002_write_analysis_results.sql`: updates analysis columns only, so result writes never resend personal data (PRO-30, FR-004, FR-005, FR-022, NFR-004, NFR-007, NFR-008, DEC-006).
- `backend/app/domain/parsing.py`: pure payroll CSV parser. Streaming size cap (`read_within_limit`, 413), 50,000-row cap, UTF-8/BOM, header aliases (incl. `ministry` → `department`), unused columns dropped (DATA-010), DQ-01 to DQ-10, typed `EmployeeRow`s with no silent defaults, whole-file rejection listing row/column/code only (never values), unknown or inactive banks, zero salary and future employment dates as warnings, per-upload quality counts; rows convert to detection `PayrollRecord`s (PRO-29, FR-001 to FR-003, NFR-004, DATA-001 to DATA-004, DATA-009, DATA-010, DEC-019, DEC-026).
- `backend/app/domain/detection.py`: pure, deterministic detection for DR-001 to DR-005 with a validated `RuleConfig` (illustrative defaults; DR-004 alone reaches HIGH_RISK, DR-005 low weight, combo bonus over DR-001–DR-004), masked evidence, `rules_skipped` for absent columns, and a summary matching `docs/api_contract.md` (uncapped annual exposure by class, per-rule and per-department breakdowns, stored rule config). `scripts/demo_detection.py`: standard-library proof of concept on the seeded sample with precision/recall against the labels. README rewritten around the product, the POC and current status (PRO-23, FR-010 to FR-015, NFR-003, NFR-019, DEC-024, DEC-028).
- `DEPLOY.md`: step-by-step free-tier deployment on Supabase, Render (Docker) and Vercel; first-admin, grant and revoke SQL that writes `audit_log` rows; mock mode stays on; free-tier caveats; post-deploy checklist and troubleshooting. README gains prerequisites and frontend local setup. Drift tests in `test_deploy_files.py` (PRO-47, NFR-015, FR-043, BR-010).
- `backend/app/domain/masking.py`: `mask_account` (`******1234`; tail shown only for 8+ digits; empty, whitespace, separators, ints, idempotent; unknown types fully masked) and `mask_accounts_in_text` (8+ digit runs, UUIDs kept). Test helper `tests/privacy.py` (`find_unmasked_accounts`, `assert_no_unmasked_accounts`) scans strings, bytes, CSV, dicts, lists and Pydantic models for 10+ digit numbers and optional names, reporting masked forms only (PRO-24, NFR-003, DEC-011).
- CI frontend job now runs `npm test` (vitest unit and component tests) between lint and build; job name unchanged so required checks still match (NFR-014, PRO-45 follow-up).
- Frontend `/uploads`: uploads list with status badges, failure reason, "retrying" note when a job restarts, run time, Results/Cases links for completed uploads, URL paging (20 per page), and 5 s polling only while a job is queued or analysing and the tab is visible; `useApi` gains `keepPrevious` so refreshes keep the table on screen (FR-005, PRO-36).
- Frontend results and cases: `/results/[uploadId]` (summary cards with the QA-005 flagged-count guard, per-rule and per-ministry Recharts charts with screen-reader tables), `/cases/[uploadId]` (server-side filters for classification, rule, review status and sort in the URL; 50-row pages), `/case/[id]` (score, rule IDs, severity, evidence; accounts and evidence re-masked; biometric ID not shown); sidebar reads the URL inside Suspense for Next 16 runtime params; component tests with jsdom (FR-020–FR-023, NFR-003, NFR-010, PRO-37).
- Frontend API client: `lib/api-types.ts` (shapes from `docs/api_contract.md`), `lib/api.ts` (typed calls for uploads, analysis, employees, banks; `ApiError` with `error_id`; GET-only retries on network/502–504, writes never retried; employee page capped at 500), `lib/fraud.ts` (flagged = not VERIFIED, classification and review labels, DR-001..DR-018 names, naira formatting, account re-masking) (FR-021, FR-022, NFR-003, NFR-008, PRO-35).
- `backend/Dockerfile` (python:3.12-slim, non-root uid 10001, `PORT`-aware uvicorn, liveness healthcheck), `backend/.dockerignore`, `frontend/.env.example`, and `backend/tests/test_deploy_files.py` keeping both env examples complete and placeholder-only (NFR-018, NFR-020, DEC-021, PRO-46).

- Frontend sign-in: Supabase magic-link `/login`, `/auth/callback` code exchange with same-origin `next` only, `proxy.ts` route guard (fails closed when unconfigured), `backendFetch` sending the Bearer token and signing out on 401, sign-out button and cross-tab session watcher; vitest suite (FR-040, PRO-34).
- `frontend/`: Next.js 16.5 / React 19 / Tailwind 4 app with shadcn config and ui components, dark theme tokens (muted text raised to 7.6:1 contrast), app shell with sidebar nav (Upload, Uploads, Cases, Network, Payouts), header, skip link, `aria-current` and visible focus; placeholder pages; no Supabase calls (NFR-016, PRO-33).
- GitHub Actions CI (`.github/workflows/ci.yml`): backend pytest (slow tests skipped) and ruff on Python 3.12, gitleaks secret scan (CLI image), frontend lint and build once `frontend/` exists (NFR-014, NFR-018, PRO-45).
- `backend/app/deps.py`: JWKS token verification with HS256 fallback, `current_user` with a 60 s role cache, `require_role`, and per-user slowapi limits (uploads 5/min, payouts 3/min) with a JSON 429 handler (FR-041, FR-042, NFR-001, NFR-011, DEC-008, DEC-009, PRO-28).
- `scripts/make_sample.py`: deterministic synthetic payroll generator with a ground-truth labels file, seeded fraud, noisy ghosts and legitimate lookalikes; committed 100-row sample in `sample_data/`; 26 tests in `backend/tests/test_make_sample.py` (DATA-005, DEC-013, DEC-022, PRO-25).

### Changed
- Uploads list shows each upload's pay period, e.g. "Nov 2026" (PRO-36, DEC-026, QA-049).
- Frontend follows the #16 contract: `ministry` → `department` (chart, cases list, case detail), "Estimated loss" → separate high-risk and review annual exposure (DEC-024), results show `as_of` and skipped rules, `createUpload` sends `pay_period` (DEC-026), and unscored records show "Not scored" (PRO-37, FR-021, QA-048).
- `data_model.md` describes the schema after migrations 0001 to 0003: the `banks` table, `uploads.source_columns`, nullable `bank_code`, the `rules` GIN index, `rule_config`/`as_of`/`rules_skipped` (no longer Proposed), the exposure shape check and the `write_analysis_results` function (PRO-27, FR-003, FR-013, NFR-019, DEC-024, DEC-026).
- `api_contract.md` now describes the implemented API: pay-period rules, accepted columns, the 202 warnings body, the 400 rejected-file body, defaults and limits, the `flagged` filter, 409 before analysis, `as_of`/`rules_skipped`/`rule_config`, the full status-code list, and open points narrowed to Q-024, Q-025 and the endpoints still to build (PRO-31, FR-001, FR-002, FR-005, FR-022, NFR-017).
- Recorded founder answers for Q-001–Q-020 (Q-012 remains open), added DEC-023–DEC-027, aligned MVP scope and requirements, planning, architecture, data/API contracts, gap/risk, and test documentation, and regenerated `resource/BRD.pdf` (PRO-52).
- Restored DEC-003, DEC-004, DEC-010, DEC-011 and DEC-014 as superseded and recorded the founders' answers as new DEC-028 to DEC-031; kept the bank list endpoint in the MVP (FR-035); made `pay_period` required in every upload object (DEC-026); answered Q-021 as invite-only sign-in (DEC-032); NFR-014 now covers frontend tests (PRO-52).
- Review follow-ups on #16: FR-020 now says per-department in the CSV; FR-043 is In Progress in the BRD; `architecture.md` and `data_model.md` cite DEC-030 for full account numbers; `detection_rules.md` examples say departments (FR-020, FR-043, DEC-030).
- `BRD.pdf` now lives at `resource/BRD.pdf`; `scripts/build_brd_pdf.py` writes it there.
- Published the PRO-31 API request/response contract and its open points.
- Set backend Ruff target to Python 3.12 per DEC-021 and updated the stale CI comment (PRO-51).
- Fixed Ruff UP011 in backend settings and client; accepted DEC-021 (Python 3.12) and resolved Q-014 (PRO-19/PRO-12).

## [0.1.1] - 2026-12-02

### Docs
- Bootstrapped `docs/` from analysis of `reference/ghostbuster/`:
  - BRD.md and generated BRD.pdf;
  - requirements.csv (84 requirements: 13 BR, 40 FR, 20 NFR, 11 DATA);
  - implementation_plan.md (supersedes the approved plan file kept outside the repo);
  - decisions.md (DEC-001–DEC-022);
  - Gap_analysis.md (GAP-001–GAP-025);
  - QA_Log.md (QA-001–QA-025);
  - risk_register.md (RISK-001–RISK-017);
  - open_questions.md (Q-001–Q-020);
  - architecture.md, data_model.md, detection_rules.md (DR-001–DR-018), glossary.md, test_plan.md, progress.md, README.md.
- Added root `CLAUDE.md` with session rules for AI assistants.
- Added `scripts/build_brd_pdf.py` to regenerate `docs/BRD.pdf` from `docs/BRD.md`.

## [0.1.0] - 2026-12-02

### Added
- Repository skeleton, `.gitignore`, backend settings with safe defaults, FastAPI shell with request logging, error handler with `error_id` and `/api/health` (P1, PRO-5, commit c4f5637).
- `supabase/migrations/0001_init.sql`: all tables, RLS lockdown, append-only `audit_log`, `claim_upload()` (NFR-002, NFR-005).
- `scripts/check_jwt_mode.py` (DEC-008).

### Security
- CORS limited to `ALLOWED_ORIGINS`; `MOCK_SQUAD` defaults to true (NFR-001, NFR-006).
