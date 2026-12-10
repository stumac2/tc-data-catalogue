-- Sources for the two river basin placeholder records.
begin;
insert into vocab_source (code, label, url) values
  ('hydrosheds','HydroSHEDS / HydroBASINS (WWF)', 'https://www.hydrosheds.org'),
  ('did','Department of Irrigation and Drainage Malaysia (DID)', 'https://www.water.gov.my')
on conflict (code) do nothing;
commit;
