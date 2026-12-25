-- 0003: align the schema with the accepted MVP data model (PRO-27).
--
-- docs/data_model.md (as updated in PR #16), DEC-024, DEC-026, NFR-019, FR-013:
--
-- uploads
--   + pay_period date not null      first day of the month the payroll covers (DEC-026)
--   + source_columns text[]         canonical CSV columns present, so a re-run skips
--                                   the same rules (FR-004, FR-015)
-- employees
--   ministry -> department          (DEC-026)
--   bank_code nullable              an unknown bank is accepted with a warning (FR-003)
--   + GIN index on rules            the employee list filters by rule (FR-022)
-- analysis_results
--   estimated_loss -> estimated_annual_exposure jsonb  {high_risk, review_required},
--                                   uncapped, not a loss figure (DEC-024)
--   ministry_breakdown -> department_breakdown
--   + rule_config jsonb, as_of date, rules_skipped text[]   reproducible results (NFR-019, FR-013)
-- banks (new)                       bank directory for validation and GET /api/banks
--                                   (DATA-009, FR-035). Shipped empty: seed it from a
--                                   current CBN/NIBSS list (DEC-026, DEPLOY.md).
--                                   [ASSUMPTION] columns, Q-025.
--
-- Safe on a database that already holds 0001 data: existing uploads get the month
-- they were created in, existing loss figures move into high_risk.

-- ---------------------------------------------------------------------------
-- uploads
-- ---------------------------------------------------------------------------

alter table public.uploads add column pay_period date;
update public.uploads set pay_period = date_trunc('month', created_at)::date where pay_period is null;
alter table public.uploads
  alter column pay_period set not null,
  add constraint uploads_pay_period_month_start check (extract(day from pay_period) = 1);

alter table public.uploads add column source_columns text[] not null default '{}';

-- ---------------------------------------------------------------------------
-- employees
-- ---------------------------------------------------------------------------

alter table public.employees rename column ministry to department;
alter table public.employees alter column bank_code drop not null;

create index employees_rules_idx on public.employees using gin (rules);

-- ---------------------------------------------------------------------------
-- analysis_results
-- ---------------------------------------------------------------------------

alter table public.analysis_results
  add column estimated_annual_exposure jsonb not null
    default '{"high_risk": 0, "review_required": 0}'::jsonb,
  add column rule_config   jsonb,
  add column as_of         date,
  add column rules_skipped text[] not null default '{}';

update public.analysis_results
   set estimated_annual_exposure = jsonb_build_object('high_risk', estimated_loss, 'review_required', 0)
 where estimated_loss <> 0;

alter table public.analysis_results drop column estimated_loss;
alter table public.analysis_results rename column ministry_breakdown to department_breakdown;

alter table public.analysis_results
  add constraint analysis_results_exposure_shape
    check (jsonb_typeof(estimated_annual_exposure) = 'object'
           and estimated_annual_exposure ? 'high_risk'
           and estimated_annual_exposure ? 'review_required');

-- ---------------------------------------------------------------------------
-- banks
-- ---------------------------------------------------------------------------

create table public.banks (
  code       text primary key check (code = upper(btrim(code)) and code <> ''),
  name       text not null check (btrim(name) <> ''),
  active     boolean not null default true,
  aliases    text[] not null default '{}',  -- other spellings payroll files use
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create trigger banks_set_updated_at
  before update on public.banks
  for each row execute function public.set_updated_at();

-- Same lockdown as every other table: RLS on, no policies, no browser grants.
alter table public.banks enable row level security;
revoke all on public.banks from anon, authenticated;
