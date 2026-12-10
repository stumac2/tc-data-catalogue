"""Turn portal_records.json into SQL to paste into the Supabase SQL editor.

load_to_db.py is the normal route, but it needs a DATABASE_URL. This writes the
same upsert as plain SQL so the records can be loaded with no connection.

The Supabase dashboard truncates a query at 20,000 characters, silently, mid
string - so the output is split into numbered parts that each come in under
that. Each part is a complete transaction and is safe to re-run; run them in
order, because the last one resolves geo tags and lineage by portal_layer_id
and needs the dataset rows already in place.

Usage:  python records_to_sql.py --records data/portal_records.json --outdir db/load
"""
import argparse
import glob
import json
import os

# The dashboard's limit is 20,000 characters, but a paste can be cut well
# short of that - one part was truncated at ~10,500 - and a cut that lands on a
# row boundary still parses, so it reports success and silently drops the rest.
# Smaller parts cost a few more pastes and make that much less likely.
MAX_CHARS = 15000


def q(v):
    """Render a Python value as a SQL literal."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "array[" + ",".join(q(x) for x in v) + "]::text[]" if v else "'{}'::text[]"
    return "'" + str(v).replace("'", "''") + "'"


BASE_COLS = ["title", "description", "theme", "keywords", "spatial_resolution",
             "time_start", "time_end", "update_frequency", "source_code", "access_url",
             "format", "licence", "sensitivity", "availability", "portal_layer_id",
             "origin", "unit", "value_min", "value_max", "ai_confidence", "status"]

# External records have no portal layer, so they upsert on external_key instead
# and carry catalogue_class. Portal records leave both columns alone: the table
# default fills catalogue_class, and external_key stays null, which a unique
# index treats as distinct.
EXTRA_FOR = {"external_key": ["external_key", "catalogue_class"]}

COLS = list(BASE_COLS)
KEY = "portal_layer_id"


def set_key(key):
    """Choose the natural key, and the columns that go with it."""
    global COLS, KEY, UPDATE_SET
    KEY = key
    COLS = BASE_COLS + EXTRA_FOR.get(key, [])
    UPDATE_SET = ",\n  ".join(f"{c}=excluded.{c}" for c in COLS if c != "status") + \
        ",\n  status=case when dataset.status='draft' then excluded.status else dataset.status end," \
        "\n  updated_at=now()"


set_key("portal_layer_id")


def dataset_stmt(rows):
    return (f"insert into dataset ({', '.join(COLS)}) values\n  "
            + ",\n  ".join(rows)
            + f"\non conflict ({KEY}) do update set\n  {UPDATE_SET};")


def chunk(rows, overhead):
    """Group rendered value-tuples into batches that fit under MAX_CHARS."""
    out, cur, size = [], [], 0
    for r in rows:
        if cur and size + len(r) + 4 > MAX_CHARS - overhead:
            out.append(cur); cur, size = [], 0
        cur.append(r); size += len(r) + 4
    if cur:
        out.append(cur)
    return out


def main():
    _DEFAULT_MAX = MAX_CHARS
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", default="data/portal_records.json")
    ap.add_argument("--outdir", default="db/load")
    ap.add_argument("--only", help="comma-separated portal_layer_ids: emit just these, "
                                   "for catching up a part whose paste was cut short")
    ap.add_argument("--prefix", default="part", help="output file prefix")
    ap.add_argument("--key", default="portal_layer_id",
                    choices=["portal_layer_id", "external_key"],
                    help="natural key to upsert on; external_key for records that "
                         "are not portal layers")
    ap.add_argument("--max-chars", type=int, default=_DEFAULT_MAX,
                    help=f"characters per part (default {_DEFAULT_MAX}; the editor's hard "
                         "limit is 20,000, but pastes can be cut shorter)")
    args = ap.parse_args()

    globals()["MAX_CHARS"] = args.max_chars
    set_key(args.key)
    key = args.key

    recs = json.load(open(args.records, encoding="utf-8"))
    if args.only:
        want = {i.strip() for i in args.only.split(",") if i.strip()}
        recs = [r for r in recs if r[key] in want]
        missing = want - {r[key] for r in recs}
        if missing:
            raise SystemExit("not in records: " + ", ".join(sorted(missing)))
    os.makedirs(args.outdir, exist_ok=True)
    for old in glob.glob(os.path.join(args.outdir, f"{args.prefix}_*.sql")):
        os.remove(old)

    rendered = ["(" + ",".join(q(r.get(c)) for c in COLS) + ")" for r in recs]
    batches = chunk(rendered, overhead=len(UPDATE_SET) + 400)

    parts = []

    # geo_unit is the FK target for dataset_geo; the gazetteer normally seeds
    # it, but make part 1 self-sufficient
    first = ("insert into geo_unit (code, level, name) values ('MYS','country','Malaysia')\n"
             "on conflict (code) do nothing;\n\n")

    for i, batch in enumerate(batches):
        body = (first if i == 0 else "") + dataset_stmt(batch)
        parts.append((f"{len(batch)} dataset records", body))

    # geo tags and lineage, resolved by portal_layer_id, after every record exists
    pairs = sorted({(r[key], g) for r in recs for g in r.get("geo", [])})
    edges = sorted({(r[key], t, rel)
                    for r in recs for rel, t in r.get("lineage", [])})
    tail = []
    if pairs:
        vals = ",\n  ".join(f"({q(l)},{q(g)})" for l, g in pairs)
        tail.append("insert into dataset_geo (dataset_id, geo_code)\n"
                    "select d.id, v.geo_code from dataset d\n"
                    f"  join (values\n  {vals}\n  ) as v(layer_id, geo_code)"
                    f" on v.layer_id = d.{key}\non conflict do nothing;")
    if edges:
        vals = ",\n  ".join(f"({q(a)},{q(b)},{q(rel)})" for a, b, rel in edges)
        tail.append("insert into dataset_lineage (dataset_id, relates_to, relation)\n"
                    f"select d.id, t.id, v.relation from\n  (values\n  {vals}\n"
                    "  ) as v(layer_id, target_id, relation)\n"
                    f"  join dataset d on d.{key} = v.layer_id\n"
                    # a lineage target may be a portal layer or another record
                    # in this same batch, so resolve it on either key. Joining
                    # portal_layer_id alone silently dropped every edge between
                    # two external records.
                    "  join dataset t on t.portal_layer_id = v.target_id\n"
                    "                 or t.external_key   = v.target_id\n"
                    "on conflict do nothing;")

    for t in tail:
        label = "geography tags" if "dataset_geo" in t else "lineage edges"
        if parts and len(parts[-1][1]) + len(t) + 20 < MAX_CHARS and "dataset_geo" not in parts[-1][1]:
            pass  # keep each of these in its own part: they are large
        parts.append((label, t))

    total = len(parts)
    for n, (label, body) in enumerate(parts, 1):
        path = os.path.join(args.outdir, f"{args.prefix}_{n:02d}.sql")
        header = (f"-- Part {n} of {total} - {label}\n"
                  "-- Generated by ingest/records_to_sql.py. Run the parts in order;\n"
                  "-- each is a transaction and each is safe to re-run.\n")
        text = f"{header}\nbegin;\n\n{body}\n\ncommit;\n"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        flag = "  <-- OVER LIMIT" if len(text) > 20000 else ""
        print(f"  {args.prefix}_{n:02d}.sql  {len(text):6,d} chars  {label}{flag}")
    print(f"{len(recs)} records -> {total} parts in {args.outdir}")


if __name__ == "__main__":
    main()
