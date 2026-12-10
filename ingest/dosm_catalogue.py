"""Scan the data.gov.my / OpenDOSM catalogue and emit records for the Atlas.

The panel's recommended first build. Every dataset on data.gov.my has a
catalogue id, a Parquet endpoint, a stated licence and a published next-release
date, so records built from it carry stated provenance rather than the inferred
provenance the portal scan has to settle for.

NETWORK. This workspace reaches package registries and little else, so the
script could not be run here - api.data.gov.my is refused by the proxy before
the request leaves. Run it from a machine with ordinary internet access:

    python ingest/dosm_catalogue.py --out data/dosm_records.json
    python ingest/records_to_sql.py --records data/dosm_records.json \
        --outdir db/load --prefix dosm --key external_key --max-chars 7000

The nineteen records in external_sources.py were written by hand from the
catalogue pages instead, and six of them are datasets this scanner would also
find. It reconciles on external_key, so re-running it updates those six in
place rather than duplicating them.

--district-only (the default) keeps datasets whose field list contains a
district column, because those are the ones the RPI's geography can use. Pass
--all to catalogue everything.
"""
import argparse
import json
import time
import urllib.error
import urllib.request

API = "https://api.data.gov.my/data-catalogue"
CATALOGUE = "https://api.data.gov.my/data-catalogue?limit=0"
PAGE = "https://open.dosm.gov.my/data-catalogue/"

# catalogue id prefix or keyword -> Community of Practice
THEME_HINTS = [
    ("heritage", ["museum", "heritage", "arts", "tourism"]),
    ("climate",  ["air_", "pollution", "climate", "weather", "flood", "rainfall",
                  "temperature", "environment", "emission", "forest", "water"]),
    ("placemaking", ["school", "road", "transport", "building", "housing",
                     "property", "land", "infrastructure", "utilities"]),
    ("social",   ["population", "household", "income", "poverty", "crime",
                  "death", "birth", "health", "labour", "education", "marriage"]),
]

# DOSM states the geography in the field metadata; these are the column names
# that mean an administrative district
DISTRICT_FIELDS = {"district", "daerah", "administrative_district"}


def get(url, tries=3):
    for n in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as e:
            if n == tries - 1:
                raise SystemExit(
                    f"could not reach {url}: {e}\n"
                    "This script needs ordinary internet access; the agent "
                    "workspace proxy refuses api.data.gov.my.")
            time.sleep(2 ** n)


def theme_of(cid, title, desc):
    hay = f"{cid} {title} {desc}".lower()
    for theme, words in THEME_HINTS:
        if any(w in hay for w in words):
            return theme
    return "social"


def resolution_of(fields):
    names = {f.lower() for f in fields}
    if names & DISTRICT_FIELDS:
        return "district"
    if "state" in names or "negeri" in names:
        return "state"
    if "station" in names:
        return "point"
    return None


def to_record(meta):
    cid = meta.get("id") or meta.get("catalogue_id")
    title = (meta.get("title_en") or meta.get("title") or cid or "").strip()
    desc = (meta.get("description_en") or meta.get("description") or "").strip()
    fields = [f.get("name", "") for f in (meta.get("fields") or [])]
    res = resolution_of(fields)

    stated = []
    if meta.get("data_as_of"):
        stated.append(f"Data as of {meta['data_as_of']}")
    if meta.get("next_update"):
        stated.append(f"next release stated as {meta['next_update']}")
    if meta.get("frequency"):
        stated.append(f"{meta['frequency']} frequency")
    tail = ("  Source: DOSM, data.gov.my catalogue id "
            f"{cid}. " + "; ".join(stated) + "." if stated else
            f"  Source: DOSM, data.gov.my catalogue id {cid}.")

    return dict(
        external_key=f"dosm:{cid}",
        catalogue_class="external",
        ingest_group=1,
        title=title,
        description=(desc + tail).strip(),
        theme=theme_of(cid, title, desc),
        keywords=sorted({w for w in (cid or "").split("_") if len(w) > 2}
                        | {"dosm", "open data"}),
        spatial_resolution=res,
        time_start=meta.get("data_start"),
        time_end=meta.get("data_as_of") or meta.get("data_end"),
        update_frequency=meta.get("frequency"),
        source_code="dosm",
        access_url=PAGE + (cid or ""),
        format="parquet",
        licence="cc-by-4.0",
        sensitivity="public",
        availability="available",
        portal_layer_id=None,
        origin="open",
        unit=None, value_min=None, value_max=None,
        # stated by the publisher rather than inferred from a portal label
        ai_confidence=0.95,
        status="draft",
        geo=["MYS"],
        lineage=[],
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/dosm_records.json")
    ap.add_argument("--all", action="store_true",
                    help="catalogue every dataset, not only district-level ones")
    ap.add_argument("--limit", type=int, help="stop after N datasets (for a dry run)")
    args = ap.parse_args()

    catalogue = get(CATALOGUE)
    items = catalogue if isinstance(catalogue, list) else catalogue.get("data", [])
    if args.limit:
        items = items[:args.limit]
    print(f"catalogue lists {len(items)} datasets")

    out, skipped = [], 0
    for i, meta in enumerate(items, 1):
        r = to_record(meta)
        if not args.all and r["spatial_resolution"] != "district":
            skipped += 1
            continue
        out.append(r)
        if i % 50 == 0:
            print(f"  {i}/{len(items)}")

    seen = set()
    out = [r for r in out if not (r["external_key"] in seen or seen.add(r["external_key"]))]

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(f"{len(out)} records written to {args.out}"
          + (f" ({skipped} not at district level, skipped)" if skipped else ""))


if __name__ == "__main__":
    main()
