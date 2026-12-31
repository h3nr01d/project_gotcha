# Progress

**Last updated:** 2026-12-31 by Claude (PRO-20 migration 0007 table rights for the backend, QA-070; DEC-033 detection approach recorded; UI polish across every page, QA-069; PRO-20 migration 0006 fixed function search path, QA-068; PRO-57 tidy-up after the merge queue: PRs #17, #19 and #23 to #43 merged; Supabase project set up)
**Overall status:** 🟡 MVP code complete and merged (P2 to P5); Supabase project set up; backend and frontend deploy next
**Current phase:** P7 Deployment: Render and Vercel, then the end-to-end run (PRO-48)

> Update this file at the end of every working session. Tick boxes, move the "Current focus" line, add blockers. Keep it short; history goes in `changelog.md`.

## Milestones

| Phase | Name | Linear | Status | Done on |
|---|---|---|---|---|
| P0 | Documentation bootstrap | – | ✅ Done | 2026-12-02 |
| P1 | Foundation: skeleton, schema, backend shell | PRO-5 | ✅ Done: migrations 0001 to 0005 applied to `gotcha-dev` and checked (QA-066) | 2026-12-28 |
| P2 | Detection core | PRO-6 | ✅ Done | 2026-12-28 |
| P3 | Ingestion, jobs and API | PRO-7 | ✅ Done | 2026-12-28 |
| P4 | Frontend core | PRO-8 | ✅ Done | 2026-12-28 |
| P5 | Reviews and network graph | PRO-9 | ✅ Done | 2026-12-28 |
| P6 | Payouts | PRO-10 | ⬜ Deferred from MVP (DEC-029) | |
| P7 | Deployment and CI | PRO-11 | 🟡 CI, Dockerfile, DEPLOY.md and the end-to-end script merged; Supabase set up (PRO-20); Render and Vercel next | |
| P8 | Extended data and rules (Proposed) | – | ⬜ Proposed; starts after P7 (DEC-017) | |
| P9 | Pilot readiness (Proposed) | – | ⬜ Not approved (needs Q-008, Q-009) | |

Legend: ✅ done · 🟡 in progress · ⬜ not started · 🔴 blocked

## Current focus

- PRO-55: the merge queue is merged (2026-12-28); full suites pass on `main` (QA-067). DEC-034 reason codes accepted (#41).
- PRO-20 (Henry): Supabase project `gotcha-dev` set up on 2026-12-28 (#43): migrations 0001 to 0005, 32 banks, first admin, `verify_deploy.sql` all true, ES256 signing keys (QA-064 to QA-066). Still to confirm: Auth settings and redirect URL (DEPLOY.md 1.3), Adebare invited to the organisation, bank codes (Q-028). `verify_deploy.sql` does not yet check migration 0005.
- PRO-22 (Adebare): check the hackathon Supabase project and rotate or delete its keys; Q-012 stays open until then.
- Next: Render and Vercel (DEPLOY.md §2 and §3), then `scripts/e2e_check.py` against the deployed API and the manual steps it prints (PRO-48), including the restart check (test plan §6.3).
- PRO-57: docs tidied after the merge; requirement and gap statuses now match what is merged and tested.
- Open: Q-024.
- Small follow-ups found in the status check: state the exposure formula on the Results page (BR-005, GAP-025); make CI a required check on `main`, since the ruleset is disabled (NFR-014); a test that the upload template matches the parser's columns (GAP-013); settle NFR-012 (NDPA basics) before any real payroll data.

## Blockers

| Blocker | Blocks | Owner |
|---|---|---|
| Backend and frontend not yet deployed | PRO-48 live run | Founders (DEPLOY.md §2 and §3) |
| Hackathon keys not yet checked or rotated | Q-012 | Adebare (PRO-22) |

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
- [x] Tests pass (QA-021; green in CI on every PR, QA-067 on merged `main`)
- [x] Migration applied and verified (QA-022; migrations 0001 to 0005 on `gotcha-dev`, QA-066, QA-068)
- [x] JWT signing mode checked: asymmetric ES256, so `SUPABASE_JWT_SECRET` stays unset (QA-066)
- [ ] Migration 0006 (function search path) run on `gotcha-dev`, then `verify_deploy.sql` all 12 rows true (QA-068, QA-070)
- [x] Migration 0007 (table rights for the backend): the same grants were run by hand on the Supabase project on 2026-12-31 (QA-070)

### P2 Detection core (PRO-6)
- [x] `domain/detection.py` with RuleConfig, DR-001–DR-005, rule IDs, as_of + `scripts/demo_detection.py` POC (PRO-23, QA-043; merged)
- [x] `domain/masking.py` + privacy scan helper `tests/privacy.py` (PRO-24, QA-039; merged)
- [x] `scripts/make_sample.py` + labels file (PRO-25, QA-026)
- [x] `rule_config` and `as_of` columns (in migration 0003, PRO-27)
- [x] Test suite incl. boundaries, determinism, benchmark (PRO-26, QA-058; merged; parity dropped per DEC-028)
- [x] Migration 0003: `pay_period`, `source_columns`, `department`, nullable `bank_code`, `estimated_annual_exposure`, `department_breakdown`, `rule_config`, `as_of`, `rules_skipped`, `banks` table; migration tests on real Postgres in CI (PRO-27, QA-047; merged). Not yet applied to a Supabase project (PRO-20); `banks` ships empty (seed per DEPLOY.md 1.2)

### P3 Ingestion, jobs and API (PRO-7)
- [x] `domain/parsing.py`: size/row caps, aliases, DQ-01–DQ-10, bank lookup (PRO-29, QA-044; merged)
- [x] Auth deps (JWKS/HS256), roles, rate limits (PRO-28, QA-028; merged)
- [x] `db/repository.py` (Protocol + in-memory), `db/supabase_repository.py`, `services/jobs.py` lease/retry/recovery, migration 0002 `write_analysis_results` (PRO-30, QA-045; merged). The Supabase repository is tested against Postgres in CI, not yet against a live project (PRO-20)
- [x] `api/uploads.py`, `api/analysis.py`, `api/employees.py`, `api/banks.py`, `services/audit.py`, one error envelope with `error_id`, startup and status-read job recovery (PRO-31, QA-046; merged). Still open: Q-024; `banks` is seeded at deploy (DEPLOY.md 1.2)
- [x] API tests: cross-cutting sweeps over every route (role matrix, privacy, audit, malformed uploads) in `tests/test_api_sweeps.py` (PRO-32, QA-062; merged)

### P4 Frontend core (PRO-8)
- [x] Scaffold, theme, login, route guard (PRO-33, QA-029; PRO-34, QA-032; merged; live magic-link test waits on PRO-20)
- [x] API client `lib/api.ts` and `lib/fraud.ts` (PRO-35, QA-034; merged)
- [x] Upload (correct template), uploads list, results, cases, case detail (PRO-37, QA-035, QA-048; PRO-36, QA-037, QA-049, QA-050; merged)
- [x] Masked CSV export; lint + build pass (the payee-list export: backend PRO-54, QA-051; UI PRO-44, QA-052; merged)
- [x] UI polish across every page: phone layout, consistent buttons and fields, upload picker for Cases and Network (QA-069; merged)

### P5 Reviews and network graph (PRO-9)
- [x] Review endpoint + UI + history (PRO-38, QA-053; UI and `GET /api/me`: PRO-40, QA-054; reason codes PRO-53, QA-059, DEC-034; merged; roles confirmed by Q-026)
- [x] Graph endpoint + React Flow on real data (PRO-39, QA-055; PRO-41, QA-056; merged; browser check after PRO-20)

### P6 Payouts (PRO-10)
- [ ] Deferred from MVP; only revisit for a future sandbox-only phase (DEC-029)

### P7 Deployment and CI (PRO-11)
- [x] Dockerfile, env examples (PRO-46, QA-033; merged; image build first runs on Render)
- [ ] GitHub Actions (pytest, ruff, secret scan, lint, build): green on every PR and on `main` (PRO-45, QA-027, QA-067); still to set as a required check (the `main` ruleset is disabled)
- [ ] DEPLOY.md, README; E2E on deployed stack: guide and README written (PRO-47, QA-038; merged); actual deployment needs the team's Supabase, Render and Vercel accounts, E2E waits on P3–P5. First deploy checklist, post-deploy feature checks and read-only `supabase/checks/verify_deploy.sql` (migrations 0001–0004 ran, browser lockdown, append-only audit log, banks filled, first admin) added (PRO-47, QA-057; merged). End-to-end check script `scripts/e2e_check.py` (test plan §6 steps 1, 2, 4–8 through the API; prints the manual steps and audit SQL) written and tested against the app in memory and a local server (PRO-48, QA-063; merged); the run on the deployed stack waits on PRO-20 and the deploy

## Next steps

1. Deploy the backend to Render and the frontend to Vercel (DEPLOY.md §2 and §3).
2. PRO-22: hackathon keys (Adebare).
3. PRO-48: run `scripts/e2e_check.py` on the deployed stack and log the result.
