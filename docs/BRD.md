# Business Requirements Document: Gotcha, Ghost Worker Detection

| | |
|---|---|
| **Document** | Business Requirements Document (BRD) |
| **Product** | Gotcha (working name, see Q-015): payroll ghost-worker detection and payment control |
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
4. releases payment only to verified or cleared records, under maker-checker control;
5. keeps a tamper-resistant audit trail.

The tool supports decisions; it does not make them. No salary is stopped permanently without a human decision. Flagged records are held out of the payout batch until a reviewer clears them.

### 1.3 Where we are

An earlier hackathon version (GhostBuster) works as a demo but has fake and broken features (Section 5). The founders approved a clean rebuild on the same stack on 2026-12-02, in seven build steps (Phases P1 to P7, tracked as Linear issues PRO-5 to PRO-11). Phase P1 (repository skeleton, database schema, backend shell) is committed. This BRD also proposes two further phases: P8 adds data sources and detection rules, and P9 prepares for a pilot.

## 2. Business objectives and success criteria

| ID | Objective | Measure of success | Target | Origin |
|---|---|---|---|---|
| OBJ-1 | Find ghost workers before payment | Recall of seeded ghost records on the synthetic benchmark (DATA-005), per implemented rule | ≥ 95% | Proposed [ASSUMPTION] |
| OBJ-2 | Keep false positives manageable | Share of HIGH_RISK records confirmed by reviewers (pilot), and precision on the benchmark | ≥ 80% on benchmark; pilot value tracked by FR-061 | Proposed [ASSUMPTION] |
| OBJ-3 | Be fast enough to run every pay cycle | Time from upload to results for 10,000 rows on the free-tier stack | < 60 s (NFR-007) | Proposed [ASSUMPTION]; reference claims 30 s, unmeasured |
| OBJ-4 | Never pay a suspicious record by accident | Payouts to OPEN flagged records; payouts executed without maker-checker | 0; 0 | Approved |
| OBJ-5 | Be fully auditable | State-changing actions with an audit_log row | 100% | Approved |
| OBJ-6 | Protect personal data | Full account numbers found outside the payout executor by the automated scan | 0 | Approved |
| OBJ-7 | Prove value in a pilot | Organisations completing a full upload, review and payout cycle with real or realistic anonymised data | ≥ 1 | Proposed [ASSUMPTION]; depends on Q-001, Q-002 |

## 3. Scope

### 3.1 In scope: MVP rebuild (P1–P7, Approved)

- Payroll CSV upload with validation, size and row limits (FR-001 to FR-006).
- Baseline detection rules DR-001 to DR-005, scoring and classification (FR-010 to FR-015).
- Results dashboard, case list, case detail, CSV export (FR-020 to FR-026).
- Persisted review workflow and real network graph (FR-024, FR-025).
- Guarded payouts through Squad, mock mode by default (FR-030 to FR-035).
- Sign-in, role-based access, append-only audit log (FR-040 to FR-044).
- Free-tier deployment, CI and documentation (NFR-014, NFR-015).

### 3.2 In scope: later phases (Proposed)

- **P8, extended data and detection.** HR master file, attendance register, pay periods, rules DR-006 to DR-018, bank account name check (FR-050 to FR-054).
- **P9, pilot readiness.** Per-upload audit report, detection-quality metrics, rule configuration UI, notifications, NDPA documents, retention (FR-060 to FR-063, NFR-012, NFR-013).

### 3.3 Out of scope

| Item | Reason |
|---|---|
| Direct integration with IPPIS, HRIS or ERP systems | File-based exchange first; APIs depend on client access (Q-003). |
| Machine-learning models | No labelled data yet; rules are explainable (DEC-002). Revisit after the pilot produces review outcomes. |
| Biometric capture or physical headcount tooling | Hardware and field operations; Gotcha consumes their outputs. |
| Payroll calculation (tax, pension, deductions) | Gotcha checks payroll; it does not compute it. |
| Multi-tenant SaaS and billing | One organisation per deployment for the MVP (DEC-016, Proposed). |
| Multi-currency, mobile apps | Not needed for the target context. |
| Automatic permanent salary stoppage | Humans decide; the system only holds records out of a payout batch. |

### 3.4 Boundaries

- Input is files exported by the client; output is decisions, reports and (optionally) Squad payouts.
- Gotcha never edits the client's source payroll or HR systems.
- Squad is the only payment rail (DEC-004). If Gotcha stops at producing an approved payee list instead (Q-004), the payout features (FR-030 to FR-035) move out of scope.

## 4. Stakeholders and user personas

### 4.1 Stakeholders

| Stakeholder | Interest | Involvement |
|---|---|---|
| Founders (2) | Build and sell the product | Product and technical owners; answer the open questions |
| Client executive sponsor (e.g. Accountant-General, CFO, Permanent Secretary) [ASSUMPTION] | Reduce losses, pass audits | Sponsors the pilot, receives reports |
| Data Protection Officer of the client | NDPA compliance | Approves DPIA, retention, access |
| Internal and external auditors | Evidence of controls | Consume reports and the audit trail |
| Employees on the payroll | Fair treatment, privacy | Data subjects; must not lose salary through a false flag without review |
| Squad (payment provider) | Correct API use | Payout rail, webhooks |
| Supabase and hosting providers | – | Data processors (Q-009) |

### 4.2 Personas and roles

System roles come from the `user_roles` table (`auditor`, `approver`, `admin`). Existing: `supabase/migrations/0001_init.sql`.

| Persona | Goals | Main tasks | System role |
|---|---|---|---|
| Payroll Officer | Get the month's payroll checked quickly | Upload payroll file, watch status, fix validation errors | `auditor` [ASSUMPTION, Q-010] |
| Internal Auditor / Investigator | Decide which flags are real | Work the case queue, read evidence, set review status with notes, escalate | `auditor` |
| Payment Approver (finance controller) | Release only legitimate salaries | Preview payout, check totals and issues, execute; cannot approve own work | `approver` |
| HR Officer | Keep staff records right | Supply HR master data (P8), confirm employment status during investigations | none in MVP |
| System Administrator | Keep access correct | Grant and revoke roles, configure rules (P9) | `admin` |
| Executive viewer | See exposure and trends | Read dashboards and reports | none in MVP; possible read-only role (Q-010) |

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

**Kept for the rebuild (Approved).** The stack, rule logic and weights (for parity), the Squad client pattern (timeouts, 424 then requery), paginated Supabase reads, the error handler with `error_id`, the visual theme and the layout components. See `docs/implementation_plan.md` §8 for the reuse strategy and `docs/Gap_analysis.md` for all gaps.

## 6. Business and functional requirements

### 6.1 Business requirements

| ID | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|
| BR-001 | Detect likely ghost-worker records before payment | The organisation can submit a payroll file and receive, before salaries are paid, a list of records that show signs of being ghost workers. | Must | P2 | Approved |
| BR-002 | Explain every flag | Each flag states which rule fired and the evidence, so a reviewer can verify it without reading code. | Must | P2 | Approved |
| BR-003 | Record human review decisions | Flagged records are investigated by a person, whose decision (confirmed ghost, cleared, escalated) is stored with the reviewer, time and note. | Must | P5 | Approved |
| BR-004 | Pay only verified or cleared staff, under segregation of duties | Salaries go only to records classified VERIFIED or cleared by a reviewer, and the person releasing payment is not the person who uploaded or cleared them. | Must | P6 | Approved |
| BR-005 | Quantify financial exposure | Management sees an estimate of the annual payroll cost of flagged records. | Should | P2 | Approved |
| BR-006 | Protect payroll personal data | Payroll data is personal data under Nigeria's Data Protection Act 2023; the system limits who sees it, masks bank details and never leaks it to logs. | Must | P3 | Approved |
| BR-007 | Keep a tamper-resistant audit trail | Every upload, review decision and payout action is recorded with who, what and when, and cannot be edited. | Must | P3 | Approved |
| BR-008 | Reveal networks of linked suspicious records | Investigators see groups of records linked by shared bank accounts or biometric IDs (possible fraud rings). | Should | P5 | Approved |
| BR-009 | Provide reports for management and auditors | Stakeholders can export findings and decisions for an upload in a form fit for an audit file. | Should | P9 | Proposed |
| BR-010 | Run a pilot on free-tier infrastructure | The pilot runs on free tiers (Vercel/Netlify, Render or Cloud Run, Supabase free) without losing work when hosts sleep. | Should | P7 | Approved |
| BR-011 | Use richer HR and attendance data | Detection extends beyond one payroll file to HR master data, attendance registers and payroll history, enabling termination, HR-match, identity and change rules. | Should | P8 | Proposed |
| BR-012 | Configurable detection thresholds | Thresholds and weights (e.g. salary limits, shared-account count) can be tuned per organisation without code changes. | Should | P2 | Approved |
| BR-013 | Measure detection quality | The team can see, per rule, how often flags were confirmed or cleared, to tune rules and reduce false positives. | Should | P9 | Proposed |

### 6.2 Functional requirements

Acceptance criteria for each requirement are in `docs/requirements.csv`; this table gives the description, priority (MoSCoW) and phase.

| ID | Area | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|---|
| FR-001 | Ingestion | Upload payroll CSV | Signed-in auditors upload a CSV payroll file. Files over MAX_UPLOAD_MB (default 10 MB) are rejected while streaming; files over 50,000 data rows are rejected. | Must | P3 | Approved |
| FR-002 | Ingestion | Validate columns and values | The parser checks required columns and value types and reports problems by row number and column name only, never cell values. | Must | P3 | Approved |
| FR-003 | Ingestion | Resolve bank codes | Accept a bank_code column, or map bank_name to a bank code via the bank table; reject unknown banks with row numbers. | Must | P3 | Approved |
| FR-004 | Ingestion | Durable, idempotent analysis job | Employee rows are stored before analysis starts; the job claims the upload with a lease, can be re-run safely, is re-queued when its lease expires, and fails after JOB_MAX_ATTEMPTS. | Must | P3 | Approved |
| FR-005 | Ingestion | Upload status and history | Users can see the status of an upload (queued, processing, completed, failed, attempt count) and a list of recent uploads. | Must | P3 | Approved |
| FR-006 | Ingestion | Published CSV template matching the parser | The upload page lists the exact accepted columns and offers a downloadable synthetic sample that passes validation. | Must | P4 | Proposed |
| FR-010 | Detection | Run baseline rules DR-001 to DR-005 | Implement the four scored rules and the informational attendance rule with the reference weights, combo bonus and thresholds, held in a RuleConfig object. | Must | P2 | Approved |
| FR-011 | Detection | Flags carry rule IDs | Every red flag includes rule code, severity, description and masked evidence; each employee stores the list of triggered rules. | Must | P2 | Approved |
| FR-012 | Detection | Score and classify | Score = sum of weights of triggered rules + combo bonus (20 when 2 or more scored rules fire), capped at 100. Score >= 50 is HIGH_RISK, >= 25 REVIEW_REQUIRED, else VERIFIED. | Must | P2 | Approved |
| FR-013 | Detection | Single as_of date per run | Tenure-based logic uses one as_of date passed into the run and stored with the result, not the wall clock per row. | Must | P2 | Approved |
| FR-014 | Detection | Analysis summary | Each run stores totals, classification counts, per-rule breakdown, per-ministry breakdown, estimated loss and duration. | Must | P2 | Approved |
| FR-015 | Detection | Deterministic, pure detection module | Detection is a pure function of rows + RuleConfig + as_of (no I/O, no randomness), vectorised for 50,000 rows. | Must | P2 | Approved |
| FR-020 | Results | Results dashboard | Show summary cards, rule breakdown chart, per-ministry flagged-rate chart and a server-paginated flagged table for an upload. | Must | P4 | Approved |
| FR-021 | Results | One definition of flagged | Flagged means classification is not VERIFIED, everywhere: API counts, dashboard, cases list and exports. | Must | P4 | Approved |
| FR-022 | Results | Server-side employee list | List employees by upload with filters (classification, rule, review status), sort and pagination done in the database. | Must | P3 | Approved |
| FR-023 | Investigation | Case detail | Show one employee's masked details, score breakdown by rule, flags with evidence, linked records and review history. | Must | P4 | Approved |
| FR-024 | Investigation | Review actions | Reviewers set review status (OPEN, CONFIRMED_GHOST, CLEARED, ESCALATED) with a note; the change is persisted and audited. | Must | P5 | Approved |
| FR-025 | Investigation | Network graph from real data | Build graph of flagged employees linked by shared account or biometric ID, with connected-component ids; clicking a node opens the case. | Should | P5 | Approved |
| FR-026 | Reporting | Export filtered cases | Export the current filtered case list as CSV with masked account numbers. | Should | P4 | Approved |
| FR-030 | Payouts | Payout preview | Approvers request a preview: eligible = VERIFIED or CLEARED and not already paid; the preview stores ids, total and hash and expires after 15 minutes. | Must | P6 | Approved |
| FR-031 | Payouts | Guarded payout execution | Execution requires a valid, unexpired, unconsumed preview with matching hash; executor is not the uploader nor the reviewer who cleared any included record; total <= MAX_PAYOUT_TOTAL_NAIRA; live calls only when MOCK_SQUAD=false. | Must | P6 | Approved |
| FR-032 | Payouts | Idempotent payouts | A payout row (pending) with a deterministic reference is written before calling Squad; one payout per employee per upload. | Must | P6 | Approved |
| FR-033 | Payouts | Requery pending payouts | Pending payouts are re-queried via Squad requery on demand and at startup. | Must | P6 | Approved |
| FR-034 | Payouts | Squad webhook | Accept Squad transaction webhooks, verify the signature with SQUAD_WEBHOOK_SECRET, update payout status and audit. | Should | P6 | Approved |
| FR-035 | Payouts | Bank list | Expose supported banks and codes for validation and UI. | Should | P3 | Approved |
| FR-040 | Access | Sign-in | Users sign in with Supabase Auth (email magic link); unauthenticated users are redirected to login. | Must | P4 | Approved |
| FR-041 | Access | Token verification | Backend verifies Supabase access tokens via JWKS (ES256/RS256) by default, or HS256 with SUPABASE_JWT_SECRET for legacy projects; checks aud, exp, iss. | Must | P3 | Approved |
| FR-042 | Access | Role-based access | Roles auditor, approver, admin from user_roles, looked up per request with ~60 s cache; payouts need approver. | Must | P3 | Approved |
| FR-043 | Access | Role administration | Admins grant and revoke roles; users cannot grant themselves roles. | Should | P7 | Approved |
| FR-044 | Audit | Audit log writer | record(actor, action, target, before, after) is called for upload.created, employee.reviewed, payout.previewed, payout.executed, payout.status_changed, role.granted. | Must | P3 | Approved |
| FR-045 | Audit | Audit log viewer | Admins and auditors can browse and filter the audit log in the UI. | Could | P9 | Proposed |
| FR-050 | Extended data | Ingest HR master file | Upload an HR staff list (employee_ref, NIN, DOB, grade, step, status, hire/exit dates, phone, address) linked to a payroll upload. | Should | P8 | Proposed |
| FR-051 | Extended data | Ingest attendance register | Upload per-period attendance or biometric clock-in summaries keyed by employee_ref or biometric_id. | Should | P8 | Proposed |
| FR-052 | Extended data | Payroll periods and history | Each upload is tagged with a pay period; consecutive periods for the same organisation can be compared. | Should | P8 | Proposed |
| FR-053 | Extended data | Extended rules | Implement DR-006 to DR-018 in the detection module, each enabled only when its required columns are present; report skipped rules. | Should | P8 | Proposed |
| FR-054 | Extended data | Bank account name enquiry | Before payout, look up the account name via Squad and compare with the payroll name. | Should | P8 | Proposed |
| FR-060 | Reporting | Per-upload audit report | Generate a downloadable report (PDF and CSV) per upload: summary, flagged cases, decisions, reviewers, payouts. | Should | P9 | Proposed |
| FR-061 | Reporting | Detection quality metrics | Per rule: flags raised, confirmed, cleared, escalated; precision estimate from reviewed cases. | Should | P9 | Proposed |
| FR-062 | Configuration | Rule configuration by admin | Admins view and change rule thresholds and weights; each change is versioned and audited. | Could | P9 | Proposed |
| FR-063 | Reporting | Completion notifications | Notify the uploader (email) when an analysis completes or fails. | Could | P9 | Proposed |

## 7. Detection rules catalogue

### 7.1 Scoring model (Existing, kept for parity: DEC-003)

- Each scored rule adds its weight: DR-001 = 50, DR-002 = 40, DR-003 = 30, DR-004 = 45.
- **Combo bonus:** +20 when two or more scored rules fire on the same record.
- The score is capped at 100.
- **Classification:** score ≥ 50 is `HIGH_RISK`, score ≥ 25 is `REVIEW_REQUIRED`, otherwise `VERIFIED`. "Flagged" means not `VERIFIED` (FR-021).
- DR-005 adds a red flag but no score (DEC-018, Proposed).
- Weights for DR-006 to DR-018 are Proposed starting points in `docs/detection_rules.md`. They are to be calibrated in P9 against review outcomes (FR-061).
- Every rule's thresholds live in configuration (BR-012) and are stored with each result (NFR-019).

### 7.2 Rule summary

| ID | Code | Name | Status | Severity | Weight | Phase |
|---|---|---|---|---|---|---|
| DR-001 | GHOST_WORKER | Missing biometric with near-perfect attendance | Existing | High | 50 | P2 |
| DR-002 | DUPLICATE_IDENTITY | Biometric ID shared by several records | Existing | High | 40 | P2 |
| DR-003 | SALARY_ANOMALY | Salary above range, or high salary with short tenure | Existing | Medium | 30 | P2 |
| DR-004 | SHARED_ACCOUNT | Bank account receives 5 or more salaries | Existing | High | 45 | P2 |
| DR-005 | ATTENDANCE_ANOMALY | Attendance statistically improbable | Existing (flag only) | Medium | 0 | P2 |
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
| Severity / weight | High; weight 50 (fires alone gives HIGH_RISK) |
| False-positive considerations | New hires not yet enrolled; enrolment backlog or lost biometric data after a system migration; attendance taken from manual registers that default to 100%. Current behaviour: a missing `attendance_rate` is replaced by 95.0, so the rule silently never fires (DATA-004). |
| Requirements | FR-010, FR-011, FR-012, DATA-002 |

#### DR-002 DUPLICATE_IDENTITY: Biometric ID shared by several records

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:11-13`, `:53-61` |
| Data required | `biometric_id` |
| Logic | The same non-empty `biometric_id` appears on 2 or more records in the upload |
| Severity / weight | High; weight 40 (REVIEW_REQUIRED alone) |
| False-positive considerations | Placeholder values (`0`, `N/A`, `PENDING`) must be treated as empty; a data-entry slip copies an ID; a legitimate re-hire appears twice in one file. All records in the group get flagged, including the genuine one. |
| Requirements | FR-010, FR-025 |

#### DR-003 SALARY_ANOMALY: Salary above range, or high salary with short tenure

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:15-18`, `:63-78` |
| Data required | `salary`, `employment_date`, as-of date |
| Logic | `salary` > 800,000 OR (`salary` > 600,000 AND days since `employment_date` < 365) |
| Severity / weight | Medium; weight 30 (REVIEW_REQUIRED alone) |
| False-positive considerations | Thresholds are hardcoded and unsourced ("civil service range"); senior grades, special salary scales, arrears or back-pay paid in one month. Proposed replacement in P8: DR-012, using the grade table. |
| Requirements | FR-010, FR-013, Q-020 |

#### DR-004 SHARED_ACCOUNT: Bank account receives 5 or more salaries

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:20-22`, `:80-87` |
| Data required | `bank_account` (and `bank_code` in rebuild) |
| Logic | The same `bank_account` appears on 5 or more records. Proposed: key on (`bank_code`, `bank_account`), because the same NUBAN at two banks is two different accounts |
| Severity / weight | High; weight 45 (REVIEW_REQUIRED alone: see GAP-015) |
| False-positive considerations | Very rare legitimately: salary-loan or cooperative collection accounts, if the payroll pays them directly. Payroll files that list a deduction account in place of the salary account. |
| Requirements | FR-010, FR-025, Q-006 |

#### DR-005 ATTENDANCE_ANOMALY: Attendance statistically improbable

| Attribute | Detail |
|---|---|
| Origin | Existing: `reference/ghostbuster/backend/app/services/fraud_detector.py:89-95` (flag only; no score) |
| Data required | `attendance_rate` |
| Logic | `attendance_rate` > 99.5. The flag is only attached to records already flagged by another rule |
| Severity / weight | Medium; weight 0 (informational, DEC-018) |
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
| Logic | Age ≥ 60 or service ≥ 35 years at the pay period [ASSUMPTION, Q-020], with sector overrides in config |
| Severity / weight | High; weight 40 [ASSUMPTION] |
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
| DATA-001 | Required payroll columns | Payroll CSV must contain name, ministry, salary, bank_account, employment_date, and bank_name or bank_code. | Must | P3 | Approved |
| DATA-002 | Optional payroll columns | Optional: id (stored as employee_ref), biometric_id, attendance_rate. Rules needing a missing optional column are skipped and reported. | Must | P3 | Proposed |
| DATA-003 | Formats | UTF-8 CSV with header; salary = monthly amount in naira (number); bank_account = 10-digit NUBAN kept as text (leading zeros); employment_date = ISO YYYY-MM-DD; attendance_rate 0-100. | Must | P3 | Proposed |
| DATA-004 | No silent defaults | Missing optional values are stored as NULL; invalid required values reject the row (reported by row number); data-quality counts shown per upload. | Must | P3 | Proposed |
| DATA-005 | Synthetic data with ground truth | Repository holds only generated data: obviously fake names and reserved-range accounts, with seeded ghost workers per rule and a separate ground-truth label file. | Must | P2 | In Progress |
| DATA-006 | HR master data | employee_ref, NIN, BVN [optional], date_of_birth, grade_level, step, employment_status, hire_date, exit_date, exit_reason, phone, email, address, ministry/department. | Should | P8 | Proposed |
| DATA-007 | Attendance register | employee_ref or biometric_id, period, days_expected, days_present, last_clock_in. | Should | P8 | Proposed |
| DATA-008 | Pay period | Each payroll upload declares its pay period (YYYY-MM) and organisation. | Should | P8 | Proposed |
| DATA-009 | Bank code table | Maintained table of bank names, aliases and CBN/NIBSS codes used by Squad. | Must | P3 | Approved |
| DATA-010 | Data minimisation | Only collect columns used by an enabled rule or by payment; ignore and do not store other columns. | Should | P3 | Proposed |
| DATA-011 | Salary scale table | Grade level and step salary bands for the organisation's salary structure. | Could | P8 | Proposed |

### 8.3 Sources

| Source | Content | Phase | Provider |
|---|---|---|---|
| Payroll export (CSV) | One row per payee per pay run | P3 | Payroll Officer |
| Bank code table | Bank names, aliases, codes | P3 | Maintained in repo |
| Squad account lookup | Account holder name | P8 | Squad API |
| HR master export | Identity, grade, status, dates, contacts | P8 | HR Officer |
| Attendance / biometric register | Presence per period | P8 | HR or facilities |
| Salary scale | Grade and step bands | P8 | Client HR / finance |

## 9. Non-functional requirements

| ID | Area | Requirement | Description | Priority | Phase | Status |
|---|---|---|---|---|---|---|
| NFR-001 | Security | Authenticated API | All endpoints except /, /api/health and the signed Squad webhook require a valid user token; CORS limited to ALLOWED_ORIGINS. | Must | P3 | In Progress |
| NFR-002 | Security | Least-privilege database access | RLS enabled on all tables with no browser-role grants; only the backend (service role) reads data. | Must | P1 | In Progress |
| NFR-003 | Privacy | Mask bank account numbers | Full account numbers are read only inside the payout executor; everywhere else shows ******1234. | Must | P2 | Approved |
| NFR-004 | Privacy | No personal data in logs or errors | Logs and error responses contain ids, row numbers, counts and error_id only. | Must | P1 | In Progress |
| NFR-005 | Auditability | Append-only audit log | audit_log rejects UPDATE, DELETE and TRUNCATE, including from the service role. | Must | P1 | In Progress |
| NFR-006 | Safety | Money-movement safeguards | MOCK_SQUAD defaults to true; payouts capped by MAX_PAYOUT_TOTAL_NAIRA; responses state mock or live mode. | Must | P1 | In Progress |
| NFR-007 | Performance | Analysis time | Detection core scores 50,000 rows in under 10 s; a 10,000-row upload completes end to end in under 60 s on the free-tier host. | Should | P3 | Proposed |
| NFR-008 | Scalability | Bounded payloads | No endpoint returns more than 500 employee rows; uploads up to 50,000 rows supported. | Must | P3 | Approved |
| NFR-009 | Reliability | Jobs survive restarts | Uploads never stay in processing forever: expired leases are re-queued; failed after max attempts with a generic error. | Must | P3 | Approved |
| NFR-010 | Explainability | Explainable scores | The score of any record can be reproduced from its listed rules and the stored RuleConfig version. | Must | P4 | Approved |
| NFR-011 | Security | Rate limits | Per user: uploads 5/min, payout preview/execute 3/min. | Should | P3 | Approved |
| NFR-012 | Compliance | NDPA 2023 compliance basics | Document lawful basis, data controller/processor roles, a DPIA and a privacy notice before any real payroll data is processed. | Must | P9 | Proposed |
| NFR-013 | Compliance | Data retention and deletion | Uploaded payroll data is deleted after a configured retention period; payouts and audit rows kept per finance rules. | Should | P9 | Proposed |
| NFR-014 | Maintainability | Automated tests and CI | Domain logic and guards covered by pytest; CI runs pytest, ruff, frontend lint and build on every PR. | Must | P7 | Approved |
| NFR-015 | Deployability | Documented free-tier deployment | DEPLOY.md describes frontend, backend and Supabase setup on free tiers, first admin, and switching MOCK_SQUAD off. | Must | P7 | Approved |
| NFR-016 | Usability | Accessible main flows | Upload, results, cases and payout flows meet WCAG 2.1 AA (contrast, keyboard, labels). | Should | P4 | Proposed |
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
    - per-ministry flagged rate;
    - estimated annual loss.
- **Estimated loss (Existing formula, under review, Q-005):** the sum over flagged records of the monthly salary capped at ₦300,000, times 12 (`fraud_detector.py:120`). Proposed: show the formula on screen and replace it after Q-005.
- **Alerts:** in the MVP, the dashboard shows results when analysis completes. Email on completion or failure is Proposed (FR-063).

### 10.2 Investigation workflow

| Review status | Meaning | Set by | Payout effect |
|---|---|---|---|
| OPEN | Flagged, not yet reviewed (default) | System | Excluded if flagged |
| CONFIRMED_GHOST | Reviewer confirms the record is illegitimate | `auditor` | Excluded |
| CLEARED | Reviewer found a legitimate explanation | `auditor` | Eligible (reviewer cannot execute the payout) |
| ESCALATED | Needs senior or HR investigation | `auditor` | Excluded |

Every change needs a note and writes an audit row (FR-024, FR-044). The path for ESCALATED cases (who receives them and the expected turnaround) is an open question (Q-017).

### 10.3 Payout outputs

- **Preview:** count, total, issues, expiry and mode (mock or live).
- **Execution:** per-record payout status (`pending`, `success`, `failed`, `reversed`) with a transaction reference.

### 10.4 Audit trail

The append-only `audit_log` records, for each action, the actor, action, target, and before and after values (changed fields only, masked). Actions covered: upload created, employee reviewed, payout previewed, payout executed, payout status changed and role granted (FR-044, NFR-005). A viewer is Proposed (FR-045).

### 10.5 Exports and reports

- MVP: CSV export of filtered cases with masked accounts (FR-026).
- P9: per-upload audit report in PDF and CSV, and detection-quality metrics per rule (FR-060, FR-061).

## 11. Assumptions, constraints, dependencies and risks

### 11.1 Assumptions

| ID | Assumption | Question |
|---|---|---|
| A-1 | First customers are Nigerian public-sector MDAs or similar large payrolls paying in naira | Q-001 |
| A-2 | One upload equals one monthly pay run; salary is the monthly amount paid | Q-016 |
| A-3 | Payroll Officers and Auditors share the `auditor` role in the MVP | Q-010 |
| A-4 | One organisation per deployment (single tenant) for the pilot | Q-011 |
| A-5 | Squad payouts remain in scope (not only an approved-payee list) | Q-004 |
| A-6 | Performance and quality targets in Section 2 are reasonable starting points | Q-006 |
| A-7 | Clients can export HR and attendance data as CSV for P8 | Q-003 |
| A-8 | Nigerian public-service exit at age 60 or 35 years of service applies by default, with sector exceptions | Q-020 |

### 11.2 Constraints

- Two-person team. The MVP is built one step per session, tracked in Linear (PRO-5 to PRO-11).
- The pilot must run on free tiers (Vercel or Netlify, Render or Cloud Run, Supabase free), which sleep and throttle (BR-010).
- The stack is fixed for the MVP: FastAPI, Supabase and Next.js 16 (DEC-001).
- Payroll is personal data under the NDPA 2023. No real data may be processed before NFR-012 is met.

### 11.3 Dependencies

- Supabase (database and auth).
- Squad (sandbox and live merchant account, webhook secret).
- Client data exports.
- Legal or DPO advice.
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
| Classification | VERIFIED, REVIEW_REQUIRED or HIGH_RISK, from the score. |
| Flagged | Classification other than VERIFIED. |
| Review status | Human decision on a record: OPEN, CONFIRMED_GHOST, CLEARED, ESCALATED. |
| Maker-checker | Control where the person who prepares or clears an item cannot also release payment. |
| NUBAN | Nigeria Uniform Bank Account Number (10 digits). |
| NIN / BVN | National Identification Number / Bank Verification Number. |
| MDA | Ministry, department or agency. |
| Squad | Payment provider whose payout API is used for transfers. |
| Mock mode | MOCK_SQUAD=true: payouts are simulated, no money moves. |
| NDPA | Nigeria Data Protection Act 2023. |

## 13. Traceability matrix

Each business requirement traces to the requirements that deliver it (rows in `docs/requirements.csv`), the detection rules involved and the phases.

| BR | Business requirement | Delivered by | Rules | Phases |
|---|---|---|---|---|
| BR-001 | Detect likely ghost-worker records before payment | FR-001, FR-002, FR-003, FR-004, FR-005, FR-010, FR-012, FR-014, FR-006, FR-013, FR-015, FR-020, FR-021, FR-022, NFR-007, NFR-008, DATA-001, DATA-002, DATA-003, DATA-004 | DR-001, DR-002, DR-003, DR-004, DR-005, DR-018 | P2, P3, P4 |
| BR-002 | Explain every flag | FR-011, FR-023, NFR-010 | DR-001, DR-002, DR-003, DR-004, DR-005 | P2, P4 |
| BR-003 | Record human review decisions | FR-023, FR-024, NFR-016 | – | P4, P5 |
| BR-004 | Pay only verified or cleared staff, under segregation of duties | FR-030, FR-031, FR-032, FR-033, FR-034, FR-035, FR-042, NFR-006, DATA-009 | – | P1, P3, P6 |
| BR-005 | Quantify financial exposure | FR-014, FR-020 | – | P2, P4 |
| BR-006 | Protect payroll personal data | FR-040, FR-041, FR-042, NFR-001, NFR-002, NFR-003, NFR-004, NFR-012, NFR-011, NFR-013, NFR-018, FR-043, DATA-010 | – | P1, P2, P3, P4, P7, P9 |
| BR-007 | Keep a tamper-resistant audit trail | FR-044, FR-045, NFR-005 | – | P1, P3, P9 |
| BR-008 | Reveal networks of linked suspicious records | FR-025 | DR-002, DR-004 | P5 |
| BR-009 | Provide reports for management and auditors | FR-026, FR-060, FR-063 | – | P4, P9 |
| BR-010 | Run a pilot on free-tier infrastructure | FR-004, NFR-009, NFR-014, NFR-015, NFR-017, NFR-020 | – | P1, P3, P7 |
| BR-011 | Use richer HR and attendance data | FR-050, FR-051, FR-052, FR-053, FR-054, DATA-006, DATA-007, DATA-008, DATA-011 | DR-006, DR-007, DR-008, DR-009, DR-010, DR-011, DR-012, DR-013, DR-014, DR-015, DR-016, DR-017, DR-018 | P8 |
| BR-012 | Configurable detection thresholds | FR-010, FR-062, NFR-019 | DR-001, DR-002, DR-003, DR-004, DR-005 | P2, P9 |
| BR-013 | Measure detection quality | FR-061, DATA-005 | DR-001, DR-002, DR-003, DR-004, DR-005 | P2, P9 |
