-- Expose the origin flag through the read API.
--
-- Run this AFTER migrate_external.sql and the ext_* parts.
--
-- search_datasets gains a p_class facet. Adding a parameter changes the
-- function's signature, so the old one is dropped and the new one granted in
-- the same transaction - the function is never missing to a live caller.
-- The new parameter has a default, so calls that omit it behave exactly as
-- before and the website needs no change to keep working.

begin;

-- 1. The view. create or replace keeps existing columns in place; the two new
--    ones are appended, so anything selecting by name is unaffected.
create or replace view dataset_search as
select d.id, d.title, d.description, d.theme, vt.label as theme_label,
       d.keywords, d.spatial_resolution, d.time_start, d.time_end,
       d.update_frequency, d.source_code, vs.label as source_label,
       d.access_url, d.format, d.licence, vl.reuse_ok,
       d.sensitivity, d.availability, d.portal_layer_id, d.origin,
       d.unit, d.link_status, d.status,
       coalesce(array_agg(distinct dg.geo_code) filter (where dg.geo_code is not null), '{}') as geo_codes,
       d.catalogue_class, d.external_key
from dataset d
left join vocab_theme   vt on vt.code = d.theme
left join vocab_source  vs on vs.code = d.source_code
left join vocab_licence vl on vl.code = d.licence
left join dataset_geo   dg on dg.dataset_id = d.id
group by d.id, vt.label, vs.label, vl.reuse_ok;

alter view public.dataset_search set (security_invoker = on);
grant select on public.dataset_search to anon;

-- 2. The search function, with p_class added last.
drop function if exists public.search_datasets(text,text,int,text,text,text,text);

create or replace function search_datasets(
  q text default null,
  p_geo text default null,
  p_year int default null,
  p_theme text default null,
  p_resolution text default null,
  p_format text default null,
  p_source text default null,
  p_class text default null
) returns setof dataset_search
language sql stable as $$
  with geo_scope as (
    select code from geo_unit where p_geo is null
    union
    select code from geo_unit where p_geo is not null and (
      code = p_geo or parent_code = p_geo or
      parent_code in (select code from geo_unit where parent_code = p_geo))
  )
  select s.* from dataset_search s
  where s.status = 'approved'
    and (q is null or q = '' or
         to_tsvector('english'::regconfig, coalesce(s.title,'') || ' ' || coalesce(s.description,''))
           @@ plainto_tsquery('english'::regconfig, q)
         or s.keywords && string_to_array(lower(q), ' ')
         or s.title ilike '%' || q || '%')
    and (p_theme is null or s.theme = p_theme)
    and (p_resolution is null or s.spatial_resolution = p_resolution)
    and (p_format is null or s.format = p_format)
    and (p_source is null or s.source_code = p_source)
    and (p_class is null or s.catalogue_class = p_class)
    and (p_year is null or (
         (s.time_start is null and s.time_end is null) or
         (p_year between coalesce(extract(year from s.time_start)::int, p_year)
                     and coalesce(extract(year from s.time_end)::int, p_year))))
    and (p_geo is null or exists (
         select 1 from dataset_geo dg
         where dg.dataset_id = s.id and (dg.geo_code = 'MYS' or dg.geo_code in (select code from geo_scope))))
  order by s.title;
$$;

grant execute on function public.search_datasets(text,text,int,text,text,text,text,text) to anon;

commit;

-- PostgREST caches the schema; nudge it so the new signature is picked up.
notify pgrst, 'reload schema';
