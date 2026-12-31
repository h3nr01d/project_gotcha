# Decision log

Architecture-decision-record (ADR) style. One entry per decision; never delete an entry. To reverse a decision, add a new one and set the old one's status to `Superseded by DEC-xxx`.

**Statuses:**

- `Accepted`: agreed by the founders. All decisions in the approved rebuild plan (2026-12-02) are Accepted.
- `Proposed`: recommended, awaiting a founder decision.
- `Superseded`: replaced by a later decision.
- `Rejected`: considered and turned down.

**Index**

| ID | Title | Status | Date |
|---|---|---|---|
| DEC-001 | Keep the reference stack (FastAPI, Supabase, Next.js 16) | Accepted | 2026-12-02 |
| DEC-002 | Rule-based, explainable detection instead of ML | Accepted | 2026-12-02 |
| DEC-003 | Keep reference weights and thresholds for parity, in a RuleConfig | Superseded by DEC-028 | 2026-12-07 |
| DEC-004 | Squad as payment rail, mock mode by default | Superseded by DEC-029 | 2026-12-07 |
| DEC-005 | CSV upload as the ingestion channel for the MVP | Accepted | 2026-12-02 |
| DEC-006 | Database-backed analysis jobs with leases | Accepted | 2026-12-02 |
| DEC-007 | Backend-only data access; RLS on with no browser grants | Accepted | 2026-12-02 |
| DEC-008 | JWT verification via JWKS, HS256 fallback | Accepted | 2026-12-02 |
| DEC-009 | Roles in a table, looked up per request | Accepted | 2026-12-02 |
| DEC-010 | Maker-checker payouts with expiring previews and a cap | Superseded by DEC-029 | 2026-12-07 |
| DEC-011 | Mask bank account numbers everywhere | Superseded by DEC-030 | 2026-12-07 |
| DEC-012 | Append-only audit log enforced in the database | Accepted | 2026-12-02 |
| DEC-013 | Synthetic-only sample data from a generator script | Accepted | 2026-12-02 |
| DEC-014 | Free-tier deployment for the pilot | Superseded by DEC-031 | 2026-12-07 |
| DEC-015 | `docs/` is the project's source of truth; BRD.md generates BRD.pdf | Accepted | 2026-12-02 |
| DEC-016 | Single tenant per deployment for the MVP | Accepted | 2026-12-06 |
| DEC-017 | Extended detection through new data sources in P8 | Accepted | 2026-12-06 |
| DEC-018 | DR-005 carries a low configurable weight | Accepted | 2026-12-06 |
| DEC-019 | No silent defaults for missing or invalid values | Proposed | 2026-12-02 |
| DEC-020 | Gotcha working name; neutral branding | Accepted | 2026-12-06 |
| DEC-021 | Move the backend to Python 3.12 | Accepted | 2026-12-06 |
| DEC-022 | Ground-truth labels for synthetic data, kept outside the upload file | Proposed | 2026-12-02 |
| DEC-023 | Nigerian public-sector pitch; employer-agnostic product | Accepted | 2026-12-06 |
| DEC-024 | Report uncapped estimated annual exposure by risk class | Accepted | 2026-12-06 |
| DEC-025 | Interim personal-data processing and retention gate | Accepted | 2026-12-06 |
| DEC-026 | Minimum payroll fields, pay period and bank reference data | Accepted | 2026-12-06 |
| DEC-027 | Escalation routing and in-app-only MVP status | Accepted | 2026-12-06 |
| DEC-028 | Configurable scoring; strong single signals may reach HIGH_RISK | Accepted | 2026-12-07 |
| DEC-029 | No money movement in the MVP; payouts sandbox-only if they return | Accepted | 2026-12-07 |
| DEC-030 | Full account numbers used only inside backend processing | Accepted | 2026-12-07 |
| DEC-031 | Render as the backend host | Accepted | 2026-12-07 |
| DEC-032 | Invite-only sign-in | Accepted | 2026-12-07 |
| DEC-033 | Rules decide; ML only later, as a review-ranking aid, once entry criteria are met | Accepted | 2026-12-14 |
| DEC-034 | Fixed reason codes for review decisions | Accepted | 2026-12-28 |

---

### DEC-001 Keep the reference stack (FastAPI, Supabase, Next.js 16)

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the reference uses FastAPI and pandas (`reference/ghostbuster/backend/`) with Supabase Postgres. Its frontend uses Next.js 16.2.6, React 19, Tailwind 4, shadcn/ui, Recharts and @xyflow/react (`reference/ghostbuster/frontend/package.json`). The README wrongly says Next.js 14.
- **Options:**
  1. Keep the stack.
  2. Django plus server-rendered pages.
  3. A full TypeScript stack (Next.js API routes plus Prisma).
- **Decision:** option 1. pandas suits the vectorised rules, Supabase gives Postgres and auth on a free tier, and the UI components can be reused.
- **Consequences:**
  - Two languages to maintain.
  - The Next.js 16 breaking changes need care (`frontend/AGENTS.md`); see RISK-012.

### DEC-002 Rule-based, explainable detection instead of ML

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the reference README claims "AI" and lists scikit-learn, but only four threshold rules exist (`fraud_detector.py`) and `ai-module/` is empty. There is no labelled data.
- **Options:**
  1. Rules with weights.
  2. Unsupervised anomaly detection (e.g. isolation forest).
  3. A supervised model.
- **Decision:** option 1. Every flag must be explainable to a reviewer and defensible in an audit (BR-002). Revisit ML after the pilot yields review outcomes (FR-061).
- **Consequences:**
  - Marketing must not claim "AI" for rules (RISK-016).
  - Rules need calibration against real outcomes.

### DEC-003 Keep reference weights and thresholds for parity, in a RuleConfig

- **Date:** 2026-12-02. **Status:** Superseded by DEC-028 (2026-12-07).
- **Context:** the weights (50/40/30/45), combo +20 and thresholds 25/50 are hardcoded (`fraud_detector.py:24-40,99-104`).
- **Decision:** keep the values in P2 so results match the reference; move them into a `RuleConfig` dataclass stored with each result (NFR-019).
- **Consequences:** the known scoring issues (GAP-015) carry over until Q-006 is answered and a new DEC records changed weights.

### DEC-004 Squad as payment rail, mock mode by default

- **Date:** 2026-12-02. **Status:** Superseded by DEC-029 (2026-12-07).
- **Context:** the reference integrates Squad payouts (`services/squad_service.py`) but defaults `MOCK_SQUAD=false` (`backend/.env.example`). Its `render.yaml` sets true.
- **Decision:** keep Squad and default `MOCK_SQUAD=true`. Live transfers need an explicit opt-in. Responses state the mode (NFR-006). Implemented in `backend/app/config.py` (P1).
- **Consequences:** if Q-004 concludes that Gotcha should only output an approved-payee list, P6 shrinks substantially.

### DEC-005 CSV upload as the ingestion channel for the MVP

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the reference accepts only CSV uploads (`routers/upload.py`).
- **Decision:** CSV only for P1–P7. HR and attendance files follow the same pattern in P8 (DEC-017). API integrations are out of scope.
- **Consequences:** clients must export files; templates must be exact (FR-006).

### DEC-006 Database-backed analysis jobs with leases

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the reference keeps parsed rows and job state in process memory (`routers/upload.py:29`, `services/analysis_store.py`), so a restart strands the job. Free hosts sleep or throttle.
- **Options:**
  1. In-memory (reference).
  2. Redis or a queue service.
  3. Postgres rows with a lease, claimed atomically.
- **Decision:** option 3. The `claim_upload()` SQL function exists in `supabase/migrations/0001_init.sql`. Today `enqueue` uses FastAPI BackgroundTasks behind an interface; recovery happens on startup and on the status poll.
- **Consequences:** jobs must be idempotent (FR-004). A real queue can replace `enqueue` later without schema changes.

### DEC-007 Backend-only data access; RLS on with no browser grants

- **Date:** 2026-12-02. **Status:** Accepted (implemented in P1).
- **Decision:** the backend uses the service-role key. RLS is enabled on every table with no policies, and grants are revoked from `anon` and `authenticated`. The browser uses Supabase only for sign-in.
- **Consequences:** every read goes through the API, so authorisation lives in one place. Do not add browser-side Supabase queries.

### DEC-008 JWT verification via JWKS, HS256 fallback

- **Date:** 2026-12-02. **Status:** Accepted.
- **Decision:** verify Supabase access tokens against the project's JWKS (asymmetric keys, the current Supabase default). Fall back to `SUPABASE_JWT_SECRET` (HS256) only for legacy projects. `scripts/check_jwt_mode.py` tells which applies.
- **Consequences:** cache the JWKS and handle key rotation by `kid`.

### DEC-009 Roles in a table, looked up per request

- **Date:** 2026-12-02. **Status:** Accepted.
- **Options:**
  1. Roles as custom JWT claims via an auth hook.
  2. A `user_roles` table looked up per request with about 60 s cache.
- **Decision:** option 2. Revocation takes effect within a minute, without waiting for token expiry.
- **Consequences:** one extra query per request (cached).

### DEC-010 Maker-checker payouts with expiring previews and a cap

- **Date:** 2026-12-02. **Status:** Superseded by DEC-029 (2026-12-07).
- **Context:** the reference results page fires live transfers (`dry_run=false`) with no preview, no auth and no limit (`frontend/src/app/results/page.tsx:325-337`).
- **Decision:**
  - A preview must come first: it is stored with a hash and expires after 15 minutes.
  - The executor must differ from the uploader and from any reviewer who cleared an included record.
  - Total ≤ `MAX_PAYOUT_TOTAL_NAIRA`.
  - Payouts are idempotent per (upload, employee).
- **Consequences:** a payout needs at least two people. Fine for the target users; a solo demo needs two accounts.

### DEC-011 Mask bank account numbers everywhere

- **Date:** 2026-12-02. **Status:** Superseded by DEC-030 (2026-12-07).
- **Decision:** full numbers are read only inside the payout executor. API responses, UI, graph, exports, logs and audit records show `******1234`.
- **Consequences:** investigators cannot search by full account number in the UI. Search by last four digits is Proposed.

### DEC-012 Append-only audit log enforced in the database

- **Date:** 2026-12-02. **Status:** Accepted (implemented in P1).
- **Decision:** triggers reject UPDATE, DELETE and TRUNCATE on `audit_log`, and the service role loses those grants.
- **Consequences:** retention deletion (NFR-013) cannot remove audit rows. Audit rows therefore must not contain raw personal data (masked, changed fields only).

### DEC-013 Synthetic-only sample data from a generator script

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the reference ships a 10,000-row CSV, duplicated as `synthetic_payroll.csv.xls`. Names look realistic, and the upload page sample includes names resembling public figures and NIN-like numbers.
- **Decision:** generate sample data with `scripts/make_sample.py`: obviously fake names, account numbers in a reserved range, fixed seed. Copy no reference rows.

### DEC-014 Free-tier deployment for the pilot

- **Date:** 2026-12-02. **Status:** Superseded by DEC-031 (2026-12-07).
- **Context:** the reference has a `render.yaml` and a frontend `.env.production` pointing at a Railway URL. The deployment target is ambiguous.
- **Decision:**
  - Frontend on Vercel or Netlify.
  - Backend on Render (sleeps) or Cloud Run (CPU throttling); jobs survive either (DEC-006).
  - Supabase free.
  - The final host is chosen in P7 (Q-013).

### DEC-015 `docs/` is the project's source of truth; BRD.md generates BRD.pdf

- **Date:** 2026-12-02. **Status:** Accepted (this bootstrap, at the founders' request).
- **Decision:**
  - `docs/` holds requirements, plan, decisions, logs and progress, and `implementation_plan.md` supersedes the earlier plan file kept outside the repo.
  - `BRD.md` is the editable BRD.
  - `resource/BRD.pdf` is regenerated from it with `python3 scripts/build_brd_pdf.py`.
  - `requirements.csv` and the BRD tables must agree.

### DEC-016 Single tenant per deployment for the MVP

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** the schema has no organisation column. The reference is single-tenant.
- **Options:**
  1. One Supabase project and deployment per client.
  2. An `organisation_id` on every table now.
- **Decision:** one Supabase project for dev/demo now and one per client later; multi-tenancy is a deliberate later re-architecture.
- **Consequences:** per-client deployment effort; no organisation column is added for the MVP.

### DEC-017 Extended detection through new data sources in P8

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** the user brief asks for:
  - payments after termination;
  - HR and attendance mismatches;
  - grade and salary checks;
  - name variations, shared addresses and phones;
  - period-on-period changes.

  None of these is possible with the reference columns.
- **Decision:**
  - Add `hr_records`, `attendance_records` and `salary_scales` (see `data_model.md` §4), loaded by the same upload and job pattern.
  - Start with the minimum payroll fields; optional fields and extended data are used only when present, and dependent rules degrade gracefully.
- **Consequences:** monthly `pay_period` is an MVP upload field per DEC-026; do not start extended data work before P7 is complete (RISK-015).

### DEC-018 DR-005 carries a low configurable weight

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** founders answered Q-006; the reference attendance flag adds no score (`fraud_detector.py:89-95`).
- **Decision:** DR-005 carries a low, configurable weight rather than remaining informational at weight 0.

### DEC-019 No silent defaults for missing or invalid values

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:** the reference replaces missing attendance with 95.0 and invalid salary with 0 (`utils/csv_parser.py:53-57`). This hides data problems and switches rules off silently. It also discards the CSV's own `id` column (`routers/upload.py:65-67`).
- **Recommendation:**
  - Store missing optional values as NULL.
  - Reject rows with invalid required values, reporting row numbers only.
  - Keep the CSV id as `employee_ref` (column exists in `0001_init.sql`).
  - Report data-quality counts per upload.
- **Consequences:** some real files will be rejected that the reference accepted. The error messages must be clear.

### DEC-020 Gotcha working name; neutral branding

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:**
  - The reference sidebar footer reads as an official government product (`frontend/src/components/sidebar.tsx:100-104`).
  - The name "GhostBuster" is close to a well-known film trademark.
  - The rebuild uses "Gotcha" as a working name.
- **Decision:**
  - No government names or insignia unless a client authorises them in writing.
  - Keep "Gotcha" as the working name and avoid "GhostBuster"; check the domain and run a trademark search before a public pitch.

### DEC-021 Move the backend to Python 3.12

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:**
  - The reference targets Python 3.11.9 (`backend/runtime.txt`).
  - The step-1 venv and ruff target are Python 3.9 (`backend/pyproject.toml`), which reached end of life in October 2025.
  - networkx is pinned to 3.2.1, probably for 3.9 compatibility.
- **Decision:** Python 3.12; CI already runs 3.12 because GitHub's runners no longer offer 3.9.
- **Consequences:** recreate the venv. The step-1 tests have not run yet, so now is the cheapest time (Q-014).

### DEC-022 Ground-truth labels for synthetic data, kept outside the upload file

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:** the reference sample has no labels, and its generator encodes the rules themselves (GAP-024). Any quality number is circular.
- **Recommendation:** the generator writes:
  - a payroll CSV;
  - a separate `labels.csv` (row, seeded scenario, is_ghost).

  Seed ghosts with realistic noise, so that not every ghost matches a rule and some legitimate rows look suspicious. Measure precision and recall per rule in tests.

### DEC-023 Nigerian public-sector pitch; employer-agnostic product

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** founders answered Q-001.
- **Decision:** target federal and state Nigerian MDAs for the pitch, while keeping generic CSV upload and avoiding hardwired government systems.

### DEC-024 Report uncapped estimated annual exposure by risk class

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** founders answered Q-005; the reference's ₦300,000 cap is unexplained.
- **Decision:** report separate HIGH_RISK and REVIEW_REQUIRED estimated annual exposure figures, without the cap; do not describe them as loss.

### DEC-025 Interim personal-data processing and retention gate

- **Date:** 2026-12-06. **Status:** Accepted (interim).
- **Context:** founders answered Q-002, Q-008 and Q-009 pending legal advice and a real-data pilot.
- **Decision:** use synthetic data during development; treat Gotcha as a processor assumption, require legal advice and a data processing agreement before real personal data, retain data until deployment deletion, and handle deletion requests manually.
- **Consequences:** revisit retention before a real pilot; this is not legal advice.

### DEC-026 Minimum payroll fields, pay period and bank reference data

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** founders answered Q-003, Q-016 and Q-019.
- **Decision:** support the minimum employee ID, name, bank, account number, salary and department fields; record a monthly pay period and gross monthly salary; use an active bank table seeded from a verified current CBN/NIBSS list. Unknown or inactive bank codes warn rather than reject rows.
- **Consequences:** add `payout_supported` only if payouts return; optional-field rules run only when their data is present.

### DEC-027 Escalation routing and in-app-only MVP status

- **Date:** 2026-12-06. **Status:** Accepted.
- **Context:** founders answered Q-017 and Q-018.
- **Decision:** route ESCALATED cases to an approver with a mandatory note; use in-app status only, with no email notifications in the MVP.
- **Consequences:** no turnaround target or evidence workflow is specified.

### DEC-028 Configurable scoring; strong single signals may reach HIGH_RISK

- **Date:** 2026-12-07. **Status:** Accepted. **Supersedes:** DEC-003.
- **Context:** reference weights and thresholds are hardcoded (`fraud_detector.py:24-40,99-104`). Founders answered Q-006, Q-007 and Q-020 on 2026-12-06.
- **Decision:** use deployment-specific `RuleConfig` weights and thresholds. Strong single signals (for example DR-004, an account shared by 5+ employees) may reach HIGH_RISK on their own; DR-005 carries a low weight (DEC-018). Defaults are illustrative and unsourced, not a claim about a real government scale. The admin UI is deferred (FR-062).
- **Consequences:** results no longer match the reference's scoring. Exact numbers are configuration values, not fixed by this decision; each result stores the values used (NFR-019).

### DEC-029 No money movement in the MVP; payouts sandbox-only if they return

- **Date:** 2026-12-07. **Status:** Accepted. **Supersedes:** DEC-004 and DEC-010.
- **Context:** founders answered Q-004 on 2026-12-06. Client payroll offices already pay through their own banks or treasury systems, and payouts are the riskiest part (RISK-002).
- **Decision:**
  - Gotcha does not move money in the MVP. It stops at an approved/blocked payee list for client export (FR-026). P6 is out of the MVP.
  - Payouts may return later only in sandbox mode. If they do, DEC-010's safeguards apply in full: expiring hashed preview, executor different from uploader and clearing reviewer, total cap, idempotency per (upload, employee).
  - `MOCK_SQUAD=true` stays the default, as before.
- **Consequences:** FR-030 to FR-034 are deferred. The payee list carries masked accounts, so clients join it to their own payroll on `employee_ref` rather than paying from it.

### DEC-030 Full account numbers used only inside backend processing

- **Date:** 2026-12-07. **Status:** Accepted. **Supersedes:** DEC-011.
- **Context:** DEC-011 limited full account numbers to the payout executor, which no longer exists in the MVP (DEC-029). Detection still needs full numbers to find shared accounts.
- **Decision:** full account numbers are read only by backend processing (parsing and detection). API responses, UI, graph, exports, logs and audit records show `******1234`.
- **Consequences:** investigators cannot search by full account number in the UI. Search by last four digits is Proposed.

### DEC-031 Render as the backend host

- **Date:** 2026-12-07. **Status:** Accepted. **Supersedes:** DEC-014.
- **Context:** founders answered Q-013 on 2026-12-06. The reference has a `render.yaml`; its frontend `.env.production` points at Railway.
- **Decision:**
  - Frontend on Vercel or Netlify.
  - Backend on Render. Use Railway only if the hackathon app is confirmed live there.
  - Supabase free.
- **Consequences:** free plans may sleep when idle; warm up the backend and database before any pitch. Jobs survive restarts (DEC-006).

### DEC-032 Invite-only sign-in

- **Date:** 2026-12-07. **Status:** Accepted.
- **Context:** Q-021, raised by PRO-34. Sign-in already uses `shouldCreateUser: false`, so magic links go only to existing users.
- **Decision:** sign-in is invite-only. An admin creates or invites users in Supabase and assigns a role in `user_roles`. There is no self-registration.
- **Consequences:** onboarding a pilot user is a manual admin step. A user without a `user_roles` row can sign in but has no access (FR-042).

### DEC-033 Rules decide; ML only later, as a review-ranking aid, once entry criteria are met

- **Date:** 2026-12-14. **Status:** Accepted. **Extends:** DEC-002 (does not replace it).
- **Context:**
  - DEC-002 chose explainable rules for the MVP and said to revisit ML after the pilot. It did not say what has to be true before ML is added, what role ML would play, or what data to collect now so that it is possible later.
  - All current data is synthetic (Q-002, DEC-013). A model trained on it would relearn the rules that generated it (GAP-024).
  - Gotcha is assumed to act as a data processor (interim; DEC-025, Q-009), with one Supabase project per client (DEC-016), so client data cannot be pooled for training without explicit permission.
- **Options:**
  1. Rules only, permanently.
  2. Replace rules with a model once data exists.
  3. Hybrid: rules create cases and stay the basis for any action; a model, added later, only reorders the review queue and adds a secondary signal.
- **Decision:** option 3.
  - **MVP:** rule-based detection (DR-001 to DR-005) with human review of every flag. Further explainable checks, such as salary against the grade band (DR-012), arrive with P8 data. No ML, no LLM scoring.
  - **Collect now, so ML is possible later:** structured review outcomes (FR-024 status plus a reason code from a fixed list, and the rules that fired), and the RuleConfig and as-of date stored with each analysis (NFR-019).
  - **Entry criteria for any ML (all required):**
    1. real client data under an agreement that permits anonymised use to improve detection;
    2. enough labelled outcomes across more than one pay run. [ASSUMPTION] Several hundred reviewed cases including a few dozen confirmed ghosts is a rule of thumb, not a sourced figure; set the actual threshold from measured precision (FR-061) before any ML work starts;
    3. evidence that rules have hit their limits (ghosts found by other means that rules missed, or false positives that threshold tuning cannot reduce);
    4. someone who owns monitoring and retraining.
  - **Order of introduction:** per-client rule tuning from measured precision (FR-061); then unsupervised anomaly detection as a secondary signal that can raise a record to review but never reach HIGH_RISK alone; then a supervised ranking model trained on review outcomes, compared against a rule-only baseline.
  - **Never:** an action on anyone's pay based on a model score alone. A human with a stated reason decides.
- **Consequences:**
  - Marketing describes the product as explainable rules with human review that is designed to learn from review decisions; it does not claim "AI" (RISK-016).
  - Follow-up: review reason codes on FR-024 and the review endpoint are tracked in PRO-53 (with PRO-38). Ask for training permission in the first data processing agreement.

### DEC-034 Fixed reason codes for review decisions

- **Date:** 2026-12-24. **Status:** Accepted (Adebare agreed the list on 2026-12-25, PRO-56; Henry on 2026-12-28). **Related:** FR-024, FR-061, DEC-033, PRO-53.
- **Context:** free-text review notes cannot be counted. To measure each rule's precision (FR-061), and to keep labels for any later ML (DEC-033), every decision needs a structured reason.
- **Decision:** each decision takes one reason code from a fixed list for its status, as well as the note. A reopen to `OPEN` takes none. The list lives in `backend/app/services/review.py` and migration 0005's check constraint:
  - `CONFIRMED_GHOST`: `PERSON_DOES_NOT_EXIST`, `LEFT_STILL_PAID`, `DECEASED_STILL_PAID`, `DUPLICATE_EMPLOYEE`, `PAID_TO_OTHERS_ACCOUNT`.
  - `CLEARED`: `VERIFIED_IN_PERSON`, `CONFIRMED_BY_HR`, `LEGITIMATE_SHARED_ACCOUNT`, `DATA_ERROR_CORRECTED`, `KNOWN_EXCEPTION`.
  - `ESCALATED`: `NEEDS_HR_CONFIRMATION`, `NEEDS_PHYSICAL_VERIFICATION`, `POSSIBLE_INSIDER_INVOLVEMENT`.
- **Consequences:** codes hold no personal data, so they can be reported. Adding a code is a deliberate change to both the service and a migration. Decisions made before migration 0005 have no code; its constraint is `not valid` until they are reopened. [ASSUMPTION] the list should be checked with a payroll auditor before a pilot.
