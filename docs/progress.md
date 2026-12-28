# Progress

**Last updated:** 2026-12-28 by Claude (PRO-20 and PRO-5 closed; migration 0006 fixed function search path, QA-068)
**Last updated:** 2026-12-28 by Claude (PRO-20 support for the new Supabase API keys; bank list seed)
**Last updated:** 2026-12-27 by Claude (PRO-48 end-to-end check script, ready for the deployed stack)
**Last updated:** 2026-12-26 by Claude (PRO-32 API sweeps over every route; three log/echo leaks and NUL uploads fixed)
**Last updated:** 2026-12-28 by Claude (PRO-53 DEC-034 reason codes agreed by both founders)
**Last updated:** 2026-12-25 by Claude (PRO-56 Q-026 and Q-027 answered; DEC-034 agreed by Adebare)
**Last updated:** 2026-12-22 by Claude (PRO-47 first deploy checklist and database check)
**Last updated:** 2026-12-22 by Claude (PRO-41 network graph page)
**Last updated:** 2026-12-25 by Claude (PRO-40 reason-code picker on the review form, after #37)
**Last updated:** 2026-12-20 by Claude (PRO-40 case review UI and /api/me)
**Last updated:** 2026-12-20 by Claude (PRO-44 payee-list export UI)
**Last updated:** 2026-12-20 by Claude (PRO-36 upload form)
**Last updated:** 2026-12-20 by Claude (PRO-36 uploads list pay period)
**Last updated:** 2026-12-20 by Claude (PRO-37 frontend on the #16 contract)
**Last updated:** 2026-12-24 by Henry (PRO-53 review reason codes)
**Last updated:** 2026-12-21 by Claude (PRO-39 network graph endpoint)
**Last updated:** 2026-12-20 by Claude (PRO-38 review endpoint)
**Last updated:** 2026-12-20 by Claude (PRO-54 payee-list export endpoint)
**Last updated:** 2026-12-20 by Claude (api_contract.md and data_model.md match PRs #27 and #28)
**Last updated:** 2026-12-18 by Claude (PRO-27 migration 0003 schema alignment)
**Last updated:** 2026-12-18 by Claude (PRO-31 API endpoints and audit writer)
**Last updated:** 2026-12-18 by Claude (PRO-30 repository and job runner)
**Last updated:** 2026-12-18 by Claude (PRO-29 CSV parser)
**Last updated:** 2026-12-24 by Henry (PRO-26 detection test suite and benchmark)
**Last updated:** 2026-12-18 by Claude (PRO-23 detection module and POC)
**Last updated:** 2026-12-07 by Henry (PRO-52 review fixes: superseded decisions, FR-035, pay_period, Q-021)
**Last updated:** 2026-12-06 by Henry (PRO-52 founders' answers)
**Last updated:** 2026-12-07 by Claude (PRO-47 DEPLOY.md and README)
**Last updated:** 2026-12-07 by Claude (PRO-24 account masking)
**Last updated:** 2026-12-06 by Claude (PRO-35 API client)
**Last updated:** 2026-12-06 by Claude (CI runs frontend tests)
**Last updated:** 2026-12-06 by Claude (PRO-37 results and cases)
**Last updated:** 2026-12-06 by Claude (PRO-36 uploads list)
**Last updated:** 2026-12-06 by Claude (PRO-46 Dockerfile and env examples)
**Last updated:** 2026-12-05 by Claude (PRO-34 magic-link login)
**Last updated:** 2026-12-05 by Claude (PRO-33 Next.js scaffold)

**Last updated:** 2026-12-05 by Claude (PRO-45 CI workflow)
**Last updated:** 2026-12-05 by Claude (PRO-28 auth dependencies)
**Last updated:** 2026-12-06 by Henry (PRO-31 API response shapes)
**Last updated:** 2026-12-06 by Henry (PRO-51 Python 3.12 Ruff target)
**Last updated:** 2026-12-06 by Henry (PRO-19 / DEC-021)
**Overall status:** 🟡 P1 code committed, unverified; P2 next
**Current phase:** P1 sign-off (run tests, apply migration), then P2 Detection core

> Update this file at the end of every working session. Tick boxes, move the "Current focus" line, add blockers. Keep it short; history goes in `changelog.md`.

## Milestones

| Phase | Name | Linear | Status | Done on |
|---|---|---|---|---|
| P0 | Documentation bootstrap | – | ✅ Done | 2026-12-02 |
| P1 | Foundation: skeleton, schema, backend shell | PRO-5 | 🟡 Code committed (c4f5637), verification pending | |
| P2 | Detection core | PRO-6 | 🟡 Sample generator built (PRO-25); detection module next | |
| P3 | Ingestion, jobs and API | PRO-7 | ⬜ Not started | |
| P4 | Frontend core | PRO-8 | ⬜ Not started | |
| P5 | Reviews and network graph | PRO-9 | 🟡 In progress | |
| P6 | Payouts | PRO-10 | ⬜ Deferred from MVP (DEC-029) | |
| P7 | Deployment and CI | PRO-11 | ⬜ Not started | |
| P8 | Extended data and rules (Proposed) | – | ⬜ Proposed; starts after P7 (DEC-017) | |
| P9 | Pilot readiness (Proposed) | – | ⬜ Not approved (needs Q-008, Q-009) | |

Legend: ✅ done · 🟡 in progress · ⬜ not started · 🔴 blocked

## Current focus

- PRO-31: API response contract documented; examples validated.
- PRO-51: Ruff target is Python 3.12; lint and backend tests passed (PR #12 open).
- PRO-12: Done — Python 3.12 recorded as DEC-021; Q-014 resolved.
- PRO-19: In Review — Ruff UP011 fixed; lint and backend tests verified.
- Close P1: install dependencies, run `backend/tests` (QA-021), apply the migration to a Supabase project and check RLS and audit_log (QA-022), and run `scripts/check_jwt_mode.py`.
- Founder answers Q-001–Q-020 recorded in PRO-52; Q-012 remains open with key-rotation/history-scan action tracked in PRO-22. Q-021 remains open.
- P2: the sample generator is ready (`sample_data/payroll_100.csv`). Next come the detection module (PRO-23) and masking (PRO-24), both Tech lead. Work is split by owner in Linear project P-PRO-1.

## Blockers

| Blocker | Blocks | Owner |
|---|---|---|
| Step-1 tests not run; venv has no dependencies (Python 3.9) | P1 sign-off | Tech lead |
| No Supabase project confirmed for the migration | P1 sign-off (QA-022) | Tech lead |

## Checklist by phase

### P0 Documentation bootstrap
- [x] Analyse `reference/` (code, configs, schema, sample data profile)
- [x] BRD.md + BRD.pdf, requirements.csv, implementation_plan.md, decisions.md
- [x] Gap_analysis.md, QA_Log.md, risk_register.md, open_questions.md
- [x] architecture.md, data_model.md, detection_rules.md, glossary.md, test_plan.md
- [x] docs/README.md, root CLAUDE.md, changelog.md

### P1 Foundation (PRO-5)
- [x] Repo skeleton, `.gitignore`
- [x] `supabase/migrations/0001_init.sql` (all tables, RLS lockdown, append-only audit_log, claim_upload)
- [x] Settings with safe defaults; FastAPI shell; health check
- [x] `scripts/check_jwt_mode.py`
- [x] Decide Python version (Q-014 / DEC-021: Python 3.12)
- [x] Tests pass (QA-021; CI green on `main`, QA-067)
- [x] Migration applied and verified (QA-022; `gotcha-dev`, QA-066, QA-068)
- [x] JWT signing mode checked: ES256, `SUPABASE_JWT_SECRET` unset (QA-066)
- [ ] Migration 0006 (function search path) run on `gotcha-dev` before its PR merges (QA-068)

### P2 Detection core (PRO-6)
- [x] `domain/detection.py` with RuleConfig, DR-001–DR-005, rule IDs, as_of + `scripts/demo_detection.py` POC (PRO-23, QA-043; PR open)
- [x] `domain/masking.py` + privacy scan helper `tests/privacy.py` (PRO-24, QA-039; PR open)
- [x] `scripts/make_sample.py` + labels file (PRO-25, QA-026)
- [ ] Migration 0002 (rule_config, as_of)
- [ ] Test suite incl. boundaries, parity, determinism, benchmark
- [x] Migration 0003: `pay_period`, `source_columns`, `department`, nullable `bank_code`, `estimated_annual_exposure`, `department_breakdown`, `rule_config`, `as_of`, `rules_skipped`, `banks` table; migration tests on real Postgres in CI (PRO-27, QA-047; PR open, stacked on #27). Not yet applied to a Supabase project (PRO-20); `banks` ships empty (seed per DEPLOY.md 1.2); `data_model.md` to update after #16 merges

### P3 Ingestion, jobs and API (PRO-7)
- [x] `domain/parsing.py`: size/row caps, aliases, DQ-01–DQ-10, bank lookup (PRO-29, QA-044; PR open, stacked on #24)
- [x] Auth deps (JWKS/HS256), roles, rate limits (PRO-28, QA-028; PR open)
- [ ] Parser (size cap, bank mapping, row-number errors, NULLs)
- [ ] Repository, jobs with lease and recovery
- [x] `db/repository.py` (Protocol + in-memory), `db/supabase_repository.py`, `services/jobs.py` lease/retry/recovery, migration 0002 `write_analysis_results` (PRO-30, QA-045; PR open, stacked on #25). Supabase side needs the PRO-27 schema (department, pay_period, source_columns, summary columns, nullable bank_code) and is untested against a live project (PRO-20)
- [ ] Endpoints: uploads, analysis, employees, banks; audit writer
- [x] `api/uploads.py`, `api/analysis.py`, `api/employees.py`, `api/banks.py`, `services/audit.py`, one error envelope with `error_id`, startup and status-read job recovery (PRO-31, QA-046; PR open, stacked on #26). Follow-ups: rewrite `docs/api_contract.md` open points once #16 merges; frontend client to send `pay_period` and use `department`/exposure shapes (#17, #19); banks table and seed; answer Q-024, Q-025
- [x] API tests: cross-cutting sweeps over every route (role matrix, privacy, audit, malformed uploads) in `tests/test_api_sweeps.py` (PRO-32, QA-062; PR open, stacked on #38)

### P4 Frontend core (PRO-8)
- [ ] Scaffold, theme, login, route guard (scaffold + theme + shell done: PRO-33, QA-029; PR open. Login/guard: PRO-34, QA-032; PR open, live magic-link test waits on PRO-20)
- [ ] API client `lib/api.ts` and `lib/fraud.ts` (PRO-35, QA-034; PR open, follows draft contract in PR #13)
- [ ] Upload (correct template), uploads list, results, cases, case detail (results, cases list, case detail: PRO-37, QA-035, QA-048 on the #16 contract; PR open. Upload form and uploads list: PRO-36, QA-037, QA-049, QA-050, PR open)
- [ ] Masked CSV export; lint + build pass (now the payee-list export: backend PRO-54, QA-051, PR open; download UI PRO-44, QA-052, PR open)

### P5 Reviews and network graph (PRO-9)
- [ ] Review endpoint + UI + history (endpoint and history: PRO-38, QA-053, PR open; UI and `GET /api/me`: PRO-40, QA-054, PR open; roles confirmed by Q-026 on 2026-12-25)
- [ ] Graph endpoint + React Flow on real data (endpoint: PRO-39, QA-055, PR open; page: PRO-41, QA-056, PR open; browser check after PRO-20)
- [ ] Graph endpoint + React Flow on real data
- [ ] Review endpoint + UI + history (endpoint and history: PRO-38, QA-053, PR open; UI: PRO-40)
- [ ] Graph endpoint + React Flow on real data (endpoint: PRO-39, QA-055, PR open; page: PRO-41)

### P6 Payouts (PRO-10)
- [ ] Deferred from MVP; only revisit for a future sandbox-only phase (DEC-029)

### P7 Deployment and CI (PRO-11)
- [ ] Dockerfile, env examples (PRO-46, QA-033; PR open; image build not yet run, no local Docker)
- [ ] GitHub Actions (pytest, ruff, secret scan, lint, build): workflow written (PRO-45, QA-027); needs green run and required-check setting
- [ ] DEPLOY.md, README; E2E on deployed stack: guide and README written (PRO-47, QA-038; PR open); actual deployment needs the team's Supabase, Render and Vercel accounts, E2E waits on P3–P5. First deploy checklist, post-deploy feature checks and read-only `supabase/checks/verify_deploy.sql` (migrations 0001–0004 ran, browser lockdown, append-only audit log, banks filled, first admin) added (PRO-47, QA-057; PR open, stacked on #34). End-to-end check script `scripts/e2e_check.py` (test plan §6 steps 1, 2, 4–8 through the API; prints the manual steps and audit SQL) written and tested against the app in memory and a local server (PRO-48, QA-063; PR open, stacked on #39); the run on the deployed stack waits on PRO-20 and the deploy

## Next steps

1. Close P1 (QA-021, QA-022).
2. Complete the PRO-22 hackathon-key rotation/history-scan actions; Q-012 remains open.
3. Start P2 (PRO-6).
