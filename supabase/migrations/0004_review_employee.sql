-- 0004: record a review decision and its audit row in one transaction (PRO-38, FR-024, FR-044).
--
-- The backend decides who may make which change; this function makes the write safe:
--   * it applies only if the employee's review_status is still p_expected, so two
--     reviewers cannot silently overwrite each other (the loser gets 0 rows: HTTP 409);
--   * the employee update and the `employee.reviewed` audit row commit together, so a
--     review never exists without its audit row, or the other way round.
-- The audit before/after JSON is built (and masked) by the backend's audit writer.
-- Returns true when the review was applied, false when the status had changed.

create or replace function public.review_employee(
  p_employee_id  uuid,
  p_expected     text,
  p_status       text,
  p_note         text,
  p_reviewer     uuid,
  p_reviewed_at  timestamptz,
  p_audit_before jsonb,
  p_audit_after  jsonb
)
returns boolean
language plpgsql
as $$
begin
  update public.employees
     set review_status = p_status,
         review_note   = p_note,
         reviewed_by   = p_reviewer,
         reviewed_at   = p_reviewed_at
   where id = p_employee_id
     and review_status = p_expected;

  if not found then
    return false;
  end if;

  insert into public.audit_log (actor_id, action, target_type, target_id, before, after)
  values (p_reviewer, 'employee.reviewed', 'employee', p_employee_id::text, p_audit_before, p_audit_after);

  return true;
end;
$$;

revoke execute on function public.review_employee(uuid, text, text, text, uuid, timestamptz, jsonb, jsonb)
  from public, anon, authenticated;
grant execute on function public.review_employee(uuid, text, text, text, uuid, timestamptz, jsonb, jsonb)
  to service_role;
