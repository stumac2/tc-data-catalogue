#!/usr/bin/env python3
"""Back the district demography records with DOSM's own stated provenance.

portal_layers.py emits the 23 DLAYERS demography records with a reference year
inferred from the layer's category, because the portal states no vintage for
them. That guess is what holds them at ai_confidence 0.55, below the
auto-approve threshold.

DOSM answered this directly. Think City's data request and DOSM's reply are on
SharePoint at:

  /sites/GISDatabase/Shared Documents/BD and Projects/Resilient Places Index/
    DOSM Data/DOSM Responses/
      69815 Pemakluman RPI Demographic, Vital Statistics & Census Data.xlsx

That workbook gives, per statistical product, the latest public release year,
the next expected release and the dosm.gov.my release-content URL. PRODUCTS
below is transcribed from it. Which product backs which layer is settled by the
portal's own DGUIDE text, which names the series behind each category:

  Population   "DOSM Census and mid-year estimates"
  Ethnicity    "DOSM Census"
  Vital Stats  "DOSM vital statistics"
  Income       "Household Income and Expenditure Survey (HIES)"

So ethnicity is Census 2020 and the age/sex structure is the 2024 estimates,
which also matches the portal's PROV entries for the 65+ and under-5 shares.

Usage:  python dosm_enrich.py --records data/portal_records.json
"""
import argparse
import json

SOURCE_WORKBOOK = ("SharePoint: BD and Projects/Resilient Places Index/DOSM Data/"
                   "DOSM Responses/69815 Pemakluman RPI Demographic, Vital Statistics "
                   "& Census Data.xlsx")

# Transcribed from that workbook: product -> what DOSM states about it.
PRODUCTS = {
    "cpe": dict(
        name="Current Population Estimates by Administrative District",
        year=2024,
        frequency="annual",
        url="https://www.dosm.gov.my/portal-main/release-content/"
            "current-population-estimates-2025",
        note="District population by sex, age group and ethnicity. Census 2020 is the "
             "baseline; inter-censal years are mid-year estimates."),
    "census2020": dict(
        name="Population and Housing Census of Malaysia 2020: Administrative District",
        year=2020,
        frequency="decennial",
        url="https://www.dosm.gov.my/portal-main/release-content/"
            "key-findings-population-and-housing-census-of-malaysia-2020-administrative-district",
        note="Next census round expected 2030."),
    "life_tables": dict(
        name="Abridged Life Tables, Malaysia",
        year=2024,
        frequency="annual",
        url="https://www.dosm.gov.my/portal-main/release-content/"
            "abridged-life-tables-malaysia-2024",
        note="DOSM records the next expected release as 2026."),
    "vital": dict(
        name="Vital Statistics, Malaysia",
        year=2023,
        frequency="annual",
        url="https://www.dosm.gov.my/portal-main/release-content/"
            "vital-statistics-malaysia-2025",
        note="Annual live births and deaths by district and sex."),
    "hies": dict(
        name="Household Income and Expenditure Survey (HIES), by Administrative District",
        year=2022,
        frequency="per survey round",
        url="https://open.dosm.gov.my",
        note="Published per HIES round rather than annually."),
    "poverty": dict(
        name="Poverty by Administrative District",
        year=2022,
        frequency="per survey round",
        url="https://open.dosm.gov.my",
        note="Absolute and relative poverty incidence, from the same HIES round."),
}

# Which product backs which portal layer. Grouped to make the reasoning legible.
BACKED_BY = {}
BACKED_BY.update({f"demo_{k}": "cpe" for k in
                  ["pop", "pd", "sr", "yp", "wp", "ep", "dr", "ai"]})
BACKED_BY.update({f"demo_{k}": "census2020" for k in
                  ["mp", "cp", "ip", "bp", "np"]})
BACKED_BY.update({f"demo_{k}": "life_tables" for k in ["le", "lg"]})
BACKED_BY.update({f"demo_{k}": "vital" for k in ["br", "drt", "ni"]})
BACKED_BY.update({f"demo_{k}": "hies" for k in ["im", "imed", "gi"]})
BACKED_BY.update({f"demo_{k}": "poverty" for k in ["pa", "pr"]})

# stated provenance, same bar as the PROV-backed indicators
ENRICHED_CONFIDENCE = 0.85


def enrich(records):
    changed = []
    for r in records:
        key = BACKED_BY.get(r.get("portal_layer_id"))
        if not key:
            continue
        p = PRODUCTS[key]
        before = (r.get("time_start"), r.get("update_frequency"), r.get("ai_confidence"))

        r["time_start"] = f"{p['year']}-01-01"
        r["time_end"] = f"{p['year']}-12-31"
        r["update_frequency"] = p["frequency"]
        r["access_url"] = p["url"]
        r["ai_confidence"] = ENRICHED_CONFIDENCE
        # restate the description on DOSM's terms rather than the inferred category
        title = r["title"]
        r["description"] = (f"{title} by district. Source: DOSM, {p['name']} "
                            f"({p['year']}). {p['note']}")
        after = (r["time_start"], r["update_frequency"], r["ai_confidence"])
        changed.append((r["portal_layer_id"], p["name"], before, after))
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="data/portal_records.json")
    ap.add_argument("--out")
    args = ap.parse_args()

    recs = json.load(open(args.records, encoding="utf-8"))
    changed = enrich(recs)

    out = args.out or args.records
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, indent=1)

    missing = set(BACKED_BY) - {c[0] for c in changed}
    for lid, product, before, after in changed:
        yr = after[0][:4]
        flag = "  (year changed from %s)" % before[0][:4] if before[0][:4] != yr else ""
        print(f"  {lid:12s} {yr}  {product}{flag}")
    print(f"{len(changed)} records enriched -> {out}")
    if missing:
        print("NOT FOUND in records:", ", ".join(sorted(missing)))
    print("provenance:", SOURCE_WORKBOOK)


if __name__ == "__main__":
    main()
