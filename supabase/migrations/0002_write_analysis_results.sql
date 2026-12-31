-- 0002: write analysis output for many employees in one call (PRO-30, FR-004).
--
-- The job runner sends results in chunks of up to 500 rows. A PostgREST upsert
-- cannot do this: the proposed insert row would need every NOT NULL column
-- (name, salary, bank_account, ...), so the backend would resend personal data
-- with every chunk. This function updates only the analysis columns, matched by
-- (upload_id, row_number). Running it again with the same input leaves the same
-- state, so job retries are safe.
--
-- p_rows: [{"row_number": 1, "fraud_score": 60, "classification": "HIGH_RISK",
--           "red_flags": [...], "rules": ["GHOST_WORKER", ...]}, ...]
-- Returns the number of employee rows updated.

create or replace function public.write_analysis_results(
  p_upload_id uuid,
  p_rows      jsonb
)
returns integer
language sql
as $$
  with input as (
    select r.row_number, r.fraud_score, r.classification, r.red_flags, r.rules
      from jsonb_to_recordset(p_rows)
           as r(row_number integer, fraud_score numeric, classification text, red_flags jsonb, rules jsonb)
  ),
  updated as (
    update public.employees e
       set fraud_score    = i.fraud_score,
           classification = i.classification,
           red_flags      = coalesce(i.red_flags, '[]'::jsonb),
           rules          = coalesce(array(select jsonb_array_elements_text(i.rules)), '{}')
      from input i
     where e.upload_id = p_upload_id
       and e.row_number = i.row_number
    returning 1
  )
  select count(*)::integer from updated;
$$;

revoke execute on function public.write_analysis_results(uuid, jsonb) from public, anon, authenticated;
grant execute on function public.write_analysis_results(uuid, jsonb) to service_role;
