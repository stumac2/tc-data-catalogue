-- Rate limiting for the narrative search edge function.
--
-- The anon key is public, and the function it guards calls a paid model. An
-- unprotected endpoint like that is an open proxy, and it will be found. The
-- counter lives in Postgres rather than in the function because edge isolates
-- start and stop constantly, so an in-memory counter resets often enough to be
-- no protection at all.
--
-- IP addresses are not stored. The function sends a SHA-256 hash and nothing
-- else, so this table cannot be read back to a person or a machine.
--
-- Safe to re-run.

create table if not exists ask_usage (
  ip_hash  text  not null,
  day      date  not null default current_date,
  n        int   not null default 0,
  primary key (ip_hash, day)
);

comment on table ask_usage is
  'Per-IP daily call counts for the narrative search function. ip_hash is a '
  'SHA-256 of the address; the address itself is never stored.';

alter table ask_usage enable row level security;
-- No policies: anon and authenticated get nothing. Only the service role,
-- which bypasses RLS, can touch this - and only the edge function holds it.
revoke all on table ask_usage from anon, authenticated;

create or replace function ask_bump(p_hash text)
returns int
language plpgsql
security definer
set search_path = public
as $$
declare v int;
begin
  insert into ask_usage (ip_hash, day, n) values (p_hash, current_date, 1)
  on conflict (ip_hash, day) do update set n = ask_usage.n + 1
  returning n into v;

  -- keep it small; yesterday's counts are of no interest
  delete from ask_usage where day < current_date - 2;
  return v;
end $$;

revoke all on function ask_bump(text) from public, anon, authenticated;

notify pgrst, 'reload schema';
