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
| DEC-003 | Keep reference weights and thresholds for parity, in a RuleConfig | Accepted | 2026-12-02 |
| DEC-004 | Squad as payment rail, mock mode by default | Accepted | 2026-12-02 |
| DEC-005 | CSV upload as the ingestion channel for the MVP | Accepted | 2026-12-02 |
| DEC-006 | Database-backed analysis jobs with leases | Accepted | 2026-12-02 |
| DEC-007 | Backend-only data access; RLS on with no browser grants | Accepted | 2026-12-02 |
| DEC-008 | JWT verification via JWKS, HS256 fallback | Accepted | 2026-12-02 |
| DEC-009 | Roles in a table, looked up per request | Accepted | 2026-12-02 |
| DEC-010 | Maker-checker payouts with expiring previews and a cap | Accepted | 2026-12-02 |
| DEC-011 | Mask bank account numbers everywhere | Accepted | 2026-12-02 |
| DEC-012 | Append-only audit log enforced in the database | Accepted | 2026-12-02 |
| DEC-013 | Synthetic-only sample data from a generator script | Accepted | 2026-12-02 |
| DEC-014 | Free-tier deployment for the pilot | Accepted | 2026-12-02 |
| DEC-015 | `docs/` is the project's source of truth; BRD.md generates BRD.pdf | Accepted | 2026-12-02 |
| DEC-016 | Single tenant per deployment for the MVP | Proposed | 2026-12-02 |
| DEC-017 | Extended detection through new data sources in P8 | Proposed | 2026-12-02 |
| DEC-018 | DR-005 stays informational (weight 0) until calibrated | Proposed | 2026-12-02 |
| DEC-019 | No silent defaults for missing or invalid values | Proposed | 2026-12-02 |
| DEC-020 | Neutral product branding; no government insignia or film-franchise name | Proposed | 2026-12-02 |
| DEC-021 | Move the backend to Python 3.12 | Accepted | 2026-12-06 |
| DEC-022 | Ground-truth labels for synthetic data, kept outside the upload file | Proposed | 2026-12-02 |
| DEC-033 | Rules decide; ML only later, as a review-ranking aid, once entry criteria are met | Accepted | 2026-12-14 |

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

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the weights (50/40/30/45), combo +20 and thresholds 25/50 are hardcoded (`fraud_detector.py:24-40,99-104`).
- **Decision:** keep the values in P2 so results match the reference; move them into a `RuleConfig` dataclass stored with each result (NFR-019).
- **Consequences:** the known scoring issues (GAP-015) carry over until Q-006 is answered and a new DEC records changed weights.

### DEC-004 Squad as payment rail, mock mode by default

- **Date:** 2026-12-02. **Status:** Accepted.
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

- **Date:** 2026-12-02. **Status:** Accepted.
- **Context:** the reference results page fires live transfers (`dry_run=false`) with no preview, no auth and no limit (`frontend/src/app/results/page.tsx:325-337`).
- **Decision:**
  - A preview must come first: it is stored with a hash and expires after 15 minutes.
  - The executor must differ from the uploader and from any reviewer who cleared an included record.
  - Total ≤ `MAX_PAYOUT_TOTAL_NAIRA`.
  - Payouts are idempotent per (upload, employee).
- **Consequences:** a payout needs at least two people. Fine for the target users; a solo demo needs two accounts.

### DEC-011 Mask bank account numbers everywhere

- **Date:** 2026-12-02. **Status:** Accepted.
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

- **Date:** 2026-12-02. **Status:** Accepted.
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

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:** the schema has no organisation column. The reference is single-tenant.
- **Options:**
  1. One Supabase project and deployment per client.
  2. An `organisation_id` on every table now.
- **Recommendation:** option 1 for the pilot, because it is simpler and gives stronger isolation. Add tenancy when a second client arrives.
- **Consequences:** per-client deployment effort. Question Q-011.

### DEC-017 Extended detection through new data sources in P8

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:** the user brief asks for:
  - payments after termination;
  - HR and attendance mismatches;
  - grade and salary checks;
  - name variations, shared addresses and phones;
  - period-on-period changes.

  None of these is possible with the reference columns.
- **Recommendation:**
  - Add `payroll_period` to uploads and new tables `hr_records`, `attendance_records` and `salary_scales` (see `data_model.md` §4), loaded by the same upload and job pattern.
  - Each rule runs only when its data is present.
- **Consequences:** depends on what clients can export (Q-003). Do not start before P7 is complete (RISK-015).

### DEC-018 DR-005 stays informational (weight 0) until calibrated

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:** the reference shows an attendance flag that adds no score (`fraud_detector.py:89-95`).
- **Recommendation:** keep weight 0 for parity, but label it "informational" in the UI so reviewers know it did not affect the score. Decide a weight with Q-006.

### DEC-019 No silent defaults for missing or invalid values

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:** the reference replaces missing attendance with 95.0 and invalid salary with 0 (`utils/csv_parser.py:53-57`). This hides data problems and switches rules off silently. It also discards the CSV's own `id` column (`routers/upload.py:65-67`).
- **Recommendation:**
  - Store missing optional values as NULL.
  - Reject rows with invalid required values, reporting row numbers only.
  - Keep the CSV id as `employee_ref` (column exists in `0001_init.sql`).
  - Report data-quality counts per upload.
- **Consequences:** some real files will be rejected that the reference accepted. The error messages must be clear.

### DEC-020 Neutral product branding; no government insignia or film-franchise name

- **Date:** 2026-12-02. **Status:** Proposed.
- **Context:**
  - The reference sidebar footer reads as an official government product (`frontend/src/components/sidebar.tsx:100-104`).
  - The name "GhostBuster" is close to a well-known film trademark.
  - The rebuild uses "Gotcha" as a working name.
- **Recommendation:**
  - No government names or insignia unless a client authorises them in writing.
  - Choose a final product name after a basic trademark search (Q-015).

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

### DEC-033 Rules decide; ML only later, as a review-ranking aid, once entry criteria are met

- **Date:** 2026-12-14. **Status:** Accepted. **Extends:** DEC-002 (does not replace it).
- **Context:**
  - DEC-002 chose explainable rules for the MVP and said to revisit ML after the pilot. It did not say what has to be true before ML is added, what role ML would play, or what data to collect now so that it is possible later.
  - All current data is synthetic (Q-002, DEC-013). A model trained on it would relearn the rules that generated it (GAP-024).
  - Gotcha acts as a data processor with one project per client (Q-009, DEC-016), so client data cannot be pooled for training without explicit permission.
- **Options:**
  1. Rules only, permanently.
  2. Replace rules with a model once data exists.
  3. Hybrid: rules create cases and stay the basis for any action; a model, added later, only reorders the review queue and adds a secondary signal.
- **Decision:** option 3.
  - **MVP:** rule-based detection (DR-001 to DR-005 plus explainable statistical checks, such as salary far from the grade median) with human review of every flag. No ML, no LLM scoring.
  - **Collect now, so ML is possible later:** structured review outcomes (FR-024 status plus a reason code from a fixed list, and the rules that fired), and the RuleConfig and as-of date stored with each analysis (NFR-019).
  - **Entry criteria for any ML (all required):**
    1. real client data under an agreement that permits anonymised use to improve detection;
    2. enough labelled outcomes, as a rule of thumb several hundred reviewed cases including a few dozen confirmed ghosts, across more than one pay run;
    3. evidence that rules have hit their limits (ghosts found by other means that rules missed, or false positives that threshold tuning cannot reduce);
    4. someone who owns monitoring and retraining.
  - **Order of introduction:** per-client rule tuning from measured precision (FR-061); then unsupervised anomaly detection as a secondary signal that can raise a record to review but never reach HIGH_RISK alone; then a supervised ranking model trained on review outcomes, compared against a rule-only baseline.
  - **Never:** an action on anyone's pay based on a model score alone. A human with a stated reason decides.
- **Consequences:**
  - Marketing describes the product as explainable rules with human review that is designed to learn from review decisions; it does not claim "AI" (RISK-016).
  - Follow-up (Proposed): add a review reason-code list to FR-024 and the review endpoint (PRO-38), and ask for training permission in the first data processing agreement.
