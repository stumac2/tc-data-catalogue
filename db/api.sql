-- Search API exposed as Postgres functions (callable as PostgREST RPC).
-- Keeps the catalogue API-first: the web UI and the portal use the same endpoint.

-- Plain-language + faceted search.
--   q     : free text ("flood risk", "income"); years and place names may be embedded
--   p_geo : a geo_unit code to restrict to (self or descendants), optional
--   p_year: a single year to intersect with time coverage, optional
--   p_theme, p_resolution, p_format, p_source : optional exact facets
create or replace function search_datasets(
  q text default null,
  p_geo text default null,
  p_year int default null,
  p_theme text default null,
  p_resolution text default null,
  p_format text default null,
  p_source text default null
) returns setof dataset_search
language sql stable as $$
  with geo_scope as (
    -- the requested unit plus everything beneath it (state -> its districts -> mukims)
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
    and (p_year is null or (
         (s.time_start is null and s.time_end is null) or
         (p_year between coalesce(extract(year from s.time_start)::int, p_year)
                     and coalesce(extract(year from s.time_end)::int, p_year))))
    and (p_geo is null or exists (
         select 1 from dataset_geo dg
         where dg.dataset_id = s.id and (dg.geo_code = 'MYS' or dg.geo_code in (select code from geo_scope))))
  order by s.title;
$$;

-- Resolve a place the user typed to gazetteer codes (handles aliases).
create or replace function resolve_place(term text)
returns table(code text, level text, name text)
language sql stable as $$
  select code, level, name from geo_unit
  where name ilike '%' || term || '%'
     or exists (select 1 from unnest(aliases) a where a ilike '%' || term || '%')
  order by case level when 'state' then 1 when 'district' then 2 when 'mukim' then 3 else 4 end
  limit 10;
$$;
