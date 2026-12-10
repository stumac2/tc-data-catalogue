-- Think City Data Catalogue — Phase 0 schema
-- Postgres + PostGIS. Maps to DCAT (dcat:Dataset) + ISO 19115 for geospatial.
-- Apply in order; never edit a shipped migration — add a new one.

create extension if not exists postgis;
create extension if not exists pg_trgm;        -- fuzzy text / alias matching

-- ─────────────────────────────────────────────────────────────
-- Controlled vocabularies (lookup tables; seeded by seed_vocab.sql)
-- ─────────────────────────────────────────────────────────────
create table if not exists vocab_theme   (code text primary key, label text not null);          -- the 5 COPs
create table if not exists vocab_format  (code text primary key, label text not null);
create table if not exists vocab_licence (code text primary key, label text not null, reuse_ok boolean default false, url text);
create table if not exists vocab_source  (code text primary key, label text not null, url text);

-- ─────────────────────────────────────────────────────────────
-- Geography gazetteer (seeded from the portal boundary layers)
-- ─────────────────────────────────────────────────────────────
create table if not exists geo_unit (
  code         text primary key,                 -- official/portal code, e.g. '1_1'
  level        text not null check (level in ('country','state','district','mukim')),
  name         text not null,
  parent_code  text references geo_unit(code),
  aliases      text[] default '{}',
  geom         geometry(MultiPolygon, 4326)
);
create index if not exists geo_unit_geom_gix on geo_unit using gist (geom);
create index if not exists geo_unit_name_trgm on geo_unit using gin (name gin_trgm_ops);
create index if not exists geo_unit_level_idx on geo_unit (level);

-- ─────────────────────────────────────────────────────────────
-- The dataset record (DCAT dcat:Dataset + ISO 19115 fields)
-- ─────────────────────────────────────────────────────────────
create table if not exists dataset (
  id                  uuid primary key default gen_random_uuid(),
  title               text not null,
  description         text,
  theme               text references vocab_theme(code),
  keywords            text[] default '{}',
  spatial_resolution  text check (spatial_resolution in
                        ('country','state','district','mukim','point','hex','raster') or spatial_resolution is null),
  time_start          date,
  time_end            date,
  update_frequency    text,
  source_code         text references vocab_source(code),
  access_url          text,                        -- link OUT; never a stored copy
  format              text references vocab_format(code),
  licence             text references vocab_licence(code),
  sensitivity         text default 'internal' check (sensitivity in ('public','internal','restricted')),
  availability        text default 'available' check (availability in ('available','gap','restricted')),
  portal_layer_id     text,                        -- join key to the Analytics Portal
  origin              text check (origin in ('open','sharepoint','internal')),
  unit                text,
  value_min           numeric,
  value_max           numeric,
  ai_confidence       numeric,                     -- 0..1 set by the AI enrich step
  link_status         text,                        -- ok | broken | unchecked
  link_checked_at     timestamptz,
  content_hash        text,                        -- for duplicate detection
  status              text default 'draft' check (status in ('draft','approved','archived')),
  created_at          timestamptz default now(),
  updated_at          timestamptz default now()
);
create index if not exists dataset_theme_idx       on dataset (theme);
create index if not exists dataset_status_idx      on dataset (status);
create unique index if not exists dataset_portal_uix on dataset (portal_layer_id);  -- NULLs distinct: non-portal records unaffected
-- Full-text over title + description (both immutable); keywords indexed separately below.
create index if not exists dataset_fts_idx on dataset using gin
  (to_tsvector('english'::regconfig, coalesce(title,'') || ' ' || coalesce(description,'')));
create index if not exists dataset_keywords_gix on dataset using gin (keywords);

-- Geography tags (a dataset can cover many geo units)
create table if not exists dataset_geo (
  dataset_id uuid references dataset(id) on delete cascade,
  geo_code   text references geo_unit(code),
  primary key (dataset_id, geo_code)
);

-- Lineage (what derives from / feeds what)
create table if not exists dataset_lineage (
  dataset_id uuid references dataset(id) on delete cascade,
  relates_to uuid references dataset(id) on delete cascade,
  relation   text,                                 -- 'derived_from' | 'feeds'
  primary key (dataset_id, relates_to, relation)
);

-- Sources registered for scanning (add-a-source; read by the crawler)
create table if not exists source_registry (
  id            uuid primary key default gen_random_uuid(),
  kind          text not null check (kind in ('open_url','sharepoint_site','sharepoint_folder')),
  location      text not null,                     -- URL or Graph site/drive id
  label         text,
  scan_cadence  text default 'weekly',             -- daily | weekly | monthly
  last_scanned  timestamptz,
  added_by      text,
  created_at    timestamptz default now()
);

-- Data requests (demand signal from gap / restricted / empty searches)
create table if not exists request (
  id          uuid primary key default gen_random_uuid(),
  dataset_id  uuid references dataset(id),         -- nullable: a request can be for data we don't hold
  query_text  text,
  requester   text,
  purpose     text,
  status      text default 'open',
  created_at  timestamptz default now()
);

-- ─────────────────────────────────────────────────────────────
-- Search view used by the API (joins human labels)
-- ─────────────────────────────────────────────────────────────
create or replace view dataset_search as
select d.id, d.title, d.description, d.theme, vt.label as theme_label,
       d.keywords, d.spatial_resolution, d.time_start, d.time_end,
       d.update_frequency, d.source_code, vs.label as source_label,
       d.access_url, d.format, d.licence, vl.reuse_ok,
       d.sensitivity, d.availability, d.portal_layer_id, d.origin,
       d.unit, d.link_status, d.status,
       coalesce(array_agg(distinct dg.geo_code) filter (where dg.geo_code is not null), '{}') as geo_codes
from dataset d
left join vocab_theme   vt on vt.code = d.theme
left join vocab_source  vs on vs.code = d.source_code
left join vocab_licence vl on vl.code = d.licence
left join dataset_geo   dg on dg.dataset_id = d.id
group by d.id, vt.label, vs.label, vl.reuse_ok;

-- ─────────────────────────────────────────────────────────────
-- Row-Level Security: only approved rows are public; restricted hides access_url
-- (Enforced at the API layer too; see web/ and the PostgREST policies.)
-- ─────────────────────────────────────────────────────────────
alter table dataset enable row level security;

-- Anonymous/internal read: approved rows that are not restricted
drop policy if exists dataset_read_approved on dataset;
create policy dataset_read_approved on dataset
  for select using (status = 'approved' and sensitivity in ('public','internal'));

-- Note: 'restricted' rows are returned by a dedicated RPC that nulls access_url;
-- curators use the service_role key (bypasses RLS) for the approval queue.
