#!/usr/bin/env python3
"""Turn the Analytics Portal's layer definitions into catalogue dataset records.

Emits data/portal_records.json: one record per data layer the portal exposes —
admin boundaries, the MKRPI/CVI index levels, the 8 earth-observation rasters,
the ~44 derived hex indicators, the 83 district resilience indicators, and the
district and mukim demography series. Each record carries a portal_layer_id so
the two-way portal links (Step 8) can match. Load with load_to_db.py.

Not everything the portal holds is a dataset. The 7 LAYERS entries (RPI_core,
Capacity, Vulnerability and the four domain scores) are the index levels already
catalogued in section B, so they are deliberately not emitted again.

Metadata here is a *draft* (status='draft', ai_confidence set): the AI enrich +
curator approval step (Step 6) refines theme/source/year before publishing.

Usage:  python portal_layers.py --portal /path/to/analytics-portal/index.html
"""
import argparse
import json
import os
import re
import _portal_parse as p

PORTAL_URL = "https://stumac2.github.io/Analytics-Portal/"

# theme = first COP whose keyword matches (col + label + desc), else climate
THEME_RULES = [
    ("heritage",    ["heritage", "museum", "culture", "arts"]),
    ("social",      ["poverty", "worldpop", "population", "pop_change", "cfc", "child",
                     "walkab", "healthcare", "isolation", "informal", "rural", "demograph",
                     "life expect"]),
    ("placemaking", ["built", "settlement", "land_cover", "land cover", "human_modification",
                     "travel_time", "blue_green", "nightlight", "avg_rad", "urban"]),
    ("activate",    ["intervention", "priority", "service", "compound_desert"]),
    ("climate",     ["lst", "temp", "uhi", "heat", "flood", "landslide", "precip", "rain",
                     "wettest", "fire", "burn", "ndvi", "tree", "water", "jrc", "elevation",
                     "slope", "no2", "no₂", "cvi", "air", "vegetation", "seasonality",
                     "occurrence", "lecz", "desert"]),
]

# source = first match on col/label/attribution
SOURCE_RULES = [
    ("think-city",    ["cvi", "cfc", "compound_desert", "walkab", "rural_isolation", "informal",
                       "intervention", "poverty_proxy", "blue_green", "human_modification",
                       "travel_time"]),
    ("era5",          ["mean_temp", "max_monthly_temp", "hottest", "mean annual temp"]),
    ("landsat",       ["lst", "uhi", "land surface temp"]),
    ("chirps",        ["precip", "wettest", "rain"]),
    ("sentinel-2",    ["ndvi", "vegetation"]),
    ("hansen",        ["tree_cover", "treecover", "tree cover"]),
    ("viirs",         ["avg_rad", "nightlight", "viirs"]),
    ("sentinel-5p",   ["no2", "no₂"]),
    ("modis",         ["burn", "fire"]),
    ("worldpop",      ["worldpop", "pop_change", "population"]),
    ("ghsl",          ["built_surface", "built-up", "ghsl"]),
    ("esa-worldcover",["land_cover", "worldcover", "settlement_type", "smod"]),
    ("jrc",           ["jrc", "surface water", "occurrence", "seasonality", "water"]),
    ("srtm",          ["elevation", "slope", "lecz", "srtm"]),
    ("gee",           ["flood", "landslide"]),
]

# PROV's source strings name a publisher in prose; map that to a vocab_source
# code. Order matters: "Forestry Department via DOSM" is published by DOSM.
PUBLISHER_RULES = [
    ("metmalaysia", ["meteorological department"]),
    ("hansen",      ["global forest watch", "umd"]),
    ("dosm",        ["dosm", "department of statistics"]),
    ("think-city",  ["think city"]),
    ("mida",        ["mida"]),
    ("st-energy",   ["energy commission", "suruhanjaya tenaga"]),
    ("other",       ["publisher not recorded"]),
]

# Where an IND column is the district aggregate of a hex layer but was named
# differently, map it so the lineage edge can be drawn. Only genuine one-to-one
# matches are listed: a different threshold or a different band of the same
# upstream (lecz_below_5m vs lecz_below_10m, jrc_recurrence vs jrc_occurrence)
# is its own measurement, not an aggregate, so it is deliberately left out.
HEX_ALIAS = {
    "burn_count":            "burn_count_2020_2023",
    "burn_count_mean":       "burn_count_2020_2023",
    "flood_duration_days":   "mean_flood_duration_days",
    "flood_events":          "flood_event_count",
    "flood_events_mean":     "flood_event_count",
    "mean_annual_precip_mm": "annual_precip_mm",
    "NO2_2023":              "mean_NO2_2023",
    "human_modification":    "human_modification_index",
    "nightlight_2014":       "avg_rad_2014",
    "nightlight_2023":       "avg_rad_2023",
    "nightlight_growth":     "nightlight_growth_2014_2023",
    "built_surface_nres":    "built_surface",
    "elevation_m":           "elevation",
    "slope_deg":             "slope",
    "travel_city_min":       "travel_time_to_city_min",
    "travel_health_min":     "travel_time_to_healthcare_min",
    "treecover_2000":        "treecover2000",
}

# IND column prefix -> (domain in M.meta, fallback COP when no keyword matches)
DOMAIN_OF = {
    "soc": ("Social",     "social"),
    "eco": ("Economic",   "social"),
    "phy": ("Physical",   "placemaking"),
    "cli": ("Climate",    "climate"),
}

# DLAYERS has no vintage of its own. Each category tracks a different DOSM
# series, so the reference year is inferred from the category and the records
# carry a low ai_confidence to keep them out of auto-approval.
DEMO_VINTAGE = {
    "Population":   "2024",   # OpenDOSM district population estimates
    "Ethnicity":    "2020",   # Census 2020
    "Vital Stats":  "2024",   # DOSM vital statistics
    "Income":       "2022",   # HIES 2022
    "Housing":      "2020",   # Census 2020
    "Age Structure":"2020",
}


def first_match(text, rules, default):
    text = text.lower()
    for code, kws in rules:
        if any(k in text for k in kws):
            return code
    return default


def years(*strings):
    yr = sorted({int(m.group(0)) for s in strings for m in re.finditer(r"(?:19|20)\d{2}", s)})
    if not yr:
        return (None, None)
    return (f"{yr[0]}-01-01", f"{yr[-1]}-12-31")


def kw(*parts):
    toks = re.split(r"[^a-z0-9]+", " ".join(parts).lower())
    seen, out = set(), []
    for t in toks:
        if len(t) > 2 and t not in seen:
            seen.add(t); out.append(t)
    return out[:8]


def indicator_title(meta, domain, short):
    """M.meta[domain] rows are [short_name, full_title, direction]."""
    for row in meta.get(domain, []):
        if row and row[0] == short:
            return row[1]
    return None


def attribution_source(attr):
    a = attr.lower()
    for code, kws in [("landsat", ["landsat"]), ("sentinel-5p", ["sentinel-5p", "s5p"]),
                      ("sentinel-2", ["sentinel-2", "sentinel"]), ("viirs", ["viirs"]),
                      ("hansen", ["hansen"]), ("jrc", ["jrc", "surface water"]),
                      ("srtm", ["srtm"]), ("esa-worldcover", ["worldcover"])]:
        if any(k in a for k in kws):
            return code
    return "gee"


def build(portal_path):
    t = p.read_portal(portal_path)
    gee = p.parse_gee_cols(t)
    raster = p.parse_raster(t)
    hexdesc = p.parse_hexgroups(t)

    # district + mukim registries
    prov = p.parse_prov(t)
    M = p.parse_registry(t, "M") or {}
    meta, units = M.get("meta", {}), M.get("units", {})
    dlayers = p.parse_registry(t, "DLAYERS") or []
    mkdlayers = p.parse_registry(t, "MKDLAYERS") or []
    IND = p.parse_registry(t, "IND") or {}
    ind_rows = list(IND.values())
    ind_cols = list(ind_rows[0].keys()) if ind_rows else []
    ind_missing = {c: sum(1 for r in ind_rows if r.get(c) is None) for c in ind_cols}

    records = []

    # ── A. Admin boundary layers ──
    boundaries = [
        ("adm_state", "state", "Malaysia state boundaries", 16, "dosm",
         "https://open.dosm.gov.my"),
        ("adm_district", "district", "Malaysia district boundaries", 160, "dosm",
         "https://open.dosm.gov.my"),
        ("adm_mukim", "mukim", "Malaysia mukim boundaries", 1856, "geoboundaries",
         "https://www.geoboundaries.org"),
    ]
    for lid, level, title, n, src, url in boundaries:
        records.append(dict(
            title=title,
            description=f"Administrative boundaries for Malaysia at {level} level ({n} units), "
                        f"with official codes used across the portal and catalogue.",
            theme="placemaking", keywords=kw(title, level, "boundaries", "admin"),
            spatial_resolution=level, time_start=None, time_end=None,
            update_frequency="as published", source_code=src, access_url=url,
            format="geojson", licence="cc-by-4.0", sensitivity="public",
            availability="available", portal_layer_id=lid, origin="open",
            unit=None, value_min=None, value_max=None, ai_confidence=0.9,
            status="draft", geo=["MYS"], lineage=[]))

    # ── B. MKRPI / resilience index per level ──
    for lid, level in [("rpi_state", "state"), ("rpi_district", "district"), ("rpi_mukim", "mukim")]:
        records.append(dict(
            title=f"Kampung Resilience Index (MKRPI) — {level} scores",
            description="Malaysian Kampung Resilience Places Index (MKRPI): composite and domain "
                        f"scores (Social, Economic, Physical) at {level} level.",
            theme="social", keywords=kw("resilience", "index", "mkrpi", level, "social", "economic"),
            time_start="2025-01-01", time_end="2025-12-31", update_frequency="ad hoc",
            source_code="think-city", access_url=PORTAL_URL, format="csv",
            licence="cc-by-4.0", sensitivity="internal", availability="available",
            spatial_resolution=level, portal_layer_id=lid, origin="internal",
            unit="0-1 score", value_min=0, value_max=1, ai_confidence=0.75,
            status="draft", geo=["MYS"], lineage=[]))

    # ── C. Earth-observation raster layers ──
    for r in raster:
        src = attribution_source(r["attribution"])
        ys, ye = years(r["attribution"], r["title"])
        records.append(dict(
            title=r["title"],
            description=f"Earth-observation raster layer served as map tiles. Source: {r['attribution']}.",
            theme=first_match(r["key"] + " " + r["title"], THEME_RULES, "climate"),
            keywords=kw(r["title"], "satellite", "raster", src),
            spatial_resolution="raster", time_start=ys, time_end=ye,
            update_frequency="annual", source_code=src, access_url=PORTAL_URL,
            format="xyz", licence="gov-open", sensitivity="public", availability="available",
            portal_layer_id=r["key"], origin="internal", unit=r["unit"] or None,
            value_min=None, value_max=None, ai_confidence=0.8,
            status="draft", geo=["MYS"], lineage=[]))

    # ── D. Derived hex indicators ──
    for col, c in gee.items():
        hd = hexdesc.get(col, {})
        label = c["label"]
        desc = hd.get("desc") or label
        src = first_match(col + " " + label, SOURCE_RULES, "gee")
        ys, ye = years(col, label)
        records.append(dict(
            title=label,
            description=f"{desc}. Derived hex indicator, aggregatable to mukim / district / state.",
            theme=first_match(col + " " + label + " " + desc, THEME_RULES, "climate"),
            keywords=kw(label, hd.get("group", ""), "hex", "indicator"),
            spatial_resolution="hex", time_start=ys, time_end=ye, update_frequency="annual",
            source_code=src, access_url=PORTAL_URL, format="json",
            licence="cc-by-4.0",
            sensitivity="internal" if src == "think-city" else "public",
            availability="available", portal_layer_id="hx_" + col, origin="internal",
            unit=c["unit"] or None, value_min=c["mn"], value_max=c["mx"],
            ai_confidence=0.6, status="draft", geo=["MYS"], lineage=[]))

    # ── E. District resilience indicators (the IND matrix) ──
    # 160 districts x 83 indicator columns. Each column is a dataset; the
    # matrix itself is not. 40 of the 83 have hand-written provenance in PROV;
    # the other 43 are district aggregates of the hex layers from section D,
    # so they inherit that layer's source and point back at it through lineage.
    hex_by_col = {c: "hx_" + c for c in gee}
    for col in ind_cols:
        prefix = col.split("_", 1)[0]
        domain, fallback_theme = DOMAIN_OF.get(prefix, ("Social", "social"))
        short = col[len(prefix) + 1:]
        title = indicator_title(meta, domain, short) or short.replace("_", " ")
        unit = (units.get(col) or [""])[0].strip() or None
        prv = prov.get(col)

        # a column that is null across most districts is a gap, not a holding
        missing = ind_missing.get(col, 0)
        availability = "gap" if missing > len(ind_rows) / 2 else "available"
        coverage = f" Populated for {len(ind_rows) - missing} of {len(ind_rows)} districts." \
                   if missing else ""

        if prv:
            source_text, ref_year, geography, _direction, rationale = (list(prv) + [None] * 5)[:5]
            src = first_match(source_text or "", PUBLISHER_RULES, "other")
            ys, ye = years(str(ref_year or ""), source_text or "")
            geo_note = f" Published at {geography}." if geography and geography != "District" else ""
            desc = (f"{rationale} Source: {source_text} ({ref_year}).{geo_note}"
                    f" Scored 0-1 on the portal for the {domain} domain of the "
                    f"resilience index.{coverage}")
            confidence = 0.85
            origin = "internal" if src == "think-city" else "open"
            sensitivity = "internal" if src == "think-city" else "public"
            licence = "cc-by-4.0" if src == "think-city" else "gov-open"
            lineage = []
        else:
            # district aggregate of a hex layer
            gcol = short if short in gee else HEX_ALIAS.get(short)
            hx = hex_by_col.get(gcol)
            label = gee[gcol]["label"] if gcol in gee else title
            src = first_match(col + " " + label, SOURCE_RULES, "gee")
            ys, ye = years(col, label)
            desc = (f"{label}, aggregated from the portal's hex grid to district level "
                    f"and scored 0-1 for the {domain} domain of the resilience "
                    f"index.{coverage}")
            confidence = 0.6
            origin = "internal"
            sensitivity = "internal" if src == "think-city" else "public"
            licence = "cc-by-4.0"
            lineage = [("derived_from", hx)] if hx else []
            if hx:
                title = f"{label} (district aggregate)"

        records.append(dict(
            title=title,
            description=desc,
            theme=first_match(col + " " + title + " " + desc, THEME_RULES, fallback_theme),
            keywords=kw(title, domain, "district", "indicator", "resilience"),
            spatial_resolution="district", time_start=ys, time_end=ye,
            update_frequency="annual", source_code=src, access_url=PORTAL_URL,
            format="csv", licence=licence, sensitivity=sensitivity,
            availability=availability, portal_layer_id="ind_" + col, origin=origin,
            unit=unit, value_min=None, value_max=None, ai_confidence=confidence,
            status="draft", geo=["MYS"], lineage=lineage))

    # ── F. District demography (DLAYERS) ──
    for d in dlayers:
        cat = d.get("cat", "")
        vintage = DEMO_VINTAGE.get(cat, "")
        ys, ye = years(vintage)
        records.append(dict(
            title=d["title"],
            description=f"{d['title']} by district, from DOSM. Mapped on the portal "
                        f"under {cat or 'Demography'}.",
            theme=first_match(d["k"] + " " + d["title"] + " " + cat, THEME_RULES, "social"),
            keywords=kw(d["title"], cat, "demography", "district", "dosm"),
            spatial_resolution="district", time_start=ys, time_end=ye,
            update_frequency="annual", source_code="dosm",
            access_url="https://open.dosm.gov.my", format="csv", licence="gov-open",
            sensitivity="public", availability="available",
            portal_layer_id="demo_" + d["k"], origin="open",
            unit=(d.get("unit") or "").strip() or None,
            value_min=None, value_max=None,
            # the reference year is inferred from the category, not stated in
            # the portal, so these stay below the auto-approve threshold
            ai_confidence=0.55, status="draft", geo=["MYS"], lineage=[]))

    # ── G. Mukim demography (MKDLAYERS, Census 2020) ──
    for d in mkdlayers:
        cat = d.get("cat", "")
        ys, ye = years(d["title"])
        records.append(dict(
            title=f"{d['title'].replace(' (Census 2020)', '')} by mukim",
            description=f"{d['title']}. One of the Census 2020 series the portal maps "
                        f"at mukim level under {cat or 'Demography'}.",
            theme=first_match(d["k"] + " " + d["title"] + " " + cat, THEME_RULES, "social"),
            keywords=kw(d["title"], cat, "demography", "mukim", "census"),
            spatial_resolution="mukim", time_start=ys, time_end=ye,
            update_frequency="decennial", source_code="dosm",
            access_url="https://open.dosm.gov.my", format="csv", licence="gov-open",
            sensitivity="public", availability="available",
            portal_layer_id=d["k"], origin="open",
            unit=(d.get("unit") or "").strip() or None,
            value_min=None, value_max=None, ai_confidence=0.85,
            status="draft", geo=["MYS"], lineage=[]))

    # CVI composite lineage: derives from its three sub-indices
    for sub in ["hx_cvi_exposure", "hx_cvi_sensitivity", "hx_cvi_capacity"]:
        records_by_id = {r["portal_layer_id"]: r for r in records}
        if "hx_cvi_composite" in records_by_id and sub in records_by_id:
            records_by_id["hx_cvi_composite"]["lineage"].append(("derived_from", sub))

    return records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", required=True)
    ap.add_argument("--out", default="data/portal_records.json")
    args = ap.parse_args()
    recs = build(args.portal)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, ensure_ascii=False, indent=1)
    by_theme, by_src = {}, {}
    for r in recs:
        by_theme[r["theme"]] = by_theme.get(r["theme"], 0) + 1
        by_src[r["source_code"]] = by_src.get(r["source_code"], 0) + 1
    print("records:", len(recs))
    print("by theme:", by_theme)
    print("by source:", by_src)
    print("written to", args.out)


if __name__ == "__main__":
    main()
