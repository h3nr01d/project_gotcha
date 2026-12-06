# docs/: project documentation

This folder is the project's source of truth for what we are building, why, and how far we have got (DEC-015). Humans and AI assistants read it at the start of a session and update it after every meaningful change.

**Project in one line:** Gotcha (working name) checks a payroll file for ghost workers before it is paid. It flags suspicious records with explainable rules, records human review decisions, and releases payment only to verified or cleared staff under maker-checker control. It is a clean rebuild of the hackathon project in `reference/ghostbuster/`. That folder is read-only and git-ignored.

## Start here

1. `progress.md`: where we are, current focus, blockers.
2. `decisions.md`: what has been decided, and why.
3. `open_questions.md`: what is still undecided. The "Answer first" table shapes the direction.
4. `BRD.md`: the full picture.

## Files

| File | Purpose | Update when |
|---|---|---|
| `BRD.md` | Business Requirements Document: problem, objectives, scope, personas, current state, requirements, rule catalogue, data, NFRs, reporting, assumptions, glossary, traceability. **Editable source.** | Scope, requirements or rules change |
| `../resource/BRD.pdf` | Polished PDF generated from `BRD.md` (kept in `resource/` at the project root). Never edit by hand. | After every `BRD.md` change: `python3 scripts/build_brd_pdf.py` |
| `requirements.csv` | One row per requirement (BR, FR, NFR, DATA) with acceptance criteria, priority, status, phase, owner and linked rules | A requirement is added, changed, started or done (update `Status`) |
| `implementation_plan.md` | Architecture overview, stack, modules, phases P0–P9 with tasks and acceptance criteria, reuse strategy | Phase scope or order changes |
| `progress.md` | Living status tracker and checklists | End of every working session |
| `changelog.md` | Keep-a-Changelog history | Every meaningful change |
| `decisions.md` | Decision log (ADR style) | A decision is made, proposed or reversed |
| `QA_Log.md` | Test strategy, Definition of Done, findings and test runs | Tests run, bugs found or fixed |
| `Gap_analysis.md` | Reference vs target gaps with effort, priority and action | A gap closes (set `Status`) |
| `risk_register.md` | Risks with likelihood, impact, mitigation, owner | End of each phase, or when a risk changes |
| `open_questions.md` | Questions for the founders, client or legal | A question is asked or answered |
| `architecture.md` | System context, containers, flows, state machines (Mermaid) | Architecture changes |
| `data_model.md` | Tables, fields, relationships, data-quality rules, planned tables | A migration is added |
| `detection_rules.md` | Detailed rule specs with examples, edge cases, tests | A rule is added or changed |
| `glossary.md` | Domain terms | A new term appears |
| `test_plan.md` | Test scope, levels, synthetic data spec, end-to-end script | Test approach or data changes |

**Extras beyond the original brief, and why:** the brief's optional files were all created because each answers a question the core files would otherwise bury:

- `architecture.md` and `data_model.md` hold the diagrams and the schema.
- `detection_rules.md` holds rule depth the BRD can't carry.
- `test_plan.md` defines the labelled synthetic data needed to break the circular evaluation (GAP-024).
- `scripts/build_brd_pdf.py` (outside `docs/`) was added so the PDF can be rebuilt instead of hand-edited.

## Conventions

**IDs** are never reused or renumbered. Deleted items are marked `Rejected` or `Superseded` instead.

| Prefix | Meaning | Defined in |
|---|---|---|
| `BR-` | Business requirement | `BRD.md` §6.1, `requirements.csv` |
| `FR-` | Functional requirement | `BRD.md` §6.2, `requirements.csv` |
| `NFR-` | Non-functional requirement | `BRD.md` §9, `requirements.csv` |
| `DATA-` | Data requirement | `BRD.md` §8, `requirements.csv` |
| `DR-` | Detection rule | `BRD.md` §7, `detection_rules.md` |
| `DEC-` | Decision | `decisions.md` |
| `GAP-` | Gap | `Gap_analysis.md` |
| `QA-` | QA log entry | `QA_Log.md` |
| `RISK-` | Risk | `risk_register.md` |
| `Q-` | Open question | `open_questions.md` |
| `OBJ-`, `A-` | Objective, assumption | `BRD.md` §2, §11 |
| `DQ-` | Data-quality rule | `data_model.md` §3 |
| `P0`–`P9` | Phase (P1–P7 = build steps 1–7 = Linear PRO-5 to PRO-11) | `implementation_plan.md` |

**Origin tags:** `Existing` (found in `reference/`, with path), `Approved` (agreed by the founders), `Proposed` (recommended, not yet agreed), `[ASSUMPTION]` (inferred; each one has a `Q-` entry).

**Owners:** `Product lead` and `Tech lead` are role placeholders. Write here who is who: Product lead = adesokanadebare, Tech lead = Henry Okwudili. Linear tracks who owns each task (project P-PRO-1).

**Requirement statuses:** `Proposed` → `Approved` → `In Progress` → `Done`.

## Rules for keeping the docs current

1. Read `progress.md` and `decisions.md` before starting work.
2. After any meaningful change, update `progress.md` (tick boxes, current focus) and `changelog.md`, plus whichever log the change touches. Check each:
   - **Decision made?** Add it to `decisions.md`.
   - **Requirement started or done?** Set its `Status` in `requirements.csv`.
   - **Test run or bug found?** Add a row to `QA_Log.md`.
   - **Gap closed?** Set its `Status` in `Gap_analysis.md`.
   - **Question answered?** Fill it in in `open_questions.md`.
3. `BRD.md` and `requirements.csv` must agree on IDs, titles, priorities, phases and statuses. Change both together, then rebuild the PDF.
4. Cite `reference/` paths when something comes from the old code. Never copy real personal data, credentials or project identifiers from `reference/` into the docs; use invented examples (EMP-A, `******1234`).
5. Keep it short. Remove stale text rather than adding caveats.

## Rebuilding the PDF

```bash
pip install markdown pypdf        # once
python3 scripts/build_brd_pdf.py  # needs Google Chrome or Chromium 131+
```

The script renders `BRD.md` to HTML, prints it with headless Chrome, finds each heading's page and prints again to fill in the table of contents. After rebuilding, open the PDF and skim for broken tables.
