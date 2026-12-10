#!/usr/bin/env python3
"""Load gazetteer + dataset records into the catalogue database.

Reads data/gazetteer.json and data/portal_records.json and upserts them.
Idempotent: geo_unit keyed on code, dataset keyed on portal_layer_id.

Geometry is loaded when the target has PostGIS; otherwise it is skipped with a
warning (the rest still loads). Supabase has PostGIS, so geometry loads there.

Env:   DATABASE_URL=postgres://user:pass@host:5432/db
Flags: --auto-approve   mark high-confidence public/internal records approved
       --gazetteer / --records   paths (defaults under data/)
"""
import argparse
import json
import os
import sys
import psycopg2


def has_postgis(cur):
    cur.execute("select exists(select 1 from pg_extension where extname='postgis')")
    return cur.fetchone()[0]


def load_gazetteer(cur, rows, postgis):
    n_geom = 0
    for r in rows:
        geom_sql, params = "null", []
        if postgis and r.get("geometry"):
            geom_sql = "ST_SetSRID(ST_Multi(ST_GeomFromGeoJSON(%s)),4326)"
            params = [json.dumps(r["geometry"])]
            n_geom += 1
        cur.execute(
            f"""insert into geo_unit (code, level, name, parent_code, aliases, geom)
                values (%s,%s,%s,%s,%s,{geom_sql})
                on conflict (code) do update set
                  level=excluded.level, name=excluded.name,
                  parent_code=excluded.parent_code, aliases=excluded.aliases,
                  geom=excluded.geom""",
            [r["code"], r["level"], r["name"], r["parent_code"], r.get("aliases") or []] + params)
    return len(rows), n_geom


def load_records(cur, recs, auto_approve):
    id_by_layer = {}
    for r in recs:
        status = r.get("status", "draft")
        if auto_approve and r.get("ai_confidence", 0) >= 0.8 and r["sensitivity"] in ("public", "internal"):
            status = "approved"
        cur.execute(
            """insert into dataset
                 (title, description, theme, keywords, spatial_resolution, time_start, time_end,
                  update_frequency, source_code, access_url, format, licence, sensitivity,
                  availability, portal_layer_id, origin, unit, value_min, value_max,
                  ai_confidence, status)
               values (%(title)s,%(description)s,%(theme)s,%(keywords)s,%(spatial_resolution)s,
                  %(time_start)s,%(time_end)s,%(update_frequency)s,%(source_code)s,%(access_url)s,
                  %(format)s,%(licence)s,%(sensitivity)s,%(availability)s,%(portal_layer_id)s,
                  %(origin)s,%(unit)s,%(value_min)s,%(value_max)s,%(ai_confidence)s,%(status)s)
               on conflict (portal_layer_id) do update set
                  title=excluded.title, description=excluded.description, theme=excluded.theme,
                  keywords=excluded.keywords, spatial_resolution=excluded.spatial_resolution,
                  time_start=excluded.time_start, time_end=excluded.time_end,
                  source_code=excluded.source_code, access_url=excluded.access_url,
                  format=excluded.format, licence=excluded.licence, sensitivity=excluded.sensitivity,
                  availability=excluded.availability, origin=excluded.origin, unit=excluded.unit,
                  value_min=excluded.value_min, value_max=excluded.value_max,
                  ai_confidence=excluded.ai_confidence,
                  -- never walk a curator's decision back: a re-scan refreshes
                  -- metadata, but a record that has been approved or archived
                  -- keeps that status.
                  status=case when dataset.status='draft'
                              then excluded.status else dataset.status end,
                  updated_at=now()
               returning id""",
            {**{k: r.get(k) for k in (
                "title", "description", "theme", "spatial_resolution", "time_start", "time_end",
                "update_frequency", "source_code", "access_url", "format", "licence",
                "sensitivity", "availability", "portal_layer_id", "origin", "unit",
                "value_min", "value_max", "ai_confidence")},
             "keywords": r.get("keywords") or [], "status": status})
        did = cur.fetchone()[0]
        id_by_layer[r["portal_layer_id"]] = did

    # geography tags + lineage (resolved by portal_layer_id)
    for r in recs:
        did = id_by_layer[r["portal_layer_id"]]
        for gc in r.get("geo", []):
            cur.execute("insert into dataset_geo (dataset_id, geo_code) values (%s,%s) "
                        "on conflict do nothing", [did, gc])
        for rel, target_layer in r.get("lineage", []):
            tgt = id_by_layer.get(target_layer)
            if tgt:
                cur.execute("insert into dataset_lineage (dataset_id, relates_to, relation) "
                            "values (%s,%s,%s) on conflict do nothing", [did, tgt, rel])
    return len(recs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gazetteer", default="data/gazetteer.json")
    ap.add_argument("--records", default="data/portal_records.json")
    ap.add_argument("--auto-approve", action="store_true")
    args = ap.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("set DATABASE_URL")

    conn = psycopg2.connect(url)
    conn.autocommit = False
    cur = conn.cursor()
    pg = has_postgis(cur)
    if not pg:
        print("WARNING: target has no PostGIS — loading geometry as NULL")

    gaz = json.load(open(args.gazetteer, encoding="utf-8"))
    rec = json.load(open(args.records, encoding="utf-8"))
    ng, ngeom = load_gazetteer(cur, gaz, pg)
    nr = load_records(cur, rec, args.auto_approve)
    conn.commit()
    print(f"geo_unit: {ng} rows ({ngeom} with geometry)")
    print(f"dataset:  {nr} records loaded")
    cur.execute("select count(*) from dataset where status='approved'")
    print("approved:", cur.fetchone()[0])
    conn.close()


if __name__ == "__main__":
    main()
