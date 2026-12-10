-- Catalogue external sources alongside the portal's own layers.
--
-- Every record so far was scanned from the Analytics Portal, and the upsert
-- key for all of them is portal_layer_id. External records have no portal
-- layer, so they need a key of their own and a flag saying which kind of
-- record they are. Run this once, before the ext_* parts.
--
-- Safe to re-run. Existing rows take catalogue_class 'portal' from the
-- default and are not otherwise touched.

begin;

-- 1. The origin flag the panel asked for. The existing `origin` column means
--    how the data was acquired (open | sharepoint | internal); this one says
--    whether the record describes a Think City holding or a published source.
alter table dataset add column if not exists catalogue_class text not null default 'portal';

do $$ begin
  alter table dataset add constraint dataset_catalogue_class_ck
    check (catalogue_class in ('portal','external'));
exception when duplicate_object then null; end $$;

-- 2. A stable natural key for records that have no portal layer, so an
--    external load is idempotent the way the portal load already is.
--    NULLs are distinct in a unique index, so the 184 portal rows are
--    unaffected.
alter table dataset add column if not exists external_key text;
create unique index if not exists dataset_external_uix on dataset (external_key);

-- 3. Vocabulary the external records need.
insert into vocab_format (code, label) values
  ('parquet','Apache Parquet'),
  ('api','Web API')
on conflict (code) do nothing;

insert into vocab_licence (code, label, reuse_ok, url) values
  ('ogl-uk','Open Government Licence (UK)', true,
   'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/')
on conflict (code) do nothing;

insert into vocab_source (code, label, url) values
  ('osm','OpenStreetMap contributors', 'https://www.openstreetmap.org'),
  ('hdx','Humanitarian Data Exchange', 'https://data.humdata.org'),
  ('worldclim','WorldClim', 'https://worldclim.org'),
  ('zenodo','Zenodo', 'https://zenodo.org'),
  ('jmm','Department of Museums Malaysia (JMM)', 'https://www.jmm.gov.my'),
  ('jwn','Jabatan Warisan Negara (JWN)', 'https://www.heritage.gov.my'),
  ('motac','Ministry of Tourism, Arts and Culture (MOTAC)', 'https://www.motac.gov.my'),
  ('unesco','UNESCO World Heritage Centre', 'https://whc.unesco.org'),
  ('planmalaysia','PLANMalaysia', 'https://www.planmalaysia.gov.my'),
  ('mygdi','MyGDI / Land, Survey and Geospatial Division', 'https://www.mygdi.gov.my'),
  ('nerc-eidc','NERC Environmental Information Data Centre', 'https://eidc.ac.uk'),
  ('doe','Department of Environment Malaysia (DOE)', 'https://www.doe.gov.my')
on conflict (code) do nothing;

commit;
