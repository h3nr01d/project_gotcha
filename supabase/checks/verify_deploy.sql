-- Deployment check (PRO-47, PRO-20; NFR-001, NFR-005, FR-043).
--
-- Read-only: it changes nothing and is safe to run at any time, as often as you like.
-- Paste it into Supabase's SQL Editor and choose Run. It returns one row per check.
-- Every row should say ok = true. For a row that says false, `detail` says what is
-- missing and `fix` names the DEPLOY.md step that sets it up.
--
-- It checks that:
--   * migrations 0001 to 0004 have all run (tables, columns, functions);
--   * the browser roles (anon, authenticated) can read no table and run no function;
--   * every table has row-level security on, with no policies that would open it;
--   * the audit log cannot be changed or deleted by the backend;
--   * the bank list has been filled and a first admin exists.
--
-- It reads only database structure, role grants and two counts. It shows no names,
-- account numbers or email addresses.

with
expected_tables(name) as (
  values ('user_roles'), ('uploads'), ('employees'), ('analysis_results'),
         ('banks'), ('payout_previews'), ('payouts'), ('audit_log')
),
public_tables as (
  select c.oid, c.relname, c.relrowsecurity
  from pg_class c join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public' and c.relkind in ('r', 'p')
),
expected_columns(tbl, col, migration) as (
  values ('uploads', 'pay_period', '0003'),
         ('uploads', 'source_columns', '0003'),
         ('employees', 'department', '0003'),
         ('analysis_results', 'estimated_annual_exposure', '0003'),
         ('analysis_results', 'department_breakdown', '0003'),
         ('analysis_results', 'rule_config', '0003'),
         ('analysis_results', 'as_of', '0003')
),
backend_functions(sig, migration) as (
  values ('public.claim_upload(uuid,integer,integer)', '0001'),
         ('public.write_analysis_results(uuid,jsonb)', '0002'),
         ('public.review_employee(uuid,text,text,text,uuid,timestamptz,jsonb,jsonb)', '0004')
),
browser_roles(role) as (
  values ('anon'), ('authenticated')
),
checks(sort, check_name, ok, detail, fix) as (
  -- 1. Tables from 0001 and 0003.
  select 1, 'tables exist',
         not exists (select from expected_tables e where to_regclass('public.' || e.name) is null),
         coalesce((select 'missing: ' || string_agg(e.name, ', ' order by e.name)
                   from expected_tables e where to_regclass('public.' || e.name) is null), 'all 8 present'),
         'Run every file in supabase/migrations/ in order (DEPLOY.md 1.2)'

  -- 2. Columns added by 0003.
  union all
  select 2, 'migration 0003 columns exist',
         not exists (
           select from expected_columns x
           where not exists (
             select from information_schema.columns ic
             where ic.table_schema = 'public' and ic.table_name = x.tbl and ic.column_name = x.col)),
         coalesce((select 'missing: ' || string_agg(x.tbl || '.' || x.col, ', ')
                   from expected_columns x
                   where not exists (
                     select from information_schema.columns ic
                     where ic.table_schema = 'public' and ic.table_name = x.tbl and ic.column_name = x.col)),
                  'all present'),
         'Run 0003_mvp_schema_alignment.sql (DEPLOY.md 1.2)'

  -- 3. Backend functions from 0001, 0002 and 0004.
  union all
  select 3, 'backend functions exist',
         not exists (select from backend_functions f where to_regprocedure(f.sig) is null),
         coalesce((select 'missing: ' || string_agg(f.sig || ' (' || f.migration || ')', ', ')
                   from backend_functions f where to_regprocedure(f.sig) is null), 'all 3 present'),
         'Run the migration named in detail (DEPLOY.md 1.2)'

  -- 4. The backend may run them.
  union all
  select 4, 'backend can run its functions',
         not exists (
           select from backend_functions f
           where to_regprocedure(f.sig) is not null
             and not has_function_privilege('service_role', to_regprocedure(f.sig), 'execute')),
         coalesce((select 'not granted: ' || string_agg(f.sig, ', ')
                   from backend_functions f
                   where to_regprocedure(f.sig) is not null
                     and not has_function_privilege('service_role', to_regprocedure(f.sig), 'execute')),
                  'service_role may execute all'),
         'Rerun the migration that defines the function (DEPLOY.md 1.2)'

  -- 5. The browser may not.
  union all
  select 5, 'browser cannot run backend functions',
         not exists (
           select from backend_functions f, browser_roles r
           where to_regprocedure(f.sig) is not null
             and has_function_privilege(r.role, to_regprocedure(f.sig), 'execute')),
         coalesce((select 'open to the browser: ' || string_agg(r.role || ' -> ' || f.sig, ', ')
                   from backend_functions f, browser_roles r
                   where to_regprocedure(f.sig) is not null
                     and has_function_privilege(r.role, to_regprocedure(f.sig), 'execute')),
                  'anon and authenticated may execute none'),
         'Do not deploy. Rerun the migration that defines the function; report it'

  -- 6. The browser can touch no table, including any added later.
  union all
  select 6, 'browser cannot read or write any table',
         not exists (
           select from public_tables t, browser_roles r
           where has_table_privilege(r.role, t.oid, 'select,insert,update,delete,truncate,references,trigger')),
         coalesce((select 'open to the browser: ' || string_agg(r.role || ' -> ' || t.relname, ', ')
                   from public_tables t, browser_roles r
                   where has_table_privilege(r.role, t.oid,
                                             'select,insert,update,delete,truncate,references,trigger')),
                  'anon and authenticated hold no table rights'),
         'Do not deploy. Revoke the grant (see 0001 lock-down block); report it'

  -- 7. Row-level security on everywhere, with no policies.
  union all
  select 7, 'row-level security on, no policies',
         not exists (select from public_tables t where not t.relrowsecurity)
           and not exists (select from pg_policies p where p.schemaname = 'public'),
         coalesce((select 'RLS off: ' || string_agg(t.relname, ', ') from public_tables t where not t.relrowsecurity), '')
           || coalesce((select ' policies: ' || string_agg(p.tablename || '.' || p.policyname, ', ')
                        from pg_policies p where p.schemaname = 'public'), '')
           || case when not exists (select from public_tables t where not t.relrowsecurity)
                    and not exists (select from pg_policies p where p.schemaname = 'public')
                   then 'on for every table' else '' end,
         'Do not deploy. Enable RLS and drop the policy; report it'

  -- 8. The audit log is append-only for the backend.
  union all
  select 8, 'audit log is append-only',
         case when to_regclass('public.audit_log') is null then false
              else not has_table_privilege('service_role', 'public.audit_log', 'update,delete,truncate')
                   and (select count(*) from pg_trigger g
                        where g.tgrelid = to_regclass('public.audit_log')
                          and g.tgname in ('audit_log_no_update', 'audit_log_no_truncate')) = 2 end,
         case when to_regclass('public.audit_log') is null then 'audit_log missing'
              when has_table_privilege('service_role', 'public.audit_log', 'update,delete,truncate')
                then 'service_role may change or delete audit rows'
              when (select count(*) from pg_trigger g
                    where g.tgrelid = to_regclass('public.audit_log')
                      and g.tgname in ('audit_log_no_update', 'audit_log_no_truncate')) < 2
                then 'append-only triggers missing'
              else 'no update, delete or truncate' end,
         'Rerun 0001_init.sql on a new project (DEPLOY.md 1.2)'

  -- 9. Bank list filled (0003 ships it empty).
  union all
  select 9, 'bank list filled',
         case when to_regclass('public.banks') is null then false
              else (xpath('/row/n/text()',
                          query_to_xml('select count(*) as n from public.banks where active', false, false, '')))[1]::text::int > 0
         end,
         case when to_regclass('public.banks') is null then 'banks table missing'
              else (xpath('/row/n/text()',
                          query_to_xml('select count(*) as n from public.banks where active', false, false, '')))[1]::text
                   || ' active banks' end,
         'Fill the bank list (DEPLOY.md 1.2, step 4)'

  -- 10. Someone can grant roles.
  union all
  select 10, 'first admin exists',
         case when to_regclass('public.user_roles') is null then false
              else (xpath('/row/n/text()',
                          query_to_xml('select count(*) as n from public.user_roles where role = ''admin''',
                                       false, false, '')))[1]::text::int > 0
         end,
         case when to_regclass('public.user_roles') is null then 'user_roles table missing'
              else (xpath('/row/n/text()',
                          query_to_xml('select count(*) as n from public.user_roles where role = ''admin''',
                                       false, false, '')))[1]::text
                   || ' admins' end,
         'Make the first admin (DEPLOY.md 4.2)'
)
select check_name, ok, detail, fix
from checks
order by sort;
