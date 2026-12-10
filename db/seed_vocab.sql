-- Controlled vocabularies. Code reads these tables; it never hard-codes the lists.

-- Themes = the 5 Communities of Practice
insert into vocab_theme (code, label) values
  ('placemaking','Placemaking & Urban Design'),
  ('climate','Climate Resilience'),
  ('social','Social Resilience'),
  ('heritage','Heritage, Culture & Arts'),
  ('activate','Activate & Manage')
on conflict (code) do nothing;

-- Formats
insert into vocab_format (code, label) values
  ('csv','CSV'), ('xlsx','Excel workbook'), ('geojson','GeoJSON'),
  ('shp','Shapefile'), ('gpkg','GeoPackage'), ('geotiff','GeoTIFF / raster'),
  ('xyz','XYZ raster tiles'), ('pdf','PDF'), ('json','JSON'),
  ('wms','OGC web service'), ('other','Other')
on conflict (code) do nothing;

-- Licences
insert into vocab_licence (code, label, reuse_ok, url) values
  ('cc-by-4.0','CC BY 4.0', true,  'https://creativecommons.org/licenses/by/4.0/'),
  ('cc-by-sa-4.0','CC BY-SA 4.0', true, 'https://creativecommons.org/licenses/by-sa/4.0/'),
  ('cc0','CC0 / public domain', true, 'https://creativecommons.org/publicdomain/zero/1.0/'),
  ('odbl','ODbL', true, 'https://opendatacommons.org/licenses/odbl/'),
  ('gov-open','Government open data', true, null),
  ('internal','Internal use only', false, null),
  ('restricted','Restricted / agreement required', false, null),
  ('unknown','Licence unknown', false, null)
on conflict (code) do nothing;

-- Sources (the real upstreams behind the Analytics Portal layers)
insert into vocab_source (code, label, url) values
  ('think-city','Think City (internally produced)', 'https://thinkcity.com.my'),
  ('dosm','Department of Statistics Malaysia (DOSM)', 'https://open.dosm.gov.my'),
  ('geoboundaries','geoBoundaries', 'https://www.geoboundaries.org'),
  ('gee','Google Earth Engine (derived)', 'https://earthengine.google.com'),
  ('landsat','Landsat 8/9 (USGS/NASA)', 'https://www.usgs.gov/landsat-missions'),
  ('sentinel-2','Copernicus Sentinel-2', 'https://sentinel.esa.int'),
  ('sentinel-5p','Copernicus Sentinel-5P', 'https://sentinel.esa.int'),
  ('viirs','VIIRS DNB nightlights (NOAA)', 'https://www.earthdata.nasa.gov'),
  ('hansen','Hansen Global Forest Change (UMD)', 'https://glad.earthengine.app'),
  ('jrc','JRC Global Surface Water', 'https://global-surface-water.appspot.com'),
  ('srtm','SRTM elevation (NASA)', 'https://www.earthdata.nasa.gov'),
  ('era5','ERA5-Land (Copernicus/ECMWF)', 'https://cds.climate.copernicus.eu'),
  ('chirps','CHIRPS precipitation', 'https://www.chc.ucsb.edu/data/chirps'),
  ('modis','MODIS/VIIRS fire (NASA)', 'https://firms.modaps.eosdis.nasa.gov'),
  ('worldpop','WorldPop', 'https://www.worldpop.org'),
  ('ghsl','GHSL built-up (EC JRC)', 'https://ghsl.jrc.ec.europa.eu'),
  ('esa-worldcover','ESA WorldCover', 'https://esa-worldcover.org'),
  ('csp','Conservation Science Partners - Global Human Modification', 'https://www.csp-inc.org'),
  ('map-oxford','Malaria Atlas Project / Oxford - accessibility surfaces', 'https://malariaatlas.org'),
  ('nasa','NASA (Global Landslide Susceptibility)', 'https://www.earthdata.nasa.gov'),
  ('metmalaysia','Malaysian Meteorological Department (MetMalaysia)', 'https://www.met.gov.my'),
  ('mida','Malaysian Investment Development Authority (MIDA)', 'https://www.mida.gov.my'),
  ('st-energy','Energy Commission (Suruhanjaya Tenaga)', 'https://www.st.gov.my'),
  ('other','Other / unspecified', null)
on conflict (code) do nothing;
