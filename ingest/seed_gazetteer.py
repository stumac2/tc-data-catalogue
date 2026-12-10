#!/usr/bin/env python3
"""Build the geography gazetteer from the Analytics Portal boundary layers.

Reads STATES / MAP (districts) / MKMAP (mukims) from the portal index.html and
writes data/gazetteer.json: one row per geo unit with code, level, name,
parent_code, aliases and GeoJSON geometry. Load it with load_to_db.py.

Usage:  python seed_gazetteer.py --portal /path/to/analytics-portal/index.html
"""
import argparse
import json
import os
import re
import _portal_parse as p

# A few well-known state spelling variants (aliases for free-text search).
STATE_ALIASES = {
    "Pulau Pinang": ["Penang", "P. Pinang"],
    "Melaka": ["Malacca"],
    "Kuala Lumpur": ["KL", "WP Kuala Lumpur", "Wilayah Persekutuan Kuala Lumpur"],
    "Negeri Sembilan": ["N. Sembilan"],
    "Labuan": ["WP Labuan"],
    "Putrajaya": ["WP Putrajaya"],
}


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def build(portal_path):
    t = p.read_portal(portal_path)
    states = p.extract_json(t, "STATES")["features"]
    districts = p.extract_json(t, "MAP")["features"]
    mukims = p.extract_json(t, "MKMAP")["features"]

    rows = []
    # Country root
    rows.append({"code": "MYS", "level": "country", "name": "Malaysia",
                 "parent_code": None, "aliases": ["Malaysia"], "geometry": None})

    # States
    for f in states:
        pr = f["properties"]
        code = str(pr["code_state"])
        rows.append({
            "code": code, "level": "state", "name": pr["state"],
            "parent_code": "MYS",
            "aliases": STATE_ALIASES.get(pr["state"], []),
            "geometry": f.get("geometry"),
        })

    # Districts  (code like '1_1' -> parent state '1')
    for f in districts:
        pr = f["properties"]
        code = pr["code_state_district"]
        rows.append({
            "code": code, "level": "district", "name": pr["district"],
            "parent_code": code.split("_")[0],
            "aliases": [],
            "geometry": f.get("geometry"),
        })

    # Mukims  (name + parent district 'd'; name not globally unique -> prefix code)
    for f in mukims:
        pr = f["properties"]
        name = pr["n"]
        parent = pr["d"]
        code = f"{parent}/{slugify(name)}"
        alias = name[6:].strip() if name.upper().startswith("MUKIM ") else name
        rows.append({
            "code": code, "level": "mukim", "name": name,
            "parent_code": parent,
            "aliases": [alias] if alias and alias != name else [],
            "geometry": f.get("geometry"),
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", required=True)
    ap.add_argument("--out", default="data/gazetteer.json")
    args = ap.parse_args()

    rows = build(args.portal)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)

    by_level = {}
    for r in rows:
        by_level[r["level"]] = by_level.get(r["level"], 0) + 1
    print("gazetteer rows:", len(rows), by_level)
    print("written to", args.out)


if __name__ == "__main__":
    main()
