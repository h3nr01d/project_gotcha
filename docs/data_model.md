# Data model

**Sources:**

- Current schema: `supabase/migrations/0001_init.sql` (P1), `0002_write_analysis_results.sql` (PRO-30), `0003_mvp_schema_alignment.sql` (PRO-27) and `0004_review_employee.sql` (PRO-38).
- Reference schema: `reference/ghostbuster/HANDOFF.md` (SQL block).
- Reference input: `reference/ghostbuster/backend/app/utils/csv_parser.py` and the sample CSV profile.

The tables below are the schema after migrations 0001 to 0004, which carry the accepted MVP decisions. Future work is marked **Proposed**.

## 1. Entity relationships

```mermaid
erDiagram
    AUTH_USERS ||--o{ USER_ROLES : has
    AUTH_USERS ||--o{ UPLOADS : creates
    UPLOADS ||--|{ EMPLOYEES : contains
    UPLOADS ||--o| ANALYSIS_RESULTS : summarised_by
    UPLOADS ||--o{ PAYOUT_PREVIEWS : previewed_in
    UPLOADS ||--o{ PAYOUTS : paid_by
    EMPLOYEES ||--o| PAYOUTS : receives
    PAYOUT_PREVIEWS ||--o{ PAYOUTS : authorises
    AUTH_USERS ||--o{ AUDIT_LOG : acts
    BANKS |o..o{ EMPLOYEES : "resolves bank_code (no FK)"
```

## 2. Tables (current schema)

### uploads: one payroll file, also the analysis job

| Column | Type | Rules |
|---|---|---|
| id | uuid PK | |
| filename | text | not null |
| pay_period | date | not null; first day of the monthly pay period, checked (DEC-026). 0003 backfilled older rows from `created_at` |
| total_rows | int | ≥ 0 |
| status | text | `queued`, `processing`, `completed`, `failed` |
| error | text | generic message only, never row data |
| attempts | int | ≥ 0; compared with JOB_MAX_ATTEMPTS |
| lease_expires_at | timestamptz | set by `claim_upload()` |
| created_by | uuid → auth.users | |
| source_columns | text[] | canonical CSV columns present in the file, so a re-run skips the same rules; default `{}` (0003) |
| created_at, completed_at | timestamptz | |

Reference difference: no attempts or lease; status default `processing`; no creator.

### employees: one row per CSV data row

| Column | Type | Rules |
|---|---|---|
| id | uuid PK | |
| upload_id | uuid → uploads | cascade delete |
| row_number | int | 1-based CSV row; unique per upload; used in error reports |
| employee_ref | text | CSV `id` column; unique per upload when present (reference discarded it) |
| name | text | not null |
| department | text | not null (DEC-026); renamed from `ministry` in 0003 |
| salary | numeric(14,2) | ≥ 0; gross monthly naira (DEC-026) |
| bank_account | text | full NUBAN; backend processing only (DEC-030) |
| bank_name | text | nullable; as supplied, or the bank list's name when the code resolves |
| bank_code | text | nullable since 0003; resolved through `banks` (FR-003). An unknown bank is a warning, not a rejection, so it can be null |
| biometric_id | text | nullable |
| attendance_rate | numeric(5,2) | nullable (no 95.0 default: DEC-019) |
| employment_date | date | optional; DR-018 runs only when present |
| fraud_score | numeric(5,2) | 0–100; null until the analysis runs |
| classification | text | `VERIFIED`, `REVIEW_REQUIRED`, `HIGH_RISK`; null until the analysis runs |
| red_flags | jsonb | array of flags (format in `detection_rules.md` §3) |
| rules | text[] | triggered rule codes |
| review_status | text | `OPEN` (default), `CONFIRMED_GHOST`, `CLEARED`, `ESCALATED` |
| review_note, reviewed_by, reviewed_at | | set by FR-024 through `review_employee()`; the note is required and stored with account numbers masked |
| review_reason | text | reason code for the decision (PRO-53; DEC-034); null while `OPEN`; a check constraint ties each code to its status (0005) |

Indexes: (upload_id, classification), (upload_id, fraud_score desc), (upload_id, review_status), and a GIN index on `rules` for the rule filter (0003).

### analysis_results: one per upload

| Column | Type | Notes |
|---|---|---|
| upload_id | uuid unique → uploads | unique makes re-runs safe (fixes QA-020) |
| total_employees, flagged_count | int | flagged = not VERIFIED |
| estimated_annual_exposure | jsonb | `{high_risk, review_required}`, both numbers, checked; uncapped annual totals, not loss (DEC-024). Replaced `estimated_loss` in 0003 |
| classification_counts | jsonb | `{VERIFIED: n, REVIEW_REQUIRED: n, HIGH_RISK: n}` |
| fraud_breakdown | jsonb | per-rule counts (real JSON object, not a string: QA-017) |
| department_breakdown | jsonb | `[{department, total_employees, flagged_count}]` (DEC-026); renamed from `ministry_breakdown` in 0003 |
| analysis_duration_seconds, processed_at | | |
| rule_config | jsonb | the configuration the run used (NFR-019, DEC-028) |
| as_of | date | last day of the pay month; the date the rules measured against (FR-013) |
| rules_skipped | text[] | rule codes not run because a column was missing; default `{}` |

### banks: reference data for bank resolution (0003)

| Column | Type | Rules |
|---|---|---|
| code | text PK | upper case, trimmed, not empty |
| name | text | not null, not blank |
| active | boolean | default true; an inactive bank is a warning on upload (FR-003) |
| aliases | text[] | other spellings payroll files use; default `{}` |
| created_at, updated_at | timestamptz | `updated_at` kept by the `set_updated_at` trigger |

RLS is on, with no access for `anon` or `authenticated`; the backend reads it with the service role. It must be seeded from a current, verified CBN/NIBSS list (DEC-026, DEPLOY.md). [ASSUMPTION] The columns are not confirmed: Q-025.

### payout_previews

Reserved for a possible future sandbox payout phase; not used by the MVP (DEC-029).

id, upload_id, created_by, employee_ids uuid[], total_kobo bigint, hash, created_at, expires_at (default +15 min), consumed_at, consumed_by.

### payouts

Reserved for a possible future sandbox payout phase; not used by the MVP (DEC-029).

id, upload_id (FK **restrict**), employee_id (FK restrict), preview_id, transaction_reference (unique), amount_kobo > 0, status (`pending`, `success`, `failed`, `reversed`), mode (`mock`, `live`), executed_by, squad_response (redacted jsonb), created_at, updated_at (trigger).

Unique (upload_id, employee_id): an employee is paid at most once per upload.

### user_roles

(user_id, role) PK; role ∈ `auditor`, `approver`, `admin`; granted_by, granted_at.

### audit_log (append-only)

id identity, actor_id (null = system or webhook), action, target_type, target_id, before jsonb, after jsonb, created_at. UPDATE, DELETE and TRUNCATE are rejected by triggers and grants.

### Function: claim_upload(upload_id, lease_seconds, max_attempts)

Atomically sets the upload to `processing`, increments attempts and sets the lease. It succeeds only if the upload is queued, or processing with an expired lease, and attempts are below the maximum. Execute rights: service role only.

### Function: review_employee(employee_id, expected, status, reason, note, reviewer, reviewed_at, audit_before, audit_after) (0005, replacing 0004)

Sets the review fields only if `review_status` is still `expected`, and inserts the `employee.reviewed` audit row in the same transaction. Returns false, writing nothing, when the status has changed, so two reviewers cannot overwrite each other. The backend checks who may make the change (FR-024, DEC-027). Execute rights: service role only.

### Function: write_analysis_results(upload_id, rows) (0002)

Writes only the analysis columns (`fraud_score`, `classification`, `red_flags`, `rules`) for many employees in one call, matched by (upload_id, row_number). The job runner sends chunks of up to 500 rows and never resends names or account numbers to store results. Running it again with the same input leaves the same state, so retries are safe. Execute rights: service role only.

Every function in `public` runs with `search_path = public, pg_temp` (0005 for `review_employee`, 0006 for the rest); `verify_deploy.sql` checks it.

Table rights are explicit since 0007: `service_role` may select, insert, update and delete on every table except `audit_log`, where it may only select and insert. The migrations do not depend on Supabase's default grants; a new table needs its own grant to `service_role`.

## 3. Data quality rules

| ID | Rule | Applies to | On failure |
|---|---|---|---|
| DQ-01 | Required columns present | file | reject file (FR-002) |
| DQ-02 | ≤ 50,000 data rows, ≤ MAX_UPLOAD_MB | file | reject (FR-001) |
| DQ-03 | salary numeric and ≥ 0 | row | reject row with row number (DEC-019); salary = 0 is accepted but raises DR-018 |
| DQ-04 | bank_account 10 digits, kept as text | row | reject row |
| DQ-05 | bank_name maps to a code, or bank_code valid | row | unknown or inactive bank code raises a data-quality warning (DEC-026) |
| DQ-06 | employment_date ISO date, not in the future | row | reject if unparseable; future date → DR-018 flag |
| DQ-07 | attendance_rate empty or 0–100 | row | reject if out of range |
| DQ-08 | biometric placeholders (`0`, `N/A`, `NULL`, blank) treated as empty | row | normalise |
| DQ-09 | employee_ref unique within the upload | file | reject duplicates with row numbers |
| DQ-10 | Columns not used by any rule or MVP report are dropped | file | DATA-010 |

## 4. Proposed P8 additions (DEC-017)

```mermaid
erDiagram
    UPLOADS ||--o{ HR_RECORDS : with
    UPLOADS ||--o{ ATTENDANCE_RECORDS : with
    SALARY_SCALES ||--o{ HR_RECORDS : bands
    EMPLOYEES }o--o| HR_RECORDS : matched_by_ref_or_nin
```

| Table / column | Fields | For rules |
|---|---|---|
| `uploads.kind` (`payroll`, `hr`, `attendance`) | | DR-009, DR-015 |
| `hr_records` | upload_id, employee_ref, nin_hash, bvn_hash, date_of_birth, grade_level, step, employment_status, hire_date, exit_date, exit_reason, phone_norm, email_norm, address_norm, department | DR-007–DR-010, DR-012–DR-014, DR-016 |
| `attendance_records` | upload_id, employee_ref or biometric_id, period, days_expected, days_present, last_clock_in | DR-011 |
| `salary_scales` | scale, grade_level, step, monthly_min, monthly_max, effective_from | DR-012 |

NIN and BVN are stored as keyed hashes (HMAC with a server secret) for matching. Raw values are not stored [Proposed, to record as a DEC in P8].

## 5. Retention (interim, DEC-025)

- Retain data until the deployment is deleted; handle deletion requests manually.
- `payout_previews` and `payouts` are reserved for a future sandbox phase and are not used in the MVP.
- `audit_log` is never deleted by the app (DEC-012), which is why it must hold masked, minimal data.
