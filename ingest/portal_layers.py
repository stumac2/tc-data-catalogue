#!/usr/bin/env python3
"""Turn the Analytics Portal's layer definitions into catalogue dataset records.

Emits data/portal_records.json: one record per data layer the portal exposes —
admin boundaries, the MKRPI/CVI index levels, the 8 earth-observation rasters,
and the ~44 derived hex indicators. Each record carries a portal_layer_id so the
two-way portal links (Step 8) can match. Load with load_to_db.py.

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
