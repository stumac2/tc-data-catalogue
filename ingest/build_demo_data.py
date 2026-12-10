#!/usr/bin/env python3
"""Rebuild web/demo-data.json from the scanned portal records.

The catalogue UI falls back to this file when config.js has no Supabase URL —
and web/app.js reads it for the facet dropdowns even in live mode, so it has to
stay in step with the records or the facets go stale.

The `places` block (the gazetteer the place-search box uses) is carried over
from the existing file; it is seeded separately by seed_gazetteer.py.

Usage:  python build_demo_data.py --records data/portal_records.json --out web/demo-data.json
"""
import argparse
import json
import os

# demo mode filters on status; lineage is resolved server-side and unused here
DROP = {"lineage"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="data/portal_records.json")
    ap.add_argument("--also", action="append", default=[],
                    help="extra record files to merge in, e.g. the external sources")
    ap.add_argument("--out", default="web/demo-data.json")
    args = ap.parse_args()

    recs = json.load(open(args.records, encoding="utf-8"))
    for extra in args.also:
        recs = recs + json.load(open(extra, encoding="utf-8"))
    # the portal scan does not set catalogue_class - the column's default does
    # that in the database - so fill it here for the offline copy and its facets
    for r in recs:
        r.setdefault("catalogue_class", "portal")
    places = []
    if os.path.exists(args.out):
        places = json.load(open(args.out, encoding="utf-8")).get("places", [])

    out = {
        "records": [
            {**{k: v for k, v in r.items() if k not in DROP}, "status": "approved"}
            for r in recs
        ],
        "places": places,
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"{len(out['records'])} records, {len(places)} places -> {args.out}")


if __name__ == "__main__":
    main()
