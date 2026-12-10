-- Grants for the PostgREST roles.
--
-- Without these the website gets 42501 "permission denied for view dataset_search"
-- on every request: schema.sql creates the objects and enables RLS, but never
-- grants anything, and Supabase's default privileges did not cover them.
--
-- Run once, after schema.sql and api.sql.

-- ─────────────────────────────────────────────────────────────
-- 1. Make the view evaluate RLS as the caller, not as its owner.
--
--    This line is load-bearing for security, not just for access. A Postgres
--    view runs with its OWNER's privileges unless security_invoker is on, and
--    the owner here bypasses RLS - so granting SELECT on the view without this
--    would expose every row, including drafts and the access_url of restricted
--    records that dataset_read_approved is meant to withhold.
-- ─────────────────────────────────────────────────────────────
alter view public.dataset_search set (security_invoker = on);

-- ─────────────────────────────────────────────────────────────
-- 2. Read access for the anonymous website role.
--    RLS on dataset still filters this down to approved, non-restricted rows.
-- ─────────────────────────────────────────────────────────────
grant usage on schema public to anon;

grant select on
  public.dataset,
  public.dataset_geo,
  public.geo_unit,
  public.vocab_theme,
  public.vocab_source,
  public.vocab_licence
to anon;

grant select on public.dataset_search to anon;

-- ─────────────────────────────────────────────────────────────
-- 3. The RPCs the web UI calls.
-- ─────────────────────────────────────────────────────────────
grant execute on function public.search_datasets(text,text,int,text,text,text,text) to anon;
grant execute on function public.resolve_place(text) to anon;

-- ─────────────────────────────────────────────────────────────
-- 4. The "Request data" form.
--    Insert only - anon must not read other people's requests.
--    NOTE: this is an unauthenticated public insert. If the form gets abused,
--    put RLS on request with an insert-only policy and a rate limit in front.
-- ─────────────────────────────────────────────────────────────
grant insert on public.request to anon;

-- Deliberately NOT granted to anon: dataset_lineage, source_registry,
-- vocab_format, and any read access to request. Curators reach those with the
-- service_role key, which bypasses RLS.

-- PostgREST caches the schema; nudge it so new grants take effect immediately.
notify pgrst, 'reload schema';
