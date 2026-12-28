# Business Requirements Document: Gotcha, Ghost Worker Detection

| | |
|---|---|
| **Document** | Business Requirements Document (BRD) |
| **Product** | Gotcha (working name, see DEC-020): payroll ghost-worker detection |
| **Version** | 0.1 (draft) |
| **Date** | 2026-12-02 |
| **Status** | Draft for founder review |
| **Authors** | _[Founder A]_, _[Founder B]_ |
| **Editable source** | `docs/BRD.md` (this PDF is generated from it) |

**How to read this document.** Every statement is tagged by origin:

- **Existing**: found in the reference implementation (`reference/ghostbuster/`), with the file path.
- **Approved**: in the rebuild plan the founders approved on 2026-12-02 (now `docs/implementation_plan.md`).
- **Proposed**: a recommendation made in this document, not yet agreed.
- **[ASSUMPTION]**: inferred, not confirmed. Each assumption has a matching question in `docs/open_questions.md`.

IDs used: `BR` business requirement, `FR` functional, `NFR` non-functional, `DATA` data requirement, `DR` detection rule, `DEC` decision, `GAP` gap, `RISK` risk, `Q` open question, `QA` QA log entry, `P0`–`P9` delivery phase. The full requirement set, with acceptance criteria, owners and sources, is in `docs/requirements.csv`.

## 1. Executive summary and problem statement

### 1.1 Problem

A **ghost worker** is a payroll record that draws a salary but does not correspond to a real, currently employed, working person. Typical forms:

- an invented person, often paid into an account controlled by an insider;
- a real person who has left, retired or died but stays on the payroll;
- one real person paid under two or more identities;
- a real person who is on the payroll but does not work there.

The reference project frames the problem for Nigerian public-sector payrolls: ministries, departments and agencies (MDAs) paying salaries in naira into NUBAN bank accounts (Existing: `reference/ghostbuster/README.md`). Its headline loss figure ("₦2.2 billion lost annually") has no cited source and is not repeated here as fact.

Impact on the paying organisation:

| Impact | Description |
|---|---|
| Financial loss | Salaries paid every month to non-existent or ineligible people, often for years. |
| Compliance | Public-finance and audit rules require that every payment is to an eligible payee; payroll also holds personal data regulated by the Nigeria Data Protection Act 2023 (NDPA). |
| Trust | Losses erode the trust of staff, taxpayers and funders, and audits that find ghost workers damage leadership credibility. |
| Operational cost | Manual audits and physical headcounts are slow and expensive, so they are rare. |

### 1.2 Proposed solution

Gotcha checks a payroll file before it is paid. It:

1. scores every record against explainable detection rules;
2. puts suspicious records into a review queue;
3. records each human decision;
4. produces an approved/blocked payee list for the client to export;
5. keeps a tamper-resistant audit trail.

The tool supports decisions; it does not make them. Gotcha does not move money. Flagged records are blocked from the approved payee list unless a reviewer clears them.

### 1.3 Where we are

An earlier hackathon version (GhostBuster) works as a demo but has fake and broken features (Section 5). The founders approved a clean rebuild on the same stack on 2026-12-02, in seven build steps (Phases P1 to P7, tracked as Linear issues PRO-5 to PRO-11). Phase P1 (repository skeleton, database schema, backend shell) is committed. This BRD also proposes two further phases: P8 adds data sources and detection rules, and P9 prepares for a pilot.

## 2. Business objectives and success criteria

| ID | Objective | Measure of success | Target | Origin |
|---|---|---|---|---|
| OBJ-1 | Find ghost workers before payment | Recall of seeded ghost records on the synthetic benchmark (DATA-005), per implemented rule | ≥ 95% | Proposed [ASSUMPTION] |
| OBJ-2 | Keep false positives manageable | Share of HIGH_RISK records confirmed by reviewers (pilot), and precision on the benchmark | ≥ 80% on benchmark; pilot value tracked by FR-061 | Proposed [ASSUMPTION] |
| OBJ-3 | Be fast enough to run every pay cycle | Time from upload to results for 10,000 rows on the free-tier stack | < 60 s (NFR-007) | Proposed [ASSUMPTION]; reference claims 30 s, unmeasured |
| OBJ-4 | Keep suspicious records out of the approved payee list | OPEN flagged records appear as blocked, not approved | 100% | Approved |
| OBJ-5 | Be fully auditable | State-changing actions with an audit_log row | 100% | Approved |
| OBJ-6 | Protect personal data | Full account numbers found in the browser, API responses, exports, logs or audit records | 0 | Approved |
| OBJ-7 | Prove value in a pilot | Organisations completing a full upload, review and approved/blocked export; real-data pilot follows the pitch and legal gate | ≥ 1 | Proposed |

## 3. Scope

### 3.1 In scope: MVP rebuild (P1–P7, Approved)

- Payroll CSV upload with validation, size and row limits (FR-001 to FR-006).
- Baseline detection rules DR-001 to DR-005, scoring and classification (FR-010 to FR-015).
- Results dashboard, case list, case detail, CSV export (FR-020 to FR-026).
- Persisted review workflow and real network graph (FR-024, FR-025).
- Approved/blocked payee list export after human review (FR-024, FR-026).
- Sign-in, role-based access, append-only audit log (FR-040 to FR-044).
- Free-tier deployment, CI and documentation (NFR-014, NFR-015).

### 3.2 In scope: later phases (Proposed)

- **P8, extended data and detection.** HR master file, attendance register, additional rules DR-006 to DR-018 and bank account name check (FR-050 to FR-054). A monthly pay-period field is part of the MVP upload.
- **P9, pilot readiness.** Per-upload audit report, detection-quality metrics, rule configuration UI, notifications, NDPA documents, retention (FR-060 to FR-063, NFR-012, NFR-013).

### 3.3 Out of scope

| Item | Reason |
|---|---|
| Direct integration with IPPIS, HRIS or ERP systems | Generic CSV upload only; no government-system hardwiring (DEC-023). |
| Machine-learning models | No labelled data yet; rules are explainable (DEC-002). Revisit after the pilot produces review outcomes. |
| Biometric capture or physical headcount tooling | Hardware and field operations; Gotcha consumes their outputs. |
| Payroll calculation (tax, pension, deductions) | Gotcha checks payroll; it does not compute it. |
| Multi-tenant SaaS and billing | One organisation per deployment for the MVP (DEC-016, Proposed). |
| Multi-currency, mobile apps | Not needed for the target context. |
| Money movement | The client uses its own payment process; Gotcha exports an approved/blocked payee list (DEC-029). |

### 3.4 Boundaries

- Input is generic files exported by the employer; output is decisions, reports and an approved/blocked payee list.
- Gotcha never edits the client's source payroll or HR systems.
- Nigerian public-sector MDAs are the first pitch target, but the product stays employer-agnostic and does not hardwire a government system (DEC-023).
- Payouts are out of MVP; if they return later, they are sandbox-only (DEC-029).

## 4. Stakeholders and user personas

### 4.1 Stakeholders

| Stakeholder | Interest | Involvement |
|---|---|---|
| Founders (2) | Build and sell the product | Product and technical owners; answer the open questions |
| Client executive sponsor (e.g. Accountant-General, CFO, Permanent Secretary) [ASSUMPTION] | Reduce losses, pass audits | Sponsors the pilot, receives reports |
| Data Protection Officer of the client | NDPA compliance | Approves DPIA, retention, access |
| Internal and external auditors | Evidence of controls | Consume reports and the audit trail |
| Employees on the payroll | Fair treatment, privacy | Data subjects; must not lose salary through a false flag without review |
| Squad (payment provider) | Correct API use | Possible future sandbox-only payout integration |
| Supabase and hosting providers | – | Service providers; exact legal roles to confirm before a pilot (Q-009, DEC-025) |

### 4.2 Personas and roles

System roles come from the `user_roles` table (`auditor`, `approver`, `admin`). Existing: `supabase/migrations/0001_init.sql`.

| Persona | Goals | Main tasks | System role |
|---|---|---|---|
| Payroll Officer | Get the month's payroll checked quickly | Upload payroll file, watch status, fix validation errors | `auditor` (Q-010, DEC-009) |
| Internal Auditor / Investigator | Decide which flags are real | Work the case queue, read evidence, set review status with notes, escalate | `auditor` |
| Approver | Resolve escalated cases | Review escalated cases with a mandatory note | `approver` |
| HR Officer | Keep staff records right | Supply HR master data (P8), confirm employment status during investigations | none in MVP |
| System Administrator | Keep access correct | Grant and revoke roles; configure rules in deployment settings | `admin` |
| Executive viewer | See exposure and trends | Read dashboards and reports | No separate viewer role in MVP (Q-010) |

## 5. Current-state summary (reference implementation)

**What it is (Existing).** GhostBuster is a hackathon build with three parts:

- `reference/ghostbuster/backend/`: FastAPI with pandas, networkx, Supabase and Squad.
- `reference/ghostbuster/frontend/`: Next.js 16.2.6, React 19, Tailwind 4, shadcn/ui, Recharts and React Flow.
- `reference/ghostbuster/ai-module/`: contains only a `.gitignore`.

Flow: a user uploads a payroll CSV. The backend parses it, keeps the rows in process memory, and runs four rules in a background task. It stores scored rows in Supabase. The frontend polls, then shows a dashboard, a case list and case pages. A button sends salaries to VERIFIED employees through Squad.

**Detection (Existing).** The code applies four weighted rules and one unweighted attendance flag, then adds a combo bonus. It classifies at score 25 and 50 (`backend/app/services/fraud_detector.py`). Despite the README, no machine learning or name-similarity check is implemented.

**Measured on the reference synthetic file** (`backend/sample_data/synthetic_payroll.csv`, 10,000 rows, reproduced for this BRD with as-of date 2026-12-02):

| Measure | Value |
|---|---|
| DR-001 (missing biometric with >99% attendance) | 312 rows |
| DR-002 (biometric ID shared) | 200 rows in 86 groups |
| DR-003 (salary anomaly) | 156 rows (all over ₦800,000; none in the tenure branch) |
| DR-004 (account shared by 5 or more) | 181 rows in 14 accounts (largest: 23 holders) |
| Records triggering 2 or more rules | 2 |
| VERIFIED / REVIEW_REQUIRED / HIGH_RISK | 9,153 / 533 / 314 |

**Key findings.**

1. *Evaluation is circular.* Every row without a biometric ID has attendance above 99%, so the data generator and DR-001 encode the same pattern. The data has no ground-truth labels (GAP-024).
2. *Scoring under-weights strong signals.* An account receiving 23 salaries scores 45, only REVIEW_REQUIRED. In practice HIGH_RISK means "DR-001 fired" (GAP-015).
3. *Fake features.* The network graph shows hardcoded people (`frontend/src/components/FraudNetworkGraph.tsx`). Case actions are a `setTimeout` (`frontend/src/app/case/[id]/page.tsx:269-273`).
4. *Unsafe payouts.* The bank name is sent as Squad's `bank_code` (`backend/app/routers/squad.py:105`). The UI sends live transfers with no preview, no auth and no maker-checker (`frontend/src/app/results/page.tsx:325-337`).
5. *Fragile jobs.* Parsed rows live in memory (`employee_cache`, `routers/upload.py:29`). A restart strands the upload.
6. *Inconsistent meaning of "flagged".* The backend uses "not VERIFIED"; the results page uses "HIGH_RISK only". The UI guesses the fraud type from flag types and labels duplicate biometrics "Ghost Worker" (GAP-007).
7. *No security or privacy controls.* There is no authentication. CORS is `*`. Full account numbers are shown in the UI and written to logs (GAP-001, GAP-009, GAP-012).
8. *Template mismatch.* The upload page advertises and offers a sample CSV whose columns the parser rejects (GAP-013).
9. *Build hygiene.* The pin `pandas==2.03` is invalid and `httpx` is missing. Dead code and a stray `backend/mkdir` file remain, and there are no automated tests (GAP-010, GAP-011).

**Kept for the rebuild (Approved).** The stack, explainable rule intent (with deployment-specific weights and thresholds), paginated Supabase reads, the error handler with `error_id`, the visual theme and the layout components. Payment execution is not part of the MVP. See `docs/implementation_plan.md` §8 for the reuse strategy and `docs/Gap_analysis.md` for all gaps.

## 6. Business and functional requirements

### 6.1 Business requirements

| ID | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|
| BR-001 | Detect likely ghost-worker records before payment | The organisation can submit a payroll file and receive, before salaries are paid, a list of records that show signs of being ghost workers. | Must | P2 | Approved |
| BR-002 | Explain every flag | Each flag states which rule fired and the evidence, so a reviewer can verify it without reading code. | Must | P2 | Approved |
| BR-003 | Record human review decisions | Flagged records are investigated by a person, whose decision (confirmed ghost, cleared, escalated) is stored with the reviewer, time and note. | Must | P5 | Approved |
| BR-004 | Produce an approved/blocked payee list | The client can export payroll records grouped by approval status after human review; Gotcha does not move money. | Must | P5 | Approved |
| BR-005 | Quantify financial exposure | Management sees separate uncapped estimated annual exposure for HIGH_RISK and REVIEW_REQUIRED records. | Should | P2 | Approved |
| BR-006 | Protect payroll personal data | Payroll data is personal data under Nigeria's Data Protection Act 2023; the system limits who sees it, masks bank details and never leaks it to logs. | Must | P3 | Approved |
| BR-007 | Keep a tamper-resistant audit trail | Every upload and review decision is recorded with who, what and when, and cannot be edited. | Must | P3 | Approved |
| BR-008 | Reveal networks of linked suspicious records | Investigators see groups of records linked by shared bank accounts or biometric IDs (possible fraud rings). | Should | P5 | Approved |
| BR-009 | Provide reports for management and auditors | Stakeholders can export findings and decisions for an upload in a form fit for an audit file. | Should | P9 | Proposed |
| BR-010 | Run a pilot on free-tier infrastructure | The pilot runs on free tiers (Vercel/Netlify, Render, Supabase free) without losing work when hosts sleep. | Should | P7 | Approved |
| BR-011 | Use richer HR and attendance data | Detection extends beyond one payroll file to HR master data, attendance registers and payroll history, enabling termination, HR-match, identity and change rules. | Should | P8 | Proposed |
| BR-012 | Configurable detection thresholds | Thresholds and weights (e.g. salary limits, shared-account count) can be tuned per organisation without code changes. | Should | P2 | Approved |
| BR-013 | Measure detection quality | The team can see, per rule, how often flags were confirmed or cleared, to tune rules and reduce false positives. | Should | P9 | Proposed |

### 6.2 Functional requirements

Acceptance criteria for each requirement are in `docs/requirements.csv`; this table gives the description, priority (MoSCoW) and phase.

| ID | Area | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|---|
| FR-001 | Ingestion | Upload payroll CSV | Signed-in auditors upload a CSV payroll file. Files over MAX_UPLOAD_MB (default 10 MB) are rejected while streaming; files over 50,000 data rows are rejected. | Must | P3 | Approved |
| FR-002 | Ingestion | Validate columns and values | The parser checks required columns and value types and reports problems by row number and column name only, never cell values. | Must | P3 | Approved |
| FR-003 | Ingestion | Resolve bank codes | Accept a bank_code or bank_name, resolve through the banks table, and warn on unknown or inactive codes without rejecting the row. | Must | P3 | Approved |
| FR-004 | Ingestion | Durable, idempotent analysis job | Employee rows are stored before analysis starts; the job claims the upload with a lease, can be re-run safely, is re-queued when its lease expires, and fails after JOB_MAX_ATTEMPTS. | Must | P3 | Approved |
| FR-005 | Ingestion | Upload status and history | Users can see the status of an upload (queued, processing, completed, failed, attempt count) and a list of recent uploads. | Must | P3 | Approved |
| FR-006 | Ingestion | Published CSV template matching the parser | The upload page lists the exact accepted columns and offers a downloadable synthetic sample that passes validation. | Must | P4 | Proposed |
| FR-010 | Detection | Run baseline rules DR-001 to DR-005 | Implement the four scored rules and low-weight attendance rule with deployment-specific weights and thresholds in RuleConfig. | Must | P2 | Approved |
| FR-011 | Detection | Flags carry rule IDs | Every red flag includes rule code, severity, description and masked evidence; each employee stores the list of triggered rules. | Must | P2 | Approved |
| FR-012 | Detection | Score and classify | Score = sum of configured rule weights + combo bonus, capped at 100. Deployment-specific RuleConfig thresholds classify records as HIGH_RISK, REVIEW_REQUIRED or VERIFIED; a strong single signal may reach HIGH_RISK. | Must | P2 | Approved |
| FR-013 | Detection | Single as_of date per run | Tenure-based logic uses one as_of date passed into the run and stored with the result, not the wall clock per row. | Must | P2 | Approved |
| FR-014 | Detection | Analysis summary | Each run stores totals, classification counts, per-rule breakdown, per-department breakdown, separate HIGH_RISK and REVIEW_REQUIRED estimated annual exposure figures without a salary cap, and duration. | Must | P2 | Approved |
| FR-015 | Detection | Deterministic, pure detection module | Detection is a pure function of rows + RuleConfig + as_of (no I/O, no randomness), vectorised for 50,000 rows. | Must | P2 | Approved |
| FR-020 | Results | Results dashboard | Show summary cards, rule breakdown chart, per-department flagged-rate chart and a server-paginated flagged table for an upload. | Must | P4 | Approved |
| FR-021 | Results | One definition of flagged | Flagged means classification is not VERIFIED, everywhere: API counts, dashboard, cases list and exports. | Must | P4 | Approved |
| FR-022 | Results | Server-side employee list | List employees by upload with filters (classification, rule, review status), sort and pagination done in the database. | Must | P3 | Approved |
| FR-023 | Investigation | Case detail | Show one employee's masked details, score breakdown by rule, flags with evidence, linked records and review history. | Must | P4 | Approved |
| FR-024 | Investigation | Review actions | Reviewers set review status (OPEN, CONFIRMED_GHOST, CLEARED, ESCALATED) with a mandatory note and a reason code from a fixed list for each decision; ESCALATED cases go to an approver. Changes are persisted and audited. | Must | P5 | In Progress |
| FR-025 | Investigation | Network graph from real data | Build graph of flagged employees linked by shared account or biometric ID, with connected-component ids; clicking a node opens the case. | Should | P5 | In Progress |
| FR-026 | Reporting | Export approved/blocked payee list | Export the current filtered case list as an approved/blocked payee list in CSV with masked account numbers. | Should | P5 | In Progress |
| FR-030 | Payouts | Payout preview | Deferred from the MVP. If payouts return, an approver preview lists eligible records, total and expiry. | Won't | P6 | Proposed |
| FR-031 | Payouts | Guarded payout execution | Deferred from the MVP. Any future payout execution is sandbox-only and requires maker-checker safeguards. | Won't | P6 | Proposed |
| FR-032 | Payouts | Idempotent payouts | Deferred from the MVP; apply only if sandbox payouts return. | Won't | P6 | Proposed |
| FR-033 | Payouts | Requery pending payouts | Deferred from the MVP; apply only if sandbox payouts return. | Won't | P6 | Proposed |
| FR-034 | Payouts | Squad webhook | Deferred from the MVP; apply only if sandbox payouts return. | Won't | P6 | Proposed |
| FR-035 | Reference data | Bank list endpoint | Expose the banks table (code, name) for upload validation and the UI. Not a payout feature; stays in the MVP. | Should | P3 | Approved |
| FR-040 | Access | Sign-in | Users sign in with Supabase Auth (email magic link); unauthenticated users are redirected to login. | Must | P4 | Approved |
| FR-041 | Access | Token verification | Backend verifies Supabase access tokens via JWKS (ES256/RS256) by default, or HS256 with SUPABASE_JWT_SECRET for legacy projects; checks aud, exp, iss. | Must | P3 | Approved |
| FR-042 | Access | Role-based access | Keep auditor, approver and admin roles from user_roles, looked up per request with ~60 s cache; separate uploader and viewer roles are deferred. | Must | P3 | Approved |
| FR-043 | Access | Role administration | Admins grant and revoke roles; users cannot grant themselves roles. | Should | P7 | In Progress |
| FR-044 | Audit | Audit log writer | record(actor, action, target, before, after) is called for upload.created, employee.reviewed and role.granted. | Must | P3 | Approved |
| FR-045 | Audit | Audit log viewer | Admins and auditors can browse and filter the audit log in the UI. | Could | P9 | Proposed |
| FR-050 | Extended data | Ingest HR master file | Upload an HR staff list (employee_ref, NIN, DOB, grade, step, status, hire/exit dates, phone, address) linked to a payroll upload. | Should | P8 | Proposed |
| FR-051 | Extended data | Ingest attendance register | Upload per-period attendance or biometric clock-in summaries keyed by employee_ref or biometric_id. | Should | P8 | Proposed |
| FR-052 | Extended data | Payroll periods and history | Each upload is tagged with a pay period; consecutive periods for the same organisation can be compared. | Should | P8 | Proposed |
| FR-053 | Extended data | Extended rules | Implement DR-006 to DR-018 in the detection module, each enabled only when its required columns are present; report skipped rules. | Should | P8 | Proposed |
| FR-054 | Extended data | Bank account name enquiry | Optional future bank account name lookup; any Squad integration is sandbox-only and outside the MVP. | Should | P8 | Proposed |
| FR-060 | Reporting | Per-upload audit report | Generate a downloadable report (PDF and CSV) per upload: summary, flagged cases, decisions and reviewers. | Should | P9 | Proposed |
| FR-061 | Reporting | Detection quality metrics | Per rule: flags raised, confirmed, cleared, escalated; precision estimate from reviewed cases. | Should | P9 | Proposed |
| FR-062 | Configuration | Rule configuration by admin | Admin UI is deferred; the MVP uses per-deployment RuleConfig values. | Could | P9 | Proposed |
| FR-063 | Reporting | Completion notifications | Email notifications are deferred; the MVP shows upload and case status in-app only. | Could | P9 | Proposed |

## 7. Detection rules catalogue

### 7.1 Scoring model (RuleConfig, DEC-028)

- Each scored rule adds its deployment-configured weight.
- Strong single signals such as DR-004 may reach `HIGH_RISK` on their own; DR-005 carries a low configurable weight.
- **Combo bonus:** configured bonus when the configured minimum number of scored rules fire on the same record.
- The score is capped at 100.
- Deployment-specific thresholds classify records as `HIGH_RISK`, `REVIEW_REQUIRED` or `VERIFIED`. "Flagged" means not `VERIFIED` (FR-021).
- Generic defaults are illustrative and unsourced, not a claim about a real government scale. RuleConfig values are stored with each result (NFR-019); the admin UI is deferred.

### 7.2 Rule summary

| ID | Code | Name | Status | Severity | Weight | Phase |
|---|---|---|---|---|---|---|
| DR-001 | GHOST_WORKER | Missing biometric with near-perfect attendance | Existing | High | RuleConfig | P2 |
| DR-002 | DUPLICATE_IDENTITY | Biometric ID shared by several records | Existing | High | RuleConfig | P2 |
| DR-003 | SALARY_ANOMALY | Salary above range, or high salary with short tenure | Existing | Medium | RuleConfig | P2 |
| DR-004 | SHARED_ACCOUNT | Bank account receives 5 or more salaries | Existing | High | Configurable; may reach HIGH_RISK alone | P2 |
| DR-005 | ATTENDANCE_ANOMALY | Attendance statistically improbable | Existing | Medium | Low, configurable | P2 |
| DR-006 | SHARED_ACCOUNT_SMALL | Bank account shared by 2–4 records | Proposed | Medium | 25 | P8 |
| DR-007 | DUPLICATE_NATIONAL_ID | NIN or BVN shared by several records | Proposed | High | 50 | P8 |
| DR-008 | DUPLICATE_CONTACT | Phone number or email shared | Proposed | Medium | 15 | P8 |
| DR-009 | PAID_AFTER_EXIT | Paid after termination, retirement or death | Proposed | High | 60 | P8 |
| DR-010 | NOT_IN_HR_MASTER | No matching active HR record | Proposed | High | 50 | P8 |
| DR-011 | NO_ATTENDANCE_RECORD | No attendance in the pay period | Proposed | Medium | 25 | P8 |
| DR-012 | GRADE_SALARY_MISMATCH | Salary outside grade/step band | Proposed | Medium | 30 | P8 |
| DR-013 | NEAR_DUPLICATE_NAME | Similar names plus a shared attribute | Proposed | Medium | 20 | P8 |
| DR-014 | SHARED_ADDRESS | Many records at one address | Proposed | Low | 10 | P8 |
| DR-015 | ABNORMAL_PAY_CHANGE | Unexplained change between periods | Proposed | Medium | 25 | P8 |
| DR-016 | SERVICE_LIMIT_EXCEEDED | Past retirement age or maximum service | Proposed | High | 40 | P8 |
| DR-017 | ACCOUNT_NAME_MISMATCH | Bank account name differs from payroll name | Proposed | High | 40 | P8 |
| DR-018 | DATA_INTEGRITY | Implausible or missing key values | Proposed | Low | 0 | P3/P8 |

### 7.3 Rule definitions

Full specifications with examples, edge cases and test cases are in `docs/detection_rules.md`.

#### DR-001 GHOST_WORKER: Missing biometric with near-perfect attendance

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:8-9` (score), `:45-51` (flag) |
| Data required | `biometric_id`, `attendance_rate` |
| Logic | `biometric_id` is empty AND `attendance_rate` > 99.0 |
| Severity / weight | High; weight is deployment-configured |
| False-positive considerations | New hires not yet enrolled; enrolment backlog or lost biometric data after a system migration; attendance taken from manual registers that default to 100%. Current behaviour: a missing `attendance_rate` is replaced by 95.0, so the rule silently never fires (DATA-004). |
| Requirements | FR-010, FR-011, FR-012, DATA-002 |

#### DR-002 DUPLICATE_IDENTITY: Biometric ID shared by several records

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:11-13`, `:53-61` |
| Data required | `biometric_id` |
| Logic | The same non-empty `biometric_id` appears on 2 or more records in the upload |
| Severity / weight | High; weight is deployment-configured |
| False-positive considerations | Placeholder values (`0`, `N/A`, `PENDING`) must be treated as empty; a data-entry slip copies an ID; a legitimate re-hire appears twice in one file. All records in the group get flagged, including the genuine one. |
| Requirements | FR-010, FR-025 |

#### DR-003 SALARY_ANOMALY: Salary above range, or high salary with short tenure

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:15-18`, `:63-78` |
| Data required | `salary`, optional `hire_date`, as-of date |
| Logic | Illustrative, configurable defaults: `salary` > 800,000 OR (`salary` > 600,000 AND days since `hire_date` < 365) |
| Severity / weight | Medium; configurable RuleConfig weight |
| False-positive considerations | Salary thresholds are illustrative and unsourced, not a claim about a real government scale; senior grades, special salary scales, arrears or back-pay paid in one month. Proposed replacement in P8: DR-012, using the grade table. |
| Requirements | FR-010, FR-013, DEC-028 |

#### DR-004 SHARED_ACCOUNT: Bank account receives 5 or more salaries

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:20-22`, `:80-87` |
| Data required | `bank_account` (and `bank_code` in rebuild) |
| Logic | The same `bank_account` appears on 5 or more records. Proposed: key on (`bank_code`, `bank_account`), because the same NUBAN at two banks is two different accounts |
| Severity / weight | High; configurable weight may reach the HIGH_RISK threshold on its own (DEC-028) |
| False-positive considerations | Very rare legitimately: salary-loan or cooperative collection accounts, if the payroll pays them directly. Payroll files that list a deduction account in place of the salary account. |
| Requirements | FR-010, FR-025, Q-006 |

#### DR-005 ATTENDANCE_ANOMALY: Attendance statistically improbable

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:89-95` (flag only; no score) |
| Data required | `attendance_rate` |
| Logic | `attendance_rate` > 99.5 |
| Severity / weight | Medium; low, configurable weight (DEC-018) |
| False-positive considerations | Diligent staff; rounding in the source system; registers that record presence by default. |
| Requirements | FR-010, Q-006 |

#### DR-006 SHARED_ACCOUNT_SMALL: Bank account shared by 2–4 records

| Attribute | Detail |
|---|---|
| Origin | Proposed (gap in DR-004) |
| Data required | `bank_code`, `bank_account` |
| Logic | The same (`bank_code`, `bank_account`) appears on 2 to 4 records |
| Severity / weight | Medium; weight 25 [ASSUMPTION] |
| False-positive considerations | Spouses or relatives sharing an account (usually against payroll policy, but not fraud); joint accounts. |
| Requirements | FR-053 |

#### DR-007 DUPLICATE_NATIONAL_ID: NIN or BVN shared by several records

| Attribute | Detail |
|---|---|
| Origin | Proposed (the reference upload page advertises a NIN column but the parser ignores it: `frontend/src/app/upload/page.tsx:40-48`) |
| Data required | `nin` and/or `bvn` (HR master or payroll) |
| Logic | The same NIN, or the same BVN, appears on 2 or more payroll records |
| Severity / weight | High; weight 50 [ASSUMPTION] |
| False-positive considerations | Typing errors; placeholder values; BVN is per person across banks, so one person legitimately holding two roles must be explained by HR. |
| Requirements | FR-050, FR-053, DATA-006 |

#### DR-008 DUPLICATE_CONTACT: Phone number or email shared

| Attribute | Detail |
|---|---|
| Origin | Proposed |
| Data required | `phone`, `email` (HR master) |
| Logic | The same normalised phone (E.164) or email appears on 2 or more records |
| Severity / weight | Medium; weight 15 [ASSUMPTION] |
| False-positive considerations | Shared office lines, family phones, HR entering a supervisor's number. |
| Requirements | FR-050, FR-053 |

#### DR-009 PAID_AFTER_EXIT: Paid after termination, retirement or death

| Attribute | Detail |
|---|---|
| Origin | Proposed |
| Data required | HR `employment_status`, `exit_date`, `exit_reason`; payroll pay period |
| Logic | The record is in a payroll for a period that starts after its HR `exit_date`, or its HR status is terminated, retired, deceased or dismissed |
| Severity / weight | High; weight 60 [ASSUMPTION] |
| False-positive considerations | Final pro-rated salary, terminal benefits or arrears paid after exit; HR exit date entered late or wrong. |
| Requirements | FR-050, FR-052, FR-053 |

#### DR-010 NOT_IN_HR_MASTER: No matching active HR record

| Attribute | Detail |
|---|---|
| Origin | Proposed |
| Data required | HR master (`employee_ref`, `nin`) |
| Logic | The payroll record matches no HR record on `employee_ref` (fallback: NIN) |
| Severity / weight | High; weight 50 [ASSUMPTION] |
| False-positive considerations | Different ID formats between systems; new hires added to payroll before the HR extract; contract staff kept outside HR. |
| Requirements | FR-050, FR-053 |

#### DR-011 NO_ATTENDANCE_RECORD: No attendance in the pay period

| Attribute | Detail |
|---|---|
| Origin | Proposed (extends DR-001 with a real register) |
| Data required | Attendance register for the period |
| Logic | No attendance or clock-in for the record in the pay period, or `days_present` = 0 |
| Severity / weight | Medium; weight 25 [ASSUMPTION] |
| False-positive considerations | Approved leave, secondment, study leave, field staff without terminals, broken terminals. |
| Requirements | FR-051, FR-053, DATA-007 |

#### DR-012 GRADE_SALARY_MISMATCH: Salary outside grade/step band

| Attribute | Detail |
|---|---|
| Origin | Proposed (replaces the hardcoded DR-003 thresholds) |
| Data required | `grade_level`, `step`, salary scale table |
| Logic | Monthly salary is outside the band for its grade and step by more than a configured tolerance |
| Severity / weight | Medium; weight 30 [ASSUMPTION] |
| False-positive considerations | Allowances included in the amount; arrears; special scales (health, academic, judiciary); a newly approved salary review. |
| Requirements | FR-050, FR-053, DATA-011 |

#### DR-013 NEAR_DUPLICATE_NAME: Similar names plus a shared attribute

| Attribute | Detail |
|---|---|
| Origin | Proposed (the reference README claims name-similarity scoring; none is implemented) |
| Data required | `name`; at least one of `date_of_birth`, `bank_account`, `phone`, `address` |
| Logic | Normalised name similarity ≥ threshold (e.g. Jaro-Winkler 0.92, token order ignored) AND at least one other attribute matches. Name alone never fires |
| Severity / weight | Medium; weight 20 [ASSUMPTION] |
| False-positive considerations | Common names: the reference synthetic file has only 168 distinct names in 10,000 rows; transliteration variants; relatives. |
| Requirements | FR-053 |

#### DR-014 SHARED_ADDRESS: Many records at one address

| Attribute | Detail |
|---|---|
| Origin | Proposed |
| Data required | `address` (HR master) |
| Logic | N or more records (default 4 [ASSUMPTION]) share a normalised residential address |
| Severity / weight | Low; weight 10 [ASSUMPTION] |
| False-positive considerations | Staff quarters, barracks, hostels, family homes, an office address used as the home address. |
| Requirements | FR-050, FR-053 |

#### DR-015 ABNORMAL_PAY_CHANGE: Unexplained change between periods

| Attribute | Detail |
|---|---|
| Origin | Proposed |
| Data required | Two or more consecutive payroll periods; grade from HR |
| Logic | Salary changes by more than X% (default 25% [ASSUMPTION]) with no grade or step change; or a record reappears after being absent; or the headcount in one unit jumps by more than Y% |
| Severity / weight | Medium; weight 25 [ASSUMPTION] |
| False-positive considerations | Promotions, arrears, organisation-wide pay reviews, returns from unpaid leave. |
| Requirements | FR-052, FR-053, DATA-008 |

#### DR-016 SERVICE_LIMIT_EXCEEDED: Past retirement age or maximum service

| Attribute | Detail |
|---|---|
| Origin | Proposed |
| Data required | `date_of_birth`, first appointment date (`hire_date`) |
| Logic | Configured age or service limit at the pay period; generic defaults are illustrative and unsourced, with per-deployment overrides |
| Severity / weight | High; illustrative configurable default |
| False-positive considerations | Approved extensions; sectors with higher limits (e.g. teachers, academics, judicial officers); wrong DOB in HR. |
| Requirements | FR-050, FR-053 |

#### DR-017 ACCOUNT_NAME_MISMATCH: Bank account name differs from payroll name

| Attribute | Detail |
|---|---|
| Origin | Proposed (the account lookup exists but is unused: `reference/ghostbuster/backend/app/services/squad_service.py:63-139`) |
| Data required | `name`, `bank_code`, `bank_account`; Squad account lookup |
| Logic | Name similarity between payroll name and bank account name is below the threshold (token-set comparison) |
| Severity / weight | High; weight 40 [ASSUMPTION] |
| False-positive considerations | Name order, initials, maiden or married names, nicknames; lookup failures must be reported as "unknown", not as a mismatch. |
| Requirements | FR-054 |

#### DR-018 DATA_INTEGRITY: Implausible or missing key values

| Attribute | Detail |
|---|---|
| Origin | Proposed (reference silently coerces bad values: `reference/ghostbuster/backend/app/utils/csv_parser.py:56-58`) |
| Data required | All columns |
| Logic | Future employment date; employment before age 16 (needs DOB); zero salary (negative or non-numeric rows are rejected at upload); attendance outside 0–100 |
| Severity / weight | Low; weight 0 (data-quality flag; blocks payout until fixed if salary is invalid) |
| False-positive considerations | Legitimate unusual records must be cleared by a reviewer; most hits are data-entry errors, not fraud. |
| Requirements | FR-002, DATA-004 |


## 8. Data requirements

### 8.1 Current input (Existing)

The reference parser requires `name, ministry, salary, bank_account, bank_name, employment_date`. It accepts optional `biometric_id` and `attendance_rate`, and the sample files add an `id` column (`backend/app/utils/csv_parser.py:9-21`).

Profile of the reference synthetic file (10,000 rows), with values summarised, not copied:

- 10 ministries;
- 5 banks;
- monthly salaries from about ₦80,000 to ₦1,500,000 (median about ₦292,000);
- 10-digit account numbers;
- employment dates from 2016 to 2026;
- attendance from 85% to 100%;
- 312 rows without a biometric ID.

Only 168 distinct names occur across 10,000 rows, so the data cannot support name-based rules (DR-013).

### 8.2 Requirements

| ID | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|
| DATA-001 | Required payroll columns | Payroll CSV must contain employee ID, name, bank name or code, account number, salary and department. | Must | P3 | Approved |
| DATA-002 | Optional payroll columns | NIN, BVN, DOB, grade/step, employment status, exit date, address and phone are optional. Other rule inputs such as biometric_id, attendance_rate and hire_date are optional; rules needing absent fields are skipped and reported. | Must | P3 | Proposed |
| DATA-003 | Formats | UTF-8 CSV with header; salary = gross monthly pay in naira (number); bank_account = 10-digit NUBAN kept as text (leading zeros); pay period = YYYY-MM; optional attendance_rate 0-100. | Must | P3 | Proposed |
| DATA-004 | No silent defaults | Missing optional values are stored as NULL; invalid required values reject the row (reported by row number); data-quality counts shown per upload. | Must | P3 | Proposed |
| DATA-005 | Synthetic data with ground truth | Repository holds only generated data: obviously fake names and reserved-range accounts, with seeded ghost workers per rule and a separate ground-truth label file. | Must | P2 | In Progress |
| DATA-006 | HR master data | Optional extended HR fields include NIN, BVN, DOB, grade/step, employment status, hire/exit dates, address and phone; only available fields are used by their rules. | Should | P8 | Proposed |
| DATA-007 | Attendance register | Optional employee_ref or biometric_id, period, days_expected, days_present and last_clock_in; attendance rules skip gracefully when absent. | Should | P8 | Proposed |
| DATA-008 | Pay period | Each monthly payroll upload declares its pay period (YYYY-MM). | Must | P3 | Approved |
| DATA-009 | Bank code table | `banks` table with code, name and active; seed all banks from a current CBN/NIBSS list verified against an official source before use. Unknown or inactive codes are warnings, not rejected rows. Add payout_supported only if payouts return. | Must | P3 | Approved |
| DATA-010 | Data minimisation | Only collect columns used by an enabled rule or the MVP approved/blocked export; ignore and do not store other columns. | Should | P3 | Proposed |
| DATA-011 | Salary scale table | Grade level and step salary bands for the organisation's salary structure. | Could | P8 | Proposed |

### 8.3 Sources

| Source | Content | Phase | Provider |
|---|---|---|---|
| Payroll export (CSV) | One row per payee per monthly pay run; gross monthly salary | P3 | Payroll Officer |
| Bank code table | Bank codes, names and active status from a verified current CBN/NIBSS list | P3 | Maintained in repo |
| HR master export | Identity, grade, status, dates, contacts | P8 | HR Officer |
| Attendance / biometric register | Presence per period | P8 | HR or facilities |
| Salary scale | Grade and step bands | P8 | Client HR / finance |

## 9. Non-functional requirements

| ID | Area | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|---|
| NFR-001 | Security | Authenticated API | All MVP endpoints except / and /api/health require a valid user token; CORS limited to ALLOWED_ORIGINS. Any future signed payout webhook is outside the MVP. | Must | P3 | In Progress |
| NFR-002 | Security | Least-privilege database access | RLS enabled on all tables with no browser-role grants; only the backend (service role) reads data. | Must | P1 | In Progress |
| NFR-003 | Privacy | Mask bank account numbers | Full account numbers are used only by backend processing; UI, API responses, exports, logs and audit records show ******1234. | Must | P2 | Approved |
| NFR-004 | Privacy | No personal data in logs or errors | Logs and error responses contain ids, row numbers, counts and error_id only. | Must | P1 | In Progress |
| NFR-005 | Auditability | Append-only audit log | audit_log rejects UPDATE, DELETE and TRUNCATE, including from the service role. | Must | P1 | In Progress |
| NFR-006 | Safety | No MVP money movement | Gotcha does not execute payments in the MVP; any future payout capability is sandbox-only. MOCK_SQUAD remains true by default. | Must | P1 | In Progress |
| NFR-007 | Performance | Analysis time | Detection core scores 50,000 rows in under 10 s; a 10,000-row upload completes end to end in under 60 s on the free-tier host. | Should | P3 | Proposed |
| NFR-008 | Scalability | Bounded payloads | No endpoint returns more than 500 employee rows; uploads up to 50,000 rows supported. | Must | P3 | Approved |
| NFR-009 | Reliability | Jobs survive restarts | Uploads never stay in processing forever: expired leases are re-queued; failed after max attempts with a generic error. | Must | P3 | Approved |
| NFR-010 | Explainability | Explainable scores | The score of any record can be reproduced from its listed rules and the stored RuleConfig version. | Must | P4 | Approved |
| NFR-011 | Security | Rate limits | Per user: uploads 5/min; any future sandbox payout endpoints 3/min. | Should | P3 | Approved |
| NFR-012 | Compliance | NDPA 2023 compliance basics | Interim assumption: Gotcha is a data processor. No real personal data before legal advice and a data processing agreement; this is not legal advice. | Must | P9 | Proposed |
| NFR-013 | Compliance | Data retention and deletion | Interim: data is kept until deployment deletion; deletion requests are handled manually. Revisit retention with legal advice before a real pilot. | Should | P9 | Proposed |
| NFR-014 | Maintainability | Automated tests and CI | Domain logic and guards covered by pytest; CI runs pytest, ruff, frontend lint, tests and build on every PR. | Must | P7 | Approved |
| NFR-015 | Deployability | Documented free-tier deployment | DEPLOY.md describes frontend, Render backend and Supabase setup on free tiers, first admin and free-tier caveats. | Must | P7 | Approved |
| NFR-016 | Usability | Accessible main flows | Upload, results and cases flows meet WCAG 2.1 AA (contrast, keyboard, labels). | Should | P4 | Proposed |
| NFR-017 | Observability | Traceable errors and health | Request logs with timing; every 500 carries an error_id matching the log; /api/health reports DB and Squad mode (503 when DB down). | Must | P1 | In Progress |
| NFR-018 | Security | Secrets hygiene | No secrets or real project identifiers in the repo; only .env.example files. | Must | P1 | In Progress |
| NFR-019 | Reproducibility | Versioned rule configuration | Each analysis stores the RuleConfig values and as_of date it used. | Should | P2 | Proposed |
| NFR-020 | Maintainability | Supported runtime versions | Backend runs on a supported Python (3.11+) and pinned, installable dependencies. | Should | P1 | Proposed |

## 10. Reporting and output requirements

### 10.1 Risk scores and alerts

- Each record gets a score (0–100), a classification, the list of triggered rules and red flags with masked evidence (FR-011, FR-012).
- Each upload gets a summary with these figures (FR-014):
    - totals;
    - classification counts;
    - per-rule breakdown;
    - per-department flagged rate;
    - HIGH_RISK estimated annual exposure;
    - REVIEW_REQUIRED estimated annual exposure.
- **Estimated annual exposure (DEC-024):** for each risk class separately, sum gross monthly salaries and multiply by 12. Do not apply a salary cap or call the figures losses.
- **Alerts:** show upload and case status in-app. Email notifications are out of MVP (DEC-027).

### 10.2 Investigation workflow

| Review status | Meaning | Set by | Payee-list effect |
|---|---|---|---|
| OPEN | Flagged, not yet reviewed (default) | System | Blocked |
| CONFIRMED_GHOST | Reviewer confirms the record is illegitimate | `auditor` | Blocked |
| CLEARED | Reviewer found a legitimate explanation | `auditor` | Approved |
| ESCALATED | Needs senior or HR investigation | `auditor`, routed to an `approver` with a mandatory note | Blocked |

Every change needs a note and writes an audit row (FR-024, FR-044). No turnaround target or evidence workflow is specified for ESCALATED cases (DEC-027).

### 10.3 Deferred payout scope

FR-030 to FR-034 are deferred from the MVP. FR-035 (bank list) stays in the MVP as reference data (DEC-026). If payout work returns, it is sandbox-only (DEC-029).

### 10.4 Audit trail

The append-only `audit_log` records, for each action, the actor, action, target, and before and after values (changed fields only, masked). MVP actions covered: upload created, employee reviewed and role granted (FR-044, NFR-005).

### 10.5 Exports and reports

- MVP: CSV export of filtered cases with masked accounts (FR-026).
- P9: per-upload audit report in PDF and CSV, and detection-quality metrics per rule (FR-060, FR-061).

## 11. Assumptions, constraints, dependencies and risks

### 11.1 Assumptions

| ID | Assumption | Question |
|---|---|---|
| A-1 | First pitch target is federal and state Nigerian MDAs; the product remains employer-agnostic with generic CSV upload | DEC-023 |
| A-2 | One upload is one monthly pay run; salary is gross monthly pay and each upload has a pay period | DEC-026 |
| A-3 | Payroll Officers and Auditors share the `auditor` role; separate uploader and viewer roles are deferred | DEC-009, Q-010 |
| A-4 | One Supabase project for dev/demo and one per client later; multi-tenancy is a later re-architecture | DEC-016 |
| A-5 | The client controls payment; Gotcha exports an approved/blocked payee list and does not move money in the MVP | DEC-029 |
| A-6 | Performance and quality targets in Section 2 remain proposed starting points | Proposed |
| A-7 | Optional HR and attendance data is used only when supplied; dependent rules degrade gracefully | DEC-017, DEC-026 |
| A-8 | Salary and retirement-rule defaults are generic, configurable, illustrative and unsourced | DEC-028 |

### 11.2 Constraints

- Two-person team. The MVP is built one step per session, tracked in Linear (PRO-5 to PRO-11).
- The pilot must run on free tiers (Vercel or Netlify, Render, Supabase free), which may sleep and throttle (BR-010, DEC-031).
- The stack is fixed for the MVP: FastAPI, Supabase and Next.js 16 (DEC-001).
- Payroll is personal data under the NDPA 2023. No real personal data may be processed before legal advice and a data processing agreement are in place (DEC-025).

### 11.3 Dependencies

- Supabase (database and auth).
- Client data exports.
- Legal or DPO advice and a data processing agreement before real personal data.
- Next.js 16 documentation (the reference warns of breaking changes: `frontend/AGENTS.md`).

### 11.4 Top risks

The full register is `docs/risk_register.md`.

| ID | Risk | Rating |
|---|---|---|
| RISK-001 | False flags delay or stop legitimate salaries | High |
| RISK-002 | Unauthorised or duplicate money movement | High |
| RISK-003 | Personal data breach | High |
| RISK-004 | Rules tuned to synthetic data fail on real payrolls | High |
| RISK-005 | No access to real or realistic data for validation | High |
| RISK-006 | Clients cannot supply the fields the extended rules need | Medium |

## 12. Glossary

The full glossary is in `docs/glossary.md`.

| Term | Meaning |
|---|---|
| Ghost worker | A payroll record paid for a person who does not exist, has left, or does not work. |
| Upload | One payroll file submitted for analysis; also the analysis job. |
| Rule (DR) | A named check that raises a red flag when its condition holds. |
| Red flag | One rule hit on one record, with severity, description and evidence. |
| Fraud score | 0–100 sum of rule weights plus combo bonus. |
| Classification | VERIFIED, REVIEW_REQUIRED or HIGH_RISK, using deployment-specific RuleConfig thresholds. |
| Flagged | Classification other than VERIFIED. |
| Review status | Human decision on a record: OPEN, CONFIRMED_GHOST, CLEARED, ESCALATED. |
| Maker-checker | Control where the person who prepares or clears an item cannot also approve or release it; payout safeguards apply only if sandbox payouts return (DEC-029). |
| NUBAN | Nigeria Uniform Bank Account Number (10 digits). |
| NIN / BVN | National Identification Number / Bank Verification Number. |
| MDA | Ministry, department or agency. |
| Squad | Payment provider integrated by the reference; payout integration is outside the MVP (DEC-029). |
| Mock mode | MOCK_SQUAD=true: Squad calls are simulated; no money moves. |
| NDPA | Nigeria Data Protection Act 2023. |

## 13. Traceability matrix

Each business requirement traces to the requirements that deliver it (rows in `docs/requirements.csv`), the detection rules involved and the phases.

| BR | Business requirement | Delivered by | Rules | Phases |
|---|---|---|---|---|
| BR-001 | Detect likely ghost-worker records before payment | FR-001, FR-002, FR-003, FR-004, FR-005, FR-010, FR-012, FR-014, FR-006, FR-013, FR-015, FR-020, FR-021, FR-022, NFR-007, NFR-008, DATA-001, DATA-002, DATA-003, DATA-004 | DR-001, DR-002, DR-003, DR-004, DR-005, DR-018 | P2, P3, P4 |
| BR-002 | Explain every flag | FR-011, FR-023, NFR-010 | DR-001, DR-002, DR-003, DR-004, DR-005 | P2, P4 |
| BR-003 | Record human review decisions | FR-023, FR-024, NFR-016 | – | P4, P5 |
| BR-004 | Produce an approved/blocked payee list | FR-024, FR-026, FR-042 | – | P5 |
| BR-005 | Quantify financial exposure | FR-014, FR-020 | – | P2, P4 |
| BR-006 | Protect payroll personal data | FR-040, FR-041, FR-042, NFR-001, NFR-002, NFR-003, NFR-004, NFR-012, NFR-011, NFR-013, NFR-018, FR-043, DATA-010 | – | P1, P2, P3, P4, P7, P9 |
| BR-007 | Keep a tamper-resistant audit trail | FR-044, FR-045, NFR-005 | – | P1, P3, P9 |
| BR-008 | Reveal networks of linked suspicious records | FR-025 | DR-002, DR-004 | P5 |
| BR-009 | Provide reports for management and auditors | FR-026, FR-060, FR-063 | – | P5, P9 |
| BR-010 | Run a pilot on free-tier infrastructure | FR-004, NFR-009, NFR-014, NFR-015, NFR-017, NFR-020 | – | P1, P3, P7 |
| BR-011 | Use richer HR and attendance data | FR-050, FR-051, FR-052, FR-053, FR-054, DATA-006, DATA-007, DATA-008, DATA-011 | DR-006, DR-007, DR-008, DR-009, DR-010, DR-011, DR-012, DR-013, DR-014, DR-015, DR-016, DR-017, DR-018 | P8 |
| BR-012 | Configurable detection thresholds | FR-010, FR-062, NFR-019 | DR-001, DR-002, DR-003, DR-004, DR-005 | P2, P9 |
| BR-013 | Measure detection quality | FR-061, DATA-005 | DR-001, DR-002, DR-003, DR-004, DR-005 | P2, P9 |
