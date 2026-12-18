# Open questions

Questions the code cannot answer. Each one blocks or shapes something; the **Blocks** column says what. When answered:

1. Fill in **Answer** and **Date**.
2. Set **Status** to `Answered`.
3. Record any resulting decision in `decisions.md`.
4. Update every `[ASSUMPTION]` that cites the question.

**Who answers:**

- **Founders**: both of you, together.
- **Product lead** or **Tech lead**: one of you.
- **Client**: a pilot organisation.
- **Legal**: a lawyer or DPO advisor.

## Answer first

These change the direction of the project.

| ID | Question | Context | Who | Blocks | Status | Answer | Date |
|---|---|---|---|---|---|---|---|
| Q-001 | Who is the first customer: Nigerian federal or state MDAs, private employers, or both? | The reference is themed on federal ministries (ministry column, government footer). The customer decides data sources (e.g. IPPIS exports), compliance, branding and sales cycle. | Founders | A-1, DEC-020, P8 scope, OBJ-7 | Open | | |
| Q-004 | Should Gotcha move money (Squad payouts) or stop at producing an approved/blocked payee list for the client's existing payment process? | Payouts are the riskiest, most regulated part (RISK-002). Many payroll offices pay through their own banks or treasury systems. | Founders | P6 scope, DEC-004, FR-030–FR-035, DR-017 cost | Open | | |
| Q-002 | Can we get real (anonymised) payroll data from a pilot organisation, and under what agreement? | All current numbers come from synthetic data that mirrors the rules (GAP-024). | Product lead | OBJ-1, OBJ-2, RISK-004, RISK-005 | Open | | |
| Q-003 | Which fields can clients realistically export? NIN, BVN, DOB, grade/step, employment status, exit date, address, phone, attendance register, previous months? | Decides which extended rules (DR-006–DR-018) are worth building and in what order. | Client / Product lead | BR-011, DEC-017, DATA-006–DATA-008 | Open | | |
| Q-009 | Under NDPA 2023, are we a data controller or processor for client payroll data? Is a DPIA and data processing agreement required before a pilot? | Payroll contains personal data; later NIN/BVN. | Legal | NFR-012, RISK-017 | Open | | |
| Q-006 | Should strong single signals reach HIGH_RISK on their own (e.g. account shared by 5+, DR-004), and should attendance anomaly (DR-005) carry weight? | Today only DR-001 alone reaches HIGH_RISK; 23 salaries into one account scores 45 (REVIEW_REQUIRED). | Founders | DEC-003, DEC-018, GAP-015 | Open | | |

## Other questions

| ID | Question | Context | Who | Blocks | Status | Answer | Date |
|---|---|---|---|---|---|---|---|
| Q-005 | How should "estimated loss" be calculated? | Reference: sum of flagged salaries capped at ₦300,000, × 12, including REVIEW_REQUIRED (`fraud_detector.py:120`). The cap and inclusion are unexplained. Options: HIGH_RISK only, uncapped, or confirmed ghosts only after review. | Product lead | BR-005, FR-014, GAP-025 | Open | | |
| Q-007 | Should thresholds be changed by an admin in the UI, or by the team in config per client? | RuleConfig in code (P2) vs admin UI (FR-062). | Product lead | FR-062 | Open | | |
| Q-008 | How long must uploaded payroll data, payouts and audit records be kept, and who can request deletion? | Retention period unknown; `payouts` blocks deletion of uploads (FK RESTRICT); `audit_log` is append-only. | Legal / Client | NFR-013 | Open | | |
| Q-010 | Do uploading, reviewing and read-only viewing need separate roles? | Roles today: auditor, approver, admin. A Payroll Officer who uploads can also clear cases. Maker-checker covers payouts only. | Product lead | FR-042, A-3 | Open | | |
| Q-011 | Is one deployment (one Supabase project) per client acceptable for the pilot? | Schema has no organisation column. | Tech lead | DEC-016 | Open | | |
| Q-012 | Is the hackathon Supabase project named in `reference/ghostbuster/HANDOFF.md` still live? Does it hold data? Were any keys ever committed in the reference repo's git history? | Credential and data hygiene (RISK-014). | Tech lead | NFR-018 | Open | | |
| Q-013 | Final backend host: Render, Cloud Run, or Railway? | Reference has `render.yaml` and a frontend `.env.production` pointing at Railway. | Tech lead | P7, DEC-014 | Open | | |
| Q-014 | Upgrade the backend from Python 3.9 to 3.12 now? | Step-1 venv is 3.9 (EOL); reference used 3.11.9; step-1 tests not yet run. | Tech lead | DEC-021, NFR-020 | Answered | Resolved: see DEC-021 | 2026-12-06 |
| Q-015 | Final product name? "Gotcha" is a working name; "GhostBuster" risks trademark confusion. | Branding, domain, UI. | Founders | DEC-020 | Open | | |
| Q-016 | Is one upload one monthly pay run? Is `salary` gross or net monthly pay? | Affects estimated loss, DR-003/DR-012 thresholds and payout amounts. | Client / Product lead | A-2, DATA-003, DATA-008 | Open | | |
| Q-017 | What happens to ESCALATED cases: who receives them, what evidence is gathered (HR confirmation, physical verification), and what turnaround is expected? | Review workflow has 4 statuses only. | Client / Product lead | FR-024, BRD §10.2 | Open | | |
| Q-018 | Are email notifications needed (analysis complete, escalations)? | Not in reference. | Product lead | FR-063 | Open | | |
| Q-019 | Is the bank list fixed (10 banks in reference `routers/squad.py:43-54`) or must all CBN-licensed banks and microfinance banks be supported? | Sample data uses 5 banks. | Tech lead | DATA-009, FR-003 | Open | | |
| Q-020 | Which salary structure and retirement rules apply to the first client (e.g. a public-service grade/step scale; age 60 / 35 years with sector exceptions)? | The ₦600k/₦800k thresholds in DR-003 are unsourced. | Client | DR-003, DR-012, DR-016, A-8 | Open | | |
| Q-021 | Is sign-in invite-only (admins create users in Supabase) or can anyone with an email self-register? | [ASSUMPTION] PRO-34 uses `shouldCreateUser: false`, so magic links go only to existing users; new users get no role anyway until a `user_roles` row exists. | Product lead | FR-040, FR-042 | Open | | |
| Q-022 | Do the free-tier host behaviours in DEPLOY.md still hold: Render free services sleep after ~15 min idle and have monthly hour/build limits; Supabase free projects pause after ~1 week idle; Supabase built-in email only reaches organisation members at a few messages/hour; the backend works with the new `sb_publishable_`/`sb_secret_` keys? | [ASSUMPTION] Taken from host documentation, not rehearsed (PRO-47). Affects demo reliability and invites. | Tech lead | NFR-015, BR-010 | Open | | |
| Q-023 | Is a client pilot "commercial use" under Vercel's Hobby plan? If so: Vercel Pro, or the frontend on Netlify's free tier? | [ASSUMPTION] Hobby is for non-commercial use (DEPLOY.md §6). | Founders | DEC-014, BR-010 | Open | | |
| Q-024 | Which roles may read uploads, analysis results, employee lists and detail, and the bank list? Should `admin` also be able to create uploads? | [ASSUMPTION] PRO-31 lets `auditor`, `approver` and `admin` read everything and only `auditor` upload, as proposed in `docs/api_contract.md` (`READ_ROLES`/`UPLOAD_ROLES` in `backend/app/api/common.py`). Employee lists and detail include names. | Product lead | FR-001, FR-042, FR-022 | Open | | |
| Q-025 | What columns does the `banks` table have? | [ASSUMPTION] PRO-31 reads `code`, `name`, `active` and `aliases text[]` (`backend/app/db/supabase_repository.py`); the bank-table migration and seed (DATA-009, DEC-026) should confirm or change them. | Tech lead | DATA-009, FR-003, FR-035 | Open | | |
