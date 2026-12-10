"""Catalogue records for open sources outside the Analytics Portal.

Every record in the catalogue so far was scanned from the portal, so the Atlas
describes Think City's holdings rather than what is available to Malaysia. The
expert panel's Data Atlas review recommended closing that gap and sorted the
sources into three groups by how they would be ingested:

  group 1  API, straightforward   - data.gov.my / OpenDOSM; a catalogue id, a
                                    Parquet endpoint, a stated licence
  group 2  open but awkward       - published openly, no clean machine route
                                    at district level; download and extract
  group 3  needs a conversation   - restricted or unclear access; catalogued
                                    so the Atlas records what exists

Records carry catalogue_class 'external' and an external_key, because they have
no portal_layer_id to upsert on. They are written as status 'draft': the
provenance below is as stated by each publisher, and a curator should approve
before they appear in the Atlas.

Confidence is set by how the metadata was obtained:
  0.95  read from the publisher's own catalogue page on 2026-12-10
  0.85  read from a publisher page, but not from the data itself
  0.50  read from secondary descriptions only - the panel flagged these as
        unverified and they should be confirmed with the custodian

Usage:  python ingest/external_sources.py --out data/external_records.json
"""
import argparse
import json

PORTAL = "https://stumac2.github.io/Analytics-Portal/"


def rec(key, group, title, desc, theme, res, src, url, fmt, lic, **kw):
    r = dict(
        external_key=key, catalogue_class="external", ingest_group=group,
        title=title, description=desc, theme=theme,
        keywords=kw.get("keywords", []),
        spatial_resolution=res,
        time_start=kw.get("time_start"), time_end=kw.get("time_end"),
        update_frequency=kw.get("update_frequency"),
        source_code=src, access_url=url, format=fmt, licence=lic,
        sensitivity="public",
        availability=kw.get("availability", "available"),
        portal_layer_id=None, origin="open",
        unit=kw.get("unit"), value_min=None, value_max=None,
        ai_confidence=kw.get("confidence", 0.85),
        status="draft",
        geo=["MYS"],
        lineage=kw.get("lineage", []),
    )
    return r


RECORDS = [

    # ── Group 1 ─ data.gov.my / OpenDOSM: catalogue id, Parquet, stated licence ──

    rec("dosm:population_district", 1,
        "Population by district, Malaysia",
        "Annual district population by sex, age group and ethnicity, published at "
        "160 administrative districts across 16 states. Refreshes annually, unlike "
        "the Census 2020 tables several portal indicators still rest on. "
        "Source: DOSM, OpenDOSM data catalogue; CSV and Parquet at storage.dosm.gov.my "
        "and a JSON API at api.data.gov.my/data-catalogue?id=population_district. "
        "Stated coverage 2020-2026; next release stated as 31 Oct 2027.",
        "social", "district", "dosm",
        "https://open.dosm.gov.my/data-catalogue/population_district",
        "parquet", "cc-by-4.0",
        keywords=["population", "district", "demography", "dosm", "annual"],
        time_start="2020-01-01", time_end="2026-12-31",
        update_frequency="annual", unit="persons", confidence=0.95,
        lineage=[["feeds", "demo_pop"], ["feeds", "demo_pd"]]),

    rec("dosm:deaths_district_sex", 1,
        "Annual deaths by district and sex, Malaysia",
        "Deaths and crude death rate per 1,000 population for each district and sex, "
        "by the deceased's usual residence. Published at 160 administrative districts; "
        "DOSM notes the district count rose from 147 to 160 in 2021, so a series "
        "crossing that year is not on one geography. "
        "Source: DOSM via the National Registration Department; CSV and Parquet at "
        "storage.dosm.gov.my/demography. Data as of 2025; next release 31 Oct 2027.",
        "social", "district", "dosm",
        "https://open.dosm.gov.my/data-catalogue/deaths_district_sex",
        "parquet", "cc-by-4.0",
        keywords=["deaths", "mortality", "district", "vital statistics", "dosm"],
        time_end="2025-12-31", update_frequency="annual",
        unit="deaths and deaths per 1,000", confidence=0.95,
        lineage=[["feeds", "demo_drt"]]),

    rec("dosm:schools_district", 1,
        "Number of schools by district, Malaysia",
        "Counts of schools and institutions by district, education stage (primary, "
        "secondary, tertiary) and school type, from the Ministry of Education's EMIS. "
        "Published at 160 administrative districts, with state rows carrying 'All "
        "Districts'. Teacher education institutes, polytechnics and community colleges "
        "are available at national level only. A count where the RPI currently uses a "
        "distance threshold. "
        "Source: DOSM; CSV and Parquet at storage.data.gov.my/education. Data as of "
        "2025; next release 31 Dec 2027.",
        "placemaking", "district", "dosm",
        "https://open.dosm.gov.my/data-catalogue/schools_district",
        "parquet", "cc-by-4.0",
        keywords=["schools", "education", "district", "amenities", "dosm"],
        time_end="2025-12-31", update_frequency="annual",
        unit="schools", confidence=0.95),

    rec("dosm:crime_district", 1,
        "Crimes by district, Malaysia",
        "Counts by crime category and type, compiled to the UN's International "
        "Classification of Crime for Statistical Purposes. "
        "PUBLISHED AT POLICE DISTRICT, NOT ADMINISTRATIVE DISTRICT - DOSM's own "
        "metadata states the police district 'is different from the administrative "
        "district'. Joining on district name will be wrong in places: 152 police "
        "districts against 160 administrative ones, five name mismatches, one police "
        "district covering two administrative districts, and the Kuala Lumpur police "
        "districts absent from the administrative list entirely. Use the crosswalk "
        "before joining. "
        "Source: DOSM; CSV and Parquet at storage.data.gov.my/publicsafety. Data as of "
        "31 Dec 2023; next release stated as 31 Dec 2027.",
        "social", "district", "dosm",
        "https://open.dosm.gov.my/data-catalogue/crime_district",
        "parquet", "cc-by-4.0",
        keywords=["crime", "police district", "safety", "dosm", "crosswalk"],
        time_end="2023-12-31", update_frequency="annual",
        unit="offences", confidence=0.95),

    rec("dosm:hh_access_amenities", 1,
        "Household access to basic amenities by state and district",
        "Percentage of households with electricity, piped water and sanitary latrines, "
        "tabulated from the Household Income and Expenditure Survey. Already the basis "
        "of portal indicators for electricity access and treated piped water, which the "
        "catalogue held only as derived layers until now. HIES runs at least twice in "
        "any five years, so this is not an annual series despite the annual date field. "
        "Source: DOSM; Parquet at storage.dosm.gov.my/hies/hh_access_amenities.parquet.",
        "social", "district", "dosm",
        "https://open.dosm.gov.my/data-catalogue/hh_access_amenities",
        "parquet", "cc-by-4.0",
        keywords=["amenities", "electricity", "water", "sanitation", "hies", "district"],
        update_frequency="per survey round", unit="% of households", confidence=0.95,
        lineage=[["feeds", "ind_phy_electricity"], ["feeds", "ind_phy_piped_water"]]),

    rec("dosm:air_pollution", 1,
        "Monthly air pollution, Malaysia",
        "Monthly averages compiled from hourly observations at Department of Environment "
        "monitoring stations. The catalogue page does not state whether the published "
        "table is by state, district or station, so the geography must be read from the "
        "file before use - it is recorded here as unstated rather than guessed. The page "
        "also carries an inconsistency: data as of 31 Dec 2024, last updated 30 Sep 2026. "
        "Source: DOSM, from DOE; CSV and Parquet, with the open API.",
        "climate", None, "dosm",
        "https://open.dosm.gov.my/data-catalogue/air_pollution",
        "parquet", "cc-by-4.0",
        keywords=["air quality", "pollution", "doe", "monthly", "dosm"],
        time_end="2024-12-31", update_frequency="monthly", confidence=0.85),

    # ── Group 2 ─ open, but no clean machine route at district level ──

    rec("dosm:my_local_stats", 2,
        "My Local Stats, Malaysia, State and Administrative District",
        "DOSM's district statistical series: 101 indicators at administrative district "
        "level across 156 districts, with an interactive platform and one publication per "
        "district. Published indicators include clinics, police and fire stations, service "
        "centres for persons with disabilities, children and the elderly, and public "
        "toilets - the closest thing in Malaysian open data to a ready-made measure of "
        "institutional and service capacity, which the RPI has none of. "
        "The constraint is format, not licence: it is published as an interactive "
        "visualisation and as publications, not as a downloadable table, so ingest means "
        "extraction. The 2025 edition covers 23 domains.",
        "social", "district", "dosm",
        "https://www.dosm.gov.my/portal-main/release-archive/"
        "my-local-stats--malaysia-state--administrative-district",
        "pdf", "gov-open",
        keywords=["my local stats", "district", "amenities", "services", "dosm"],
        update_frequency="annual", confidence=0.85),

    rec("dosm:sdg_district", 2,
        "SDG Indicators, Malaysia, state and district series",
        "Malaysia's national Sustainable Development Goal indicator series. The 2023 "
        "report carried 196 indicators, of which 82 are published at state level and 26 "
        "at district level. For an index looking for externally validated measures this is "
        "the most defensible source available: maintained annually by the national "
        "statistics office and aligned to a framework partners already report against. "
        "Published as a report rather than as a district table, so the 26 district series "
        "need extracting.",
        "social", "district", "dosm",
        "https://www.dosm.gov.my/portal-main/release-content/"
        "sustainable-development-goals-sdg-indicators--malaysia--state2024",
        "pdf", "gov-open",
        keywords=["sdg", "indicators", "district", "dosm", "benchmark"],
        update_frequency="annual", confidence=0.80),

    rec("worldclim:cmip6_downscaled", 2,
        "WorldClim 2.1 downscaled CMIP6 climate projections",
        "Future monthly temperature and precipitation downscaled to 30 arc-seconds, by "
        "global climate model, shared socioeconomic pathway and twenty-year period. "
        "This is the forward-looking gap in both the Atlas and the RPI: every climate "
        "layer in the portal is observed and every climate indicator in the index is a "
        "historical climatology. One Malaysia file, SSP1-2.6 for 2021-2040, already sits "
        "in Think City's SharePoint; adding the remaining pathways would let the index "
        "carry a range rather than a single path.",
        "climate", "raster", "worldclim",
        "https://worldclim.org/data/cmip6/cmip6climate.html",
        "geotiff", "cc-by-4.0",
        keywords=["cmip6", "projection", "ssp", "downscaled", "future climate"],
        time_start="2021-01-01", time_end="2040-12-31",
        update_frequency="per release", confidence=0.85),

    rec("osm:malaysia_hdx", 2,
        "OpenStreetMap feature extracts for Malaysia, via HDX",
        "GIS-ready country extracts of roads, buildings, points of interest and "
        "waterways, cut to Malaysia and republished on the Humanitarian Data Exchange. "
        "The portal already derives at least four layers from OpenStreetMap - walkability "
        "and amenity measures among them - and an Atlas user cannot currently see that "
        "dependency, because only the derived layers are catalogued. Cataloguing the "
        "extracts makes the upstream visible and gives anyone wanting raw features a "
        "route to them. ODbL requires share-alike on derived databases.",
        "placemaking", None, "osm",
        "https://data.humdata.org/organization/hot",
        "shp", "odbl",
        keywords=["openstreetmap", "osm", "buildings", "roads", "amenities", "hdx"],
        update_frequency="continuous", confidence=0.85),

    rec("nerc-eidc:landuse_peninsular_2018", 2,
        "Land use map of Peninsular Malaysia 2018, 25 m grid",
        "Gridded land use at 25 m, reclassified from PLANMalaysia polygon data and "
        "published by NERC's Environmental Information Data Centre under the Open "
        "Government Licence. This is the usable open derivative of land use data that is "
        "otherwise not open by default. Peninsula only - it covers neither Sabah nor "
        "Sarawak, so any indicator built from it would be missing 56 of 160 districts.",
        "placemaking", "raster", "nerc-eidc",
        "https://www.data.gov.uk/dataset/"
        "a-land-use-map-of-peninsular-malaysia-for-the-year-2018-25m-grid",
        "geotiff", "ogl-uk",
        keywords=["land use", "peninsular malaysia", "planmalaysia", "raster", "2018"],
        time_start="2018-01-01", time_end="2018-12-31",
        update_frequency="one-off", confidence=0.90),

    rec("zenodo:infra_climate_starter_kit", 2,
        "Infrastructure Climate Resilience Data Starter Kit for Malaysia",
        "An assembly of global open hazard and infrastructure datasets pre-cut to "
        "Malaysia: built-up area, roads, railways, power plants and transmission lines. "
        "Worth treating as a shortcut rather than a source - a quick way to see what "
        "exists before deciding what to pull from each original publisher, since anything "
        "used in anger should be traced back to its own upstream.",
        "climate", None, "zenodo",
        "https://zenodo.org/records/16540202",
        "other", "cc-by-4.0",
        keywords=["infrastructure", "hazard", "resilience", "zenodo", "starter kit"],
        update_frequency="one-off", confidence=0.80),

    rec("doe:apims", 2,
        "Air Pollutant Index Management System (APIMS), live",
        "The Department of Environment's live Air Pollutant Index from 68 continuous "
        "monitoring stations nationally - a denser network than the meteorological "
        "stations the RPI currently interpolates its climate indicators from, though "
        "still sparse for district work. DOE has publicly advised that its index rather "
        "than international platforms should be the reference for Malaysian air quality, "
        "because the calculation methods differ. Station-level, not district: it answers "
        "a different question from the DOSM monthly series, which is why both are "
        "catalogued.",
        "climate", "point", "doe",
        "https://apims.doe.gov.my",
        "api", "gov-open",
        keywords=["api", "air quality", "apims", "doe", "stations", "live"],
        update_frequency="hourly", confidence=0.80),

    rec("jmm:museums_open_data", 2,
        "Department of Museums Malaysia open data",
        "Museums under JMM administration, with visitor statistics by year and by origin "
        "(local and foreign), plus collection and conservation series. The visitor series "
        "is the most interesting unused measure in this theme: asset counts say what a "
        "district has, visitor numbers say whether anyone goes, and the second is the "
        "stronger measure for a placemaking or resilience argument. Covers the 22 museums "
        "JMM administers, not Malaysia's museums as a whole, and is published per museum "
        "rather than coded to district.",
        "heritage", "point", "jmm",
        "https://www.jmm.gov.my/en/content/open-data",
        "xlsx", "gov-open",
        keywords=["museums", "visitors", "heritage", "culture", "jmm"],
        update_frequency="annual", confidence=0.85),

    rec("unesco:world_heritage_my", 2,
        "UNESCO World Heritage properties in Malaysia",
        "The inscribed properties: the historic cities of George Town and Melaka, the "
        "Lenggong Valley archaeological heritage, Gunung Mulu National Park and Kinabalu "
        "Park. Small in number and high in significance - a natural anchor layer rather "
        "than the basis of an indicator, since four or five sites across 160 districts "
        "cannot discriminate between places. Reuse terms are UNESCO's own and should be "
        "confirmed before redistribution.",
        "heritage", "point", "unesco",
        "https://whc.unesco.org/en/statesparties/my",
        "json", "unknown",
        keywords=["unesco", "world heritage", "george town", "melaka", "lenggong"],
        update_frequency="as inscribed", confidence=0.80),

    rec("motac:culture_sector", 2,
        "MOTAC culture sector statistics",
        "Sector statistics across Jabatan Warisan Negara, the Department of Museums, "
        "JKKN, the National Archives and the National Library, published as data books. "
        "Sector-level rather than site-level, so it describes the national culture "
        "portfolio rather than any district. "
        "NOT VERIFIED: identified from a published data book rather than from a live "
        "catalogue. Confirm the current release and its contents with MOTAC before "
        "planning around it.",
        "heritage", "country", "motac",
        "https://www.motac.gov.my",
        "pdf", "gov-open",
        keywords=["motac", "culture", "arts", "sector statistics", "unverified"],
        update_frequency="annual", confidence=0.50),

    # ── Group 3 ─ restricted or unclear access; catalogued as known sources ──

    rec("jwn:heritage_register", 3,
        "National Heritage Register, Jabatan Warisan Negara",
        "Malaysia's statutory register of gazetted sites, buildings, objects and "
        "intangible heritage - exactly the kind of authoritative national list a "
        "catalogue wants, published as category PDFs rather than as data. The portal's "
        "Heritage Atlas was built by scraping and geocoding it: 67 sites scraped, 44 "
        "geocoded with confidence, 5 approximate, 16 unresolved. The 16 are mostly Kuala "
        "Lumpur colonial government buildings listed under Malay administrative names that "
        "no geocoder resolves, which is a names problem rather than a technical one. "
        "Recommended: approach JWN for a structured extract rather than continuing to "
        "scrape, which would convert the weakest theme in the Atlas into one with an "
        "authoritative national source behind it.",
        "heritage", "point", "jwn",
        "https://www.heritage.gov.my/en/kenali-daftar-warisan.html",
        "pdf", "gov-open",
        keywords=["heritage register", "gazetted", "jwn", "warisan", "scraped"],
        update_frequency="as gazetted", confidence=0.90),

    rec("planmalaysia:iplan", 3,
        "PLANMalaysia I-Plan integrated land use",
        "Integrated land use data covering 101 local authorities, presented at FOSS4G "
        "2025 as built on open geospatial technologies. The underlying polygons are not "
        "open by default; access terms need settling with PLANMalaysia. Catalogued as a "
        "known source with restricted access so the Atlas records what exists rather than "
        "only what Think City holds. "
        "NOT VERIFIED: access terms and current district coverage were read from "
        "secondary descriptions, not from the system itself.",
        "placemaking", "district", "planmalaysia",
        "https://www.planmalaysia.gov.my",
        "other", "restricted",
        keywords=["land use", "planmalaysia", "iplan", "restricted", "unverified"],
        update_frequency="unknown", availability="restricted", confidence=0.50),

    # ── Placeholders: known to be needed, not yet held ──────────────────────

    rec("hydrosheds:hydrobasins_my", 2,
        "River basin boundaries, Malaysia (HydroBASINS)",
        "PLACEHOLDER - RECORDED AS A GAP, NOT YET INGESTED. "
        "Nested drainage basin polygons derived from HydroSHEDS, available globally at "
        "twelve levels of nesting; levels 6 and 7 are the usual choice for national work. "
        "No basin, watershed or catchment layer exists anywhere in the portal or the "
        "Atlas, which for a flood-exposed country is the most conspicuous gap in the "
        "catalogue. It is needed because the index treats 160 districts as independent "
        "when flooding propagates along drainage, not along administrative boundaries. "
        "Distributed under the HydroSHEDS licence, which permits non-commercial and "
        "commercial use with attribution; confirm the current terms before redistribution. "
        "To fill: fetch from data.hydrosheds.org, clip to Malaysia, and decide whether "
        "basins enter as a base layer or as a unit of analysis in their own right.",
        "climate", None, "hydrosheds",
        "https://www.hydrosheds.org/products/hydrobasins",
        "shp", "unknown",
        keywords=["river basin", "watershed", "catchment", "hydrology", "placeholder", "gap"],
        update_frequency="per release", availability="gap", confidence=0.80),

    rec("did:river_basins_my", 3,
        "River basin boundaries, Malaysia (DID)",
        "PLACEHOLDER - RECORDED AS A GAP, NOT YET HELD. "
        "The Department of Irrigation and Drainage holds Malaysia's authoritative river "
        "basin delineation, used for national flood management and water resource "
        "planning. It is the correct source for anything operational, where HydroBASINS "
        "is a modelled global derivative that will not match DID's official boundaries. "
        "Not published as open data; access needs an approach to the department. "
        "Catalogued now so the Atlas records what exists rather than only what Think City "
        "can reach.",
        "climate", None, "did",
        "https://www.water.gov.my",
        "other", "restricted",
        keywords=["river basin", "did", "drainage", "authoritative", "placeholder", "restricted"],
        update_frequency="unknown", availability="restricted", confidence=0.50),

    rec("mygdi:geospatial", 3,
        "MyGDI national geospatial data infrastructure",
        "The formal route to authoritative cadastral and topographic layers through the "
        "Land, Survey and Geospatial Division. It operates under the Fees Act 1951 for "
        "survey and mapping data rather than as an open portal, so it belongs in the "
        "Atlas as a known source with restricted access rather than as something to "
        "ingest. "
        "NOT VERIFIED: access terms were read from secondary descriptions, not from the "
        "system itself.",
        "placemaking", None, "mygdi",
        "https://www.nres.gov.my/en-my/Core/Geospatial/Pages/default.aspx",
        "other", "restricted",
        keywords=["mygdi", "geospatial", "cadastral", "restricted", "unverified"],
        update_frequency="unknown", availability="restricted", confidence=0.50),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/external_records.json")
    args = ap.parse_args()

    keys = [r["external_key"] for r in RECORDS]
    assert len(keys) == len(set(keys)), "duplicate external_key"

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(RECORDS, fh, indent=1, ensure_ascii=False)

    import collections
    print(f"records: {len(RECORDS)}")
    print("by group:", dict(sorted(collections.Counter(
        r["ingest_group"] for r in RECORDS).items())))
    print("by theme:", dict(collections.Counter(r["theme"] for r in RECORDS)))
    print("by source:", dict(collections.Counter(r["source_code"] for r in RECORDS)))
    print("lineage edges:", sum(len(r["lineage"]) for r in RECORDS))
    print(f"written to {args.out}")


if __name__ == "__main__":
    main()
