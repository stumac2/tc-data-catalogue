"""Catalogue records for the district-level housing sources.

The Atlas held nothing on housing until now, which is a sizeable gap: NAPIC
and the Census between them publish housing stock, prices, incoming supply,
dwelling type, vacancy and condition at or near district level, and the
Resilient Places Index had used none of it.

Nine records. Six are in hand and parsed; three are catalogued because they
exist and matter, not because they are usable yet.

The recurring problem with NAPIC is geography. NAPIC does not report every
state by administrative district: Sarawak comes by Bahagian (12 divisions
against roughly 40 districts), Kelantan by Jajahan, Sabah by Daerah, and
Kuala Lumpur, Perlis and Putrajaya by mukim, bandar or presint. That is why
the stock and price records reach 76 and 122 districts of 160 and the MHPI
district series reaches 46 units, and why a median-multiple affordability
indicator could not be scored. Each record states its own reach.

Records carry catalogue_class 'external' and an external_key. They are
written as status 'draft': a curator should approve before they appear.

Confidence:
  0.95  parsed from the publisher's own file, counts reconciled against the
        publisher's stated national totals
  0.85  read from the publisher's page, not yet from the data
  0.50  existence established, terms of access not

Usage:  python ingest/housing_sources.py --out data/housing_records.json
"""
import argparse
import collections
import json

NAPIC = "https://napic.jpph.gov.my/"
DOSM = "https://www.dosm.gov.my/"


def rec(key, group, title, desc, res, src, url, fmt, lic, **kw):
    return dict(
        external_key=key, catalogue_class="external", ingest_group=group,
        title=title, description=desc, theme="placemaking",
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


RECORDS = [

    # ── In hand and parsed ──────────────────────────────────────────────

    rec("napic:residential_stock", 2,
        "Residential property stock and incoming supply, Malaysia",
        "Existing residential stock and incoming supply by dwelling type, "
        "published quarterly. Covers single and double-storey terraced, "
        "semi-detached, detached, townhouse, cluster, low-cost house and "
        "flat, condominium and apartment. Parsed for Q3 2026: 76 of the "
        "portal's 160 administrative districts, because NAPIC reports "
        "Sarawak by Bahagian, Kelantan by Jajahan, Sabah by Daerah, and "
        "Kuala Lumpur by mukim. National existing stock reconciles to "
        "6,594,038 units. Feeds the Urban Form layers 'formal stock per "
        "capita' and 'incoming supply'.",
        "district",
        "napic", NAPIC + "ms/penerbitan", "xlsx", "gov-open",
        keywords=["housing", "housing stock", "incoming supply", "NAPIC",
                  "dwelling type", "property"],
        time_start="1990-01-01", time_end="2026-12-31", update_frequency="quarterly",
        unit="dwelling units", confidence=0.95),

    rec("napic:residential_price_schedule", 2,
        "Residential property price schedule by district, Malaysia",
        "Mean, median and percentile transacted house prices with the "
        "transaction count behind each, by district. 122 districts. "
        "Transaction counts are thin outside the larger markets: 35 "
        "districts have fewer than 30 recorded transactions and the "
        "minimum is 1, which is why a median-multiple affordability "
        "indicator and a price-skew indicator were both tested and left "
        "unscored in RPI v1.2.",
        "district",
        "napic", NAPIC + "ms/penerbitan", "xlsx", "gov-open",
        keywords=["house prices", "affordability", "NAPIC", "property",
                  "median price", "transactions"],
        time_start="2024-01-01", time_end="2024-12-31", update_frequency="annual",
        unit="MYR", confidence=0.95),

    rec("napic:mhpi_district", 2,
        "Malaysian House Price Index (IHRM), terraced houses by district",
        "Quarterly house price index and transacted price for terraced "
        "houses, 46 district and region units, 2019Q1 to 2026Q2 - 30 "
        "quarters. Tables VII and VIII of the MHPI publication. The only "
        "district-level housing TIME SERIES available, so the only source "
        "from which price volatility can be measured: Tawau swings widest "
        "(standard deviation 6.9 points of annual change, range -15.9% to "
        "+12.2%), Melaka Tengah and Petaling are steadiest. Coverage is "
        "urban-weighted - Sabah 3 units, Sarawak 3, Kelantan 1, and Kuala "
        "Lumpur appears as three mukim groupings - and five units are "
        "amalgams such as Kota Tinggi/Pontian and Jerantut-Lipis-Raub. "
        "Too thin and too uneven to score; catalogued as a layer.",
        "district",
        "napic", NAPIC + "ms/archives/indeks-harga-dan-sewaan-harta-tanah",
        "xlsx", "gov-open",
        keywords=["house price index", "MHPI", "IHRM", "volatility",
                  "terraced", "NAPIC", "time series"],
        time_start="2019-01-01", time_end="2026-12-31", update_frequency="quarterly",
        unit="index (base 2010=100) and MYR", confidence=0.95),

    rec("dosm:census2020_lq_table1", 1,
        "Living quarters by administrative district, 1970 to 2025",
        "Count of living quarters per district across seven census rounds "
        "- 1970, 1980, 1991, 2000, 2010, 2020 and the 2025 projection. "
        "The long series behind the Urban Form 'living quarters growth' "
        "layer.",
        "district",
        "dosm", DOSM + "portal-main/release-document-log?release_document_id=19053",
        "xlsx", "cc-by-4.0",
        keywords=["census", "living quarters", "housing stock", "DOSM",
                  "time series"],
        time_start="1970-01-01", time_end="2025-12-31", update_frequency="decennial",
        unit="living quarters", confidence=0.95),

    rec("dosm:census2020_lq_table3", 1,
        "Living quarters, households and population by type and district, "
        "2010 and 2020",
        "The richest single housing table DOSM publishes at district "
        "level: living quarters, households and population, each broken "
        "down by fifteen types of living quarter, for both 2010 and 2020. "
        "Source of two RPI v1.2 indicators - substandard housing share "
        "and household crowding - and of four Urban Form layers. Parse "
        "validated against the published national totals: population "
        "32,447,385, living quarters 9,614,139, longhouses 90,278, "
        "terraced 3,598,545, high-rise 2,084,795.",
        "district",
        "dosm", DOSM + "portal-main/release-document-log?release_document_id=19055",
        "xlsx", "cc-by-4.0",
        keywords=["census", "living quarters", "households", "overcrowding",
                  "substandard housing", "longhouse", "dwelling type", "DOSM"],
        time_start="2010-01-01", time_end="2020-12-31", update_frequency="decennial",
        unit="living quarters, households, persons", confidence=0.95),

    rec("dosm:census2020_lq_table5", 1,
        "Vacant housing units by type and reason for vacancy, by district",
        "1,852,482 vacant housing units nationally, split by reason: newly "
        "completed and for sale or rent, awaiting repair or renovation, "
        "holiday or second home, homestay, and seasonal worker housing. "
        "153 of 160 districts. Behind the Urban Form 'vacancy rate' layer. "
        "Not scored in the index: the reasons pull in opposite directions, "
        "so Cameron Highlands and rural Sarawak both rank high - the first "
        "on holiday homes, the second on out-migration.",
        "district",
        "dosm", DOSM + "portal-main/release-document-log?release_document_id=19057",
        "xlsx", "cc-by-4.0",
        keywords=["census", "vacancy", "empty homes", "housing", "DOSM"],
        time_start="2020-01-01", time_end="2020-12-31", update_frequency="decennial",
        unit="housing units", confidence=0.95),

    # ── Catalogued, not yet usable ──────────────────────────────────────

    rec("napic:unsold_overhang", 2,
        "Unsold residential property and overhang, Malaysia",
        "Unsold completed units (the 'overhang'), unsold under "
        "construction, and unsold not yet constructed. The standard "
        "measure of residential oversupply and the natural partner to the "
        "incoming supply series already held. Published alongside the "
        "stock tables; not yet extracted. Expected to carry the same "
        "district coverage limit as the stock table.",
        "district",
        "napic", NAPIC + "ms/penerbitan", "xlsx", "gov-open",
        keywords=["overhang", "unsold", "oversupply", "NAPIC", "housing"],
        time_start="2004-01-01", time_end="2026-12-31", update_frequency="quarterly",
        availability="gap",
        unit="dwelling units", confidence=0.85),

    rec("napic:district_transaction_counts", 3,
        "Residential transaction counts by district, Malaysia",
        "Transaction volumes per district, needed to put a confidence "
        "bound on any price-derived indicator. The published price "
        "schedule carries a count per district but 35 of 122 are under 30 "
        "and the minimum is 1, which is what blocks both the "
        "median-multiple affordability measure and the price-skew "
        "measure from entering the index. A fuller series, or a longer "
        "pooling window, would unblock both. NAPIC takes data requests at "
        "napic.jpph.gov.my/ms/permohonan-data.",
        "district",
        "napic", NAPIC + "ms/permohonan-data", "other", "restricted",
        keywords=["transactions", "affordability", "median multiple",
                  "NAPIC", "data request"],
        update_frequency="unknown",
        availability="restricted",
        unit="transactions", confidence=0.50),

    rec("dosm:hies_district_income", 1,
        "Household income by administrative district",
        "District median and mean household income from the Household "
        "Income and Expenditure Survey. Held here because it is the "
        "denominator of any affordability measure: paired with the NAPIC "
        "median price it gives the median multiple, which reaches 114 of "
        "160 districts and only 65 at a transaction count of 50 or more. "
        "On that partial coverage the least affordable districts are "
        "Kuala Krai at 9.0 times income, Tumpat 7.5 and Pasir Mas 7.4 - "
        "Kelantan and Sarawak, not Kuala Lumpur.",
        "district",
        "dosm", "https://open.dosm.gov.my/data-catalogue/hies_district",
        "parquet", "cc-by-4.0",
        keywords=["income", "HIES", "affordability", "median multiple", "DOSM"],
        time_start="2022-01-01", time_end="2024-12-31", update_frequency="biennial",
        unit="MYR per month", confidence=0.95,
        lineage=[["feeds", "napic:residential_price_schedule"]]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/housing_records.json")
    args = ap.parse_args()

    keys = [r["external_key"] for r in RECORDS]
    assert len(keys) == len(set(keys)), "duplicate external_key"

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(RECORDS, fh, indent=1, ensure_ascii=False)

    print(f"records: {len(RECORDS)}")
    print("by group:", dict(sorted(collections.Counter(
        r["ingest_group"] for r in RECORDS).items())))
    print("by source:", dict(collections.Counter(r["source_code"] for r in RECORDS)))
    print("by availability:", dict(collections.Counter(
        r["availability"] for r in RECORDS)))
    print("lineage edges:", sum(len(r["lineage"]) for r in RECORDS))
    print(f"written to {args.out}")


if __name__ == "__main__":
    main()
