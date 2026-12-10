-- Adds NAPIC to the source vocabulary. Run once, before db/load/housing_01.sql.
-- Safe to re-run: the insert does nothing if the code is already there.
insert into vocab_source (code, label, url) values
  ('napic', 'National Property Information Centre (NAPIC/JPPH)',
   'https://napic.jpph.gov.my/')
on conflict (code) do nothing;

notify pgrst, 'reload schema';
