# Think City Data Catalogue — Phase 0 PoC

A searchable, metadata-only catalogue of Think City's data. **Points to sources, never
copies them.** Phase 0 scope is two sources: the **Analytics Portal** and the single
**Analytics SharePoint site**. Built on Supabase (Postgres + PostGIS + auto REST API),
a static search UI, and scheduled GitHub Actions. API-first; internal-only.

This repo was scaffolded with working code and **real seed data extracted from the
Analytics Portal**: 2,033 gazetteer units (16 states / 160 districts / 1,856 mukims) and
58 dataset records (8 earth-observation rasters, 44 derived hex indicators, 3 admin
boundary layers, 3 resilience-index levels).

## Repo layout
```
db/     schema.sql · seed_vocab.sql · api.sql           Postgres schema, vocabularies, search RPC
ingest/ seed_gazetteer.py · portal_layers.py            extract gazetteer + records from the portal
        load_to_db.py · ai_enrich.py · _portal_parse.py load to DB · AI drafting · shared parser
scan/   sharepoint_crawl.py · link_check.py             SharePoint crawl (Graph) · link-health
web/    index.html · curator.html · app.js · style.css  search UI + curator queue (Supabase or demo)
data/   gazetteer.json · portal_records.json            generated seed artifacts
.github/workflows/scan.yml                              daily link-health + weekly re-crawl
```

## Quick start (local demo — no accounts needed)
```bash
cd web && python3 -m http.server 8777    # open http://localhost:8777
```
`config.js` has no Supabase URL, so the UI runs in **demo mode** over `web/demo-data.json`
(the real 58 records). Search "tree cover", filter by theme/year, open the curator queue.

## Full setup (live catalogue)
1. **Database** — create a Supabase project, then in the SQL editor run, in order:
   `db/schema.sql`, `db/seed_vocab.sql`, `db/api.sql`. (PostGIS is available on Supabase.)
2. **Seed from the portal** (one-off):
   ```bash
   pip install -r requirements.txt
   python ingest/seed_gazetteer.py --portal ../analytics-portal/index.html
   python ingest/portal_layers.py  --portal ../analytics-portal/index.html
   DATABASE_URL=... python ingest/load_to_db.py --auto-approve
   ```
   `--auto-approve` publishes high-confidence public/internal records; the rest wait in the
   curator queue.
3. **SharePoint** — register an Entra app with Graph **`Sites.Selected`** on the one Analytics
   site, fill `.env`, then:
   ```bash
   python scan/sharepoint_crawl.py     # read-only crawl → draft records
   python ingest/ai_enrich.py          # AI drafts metadata for the SharePoint files
   ```
4. **Web** — set `SUPABASE_URL` + `SUPABASE_ANON_KEY` in `web/config.js`, deploy `web/` to
   GitHub Pages. The curator queue needs a privileged key (entered in-browser, never committed).
5. **Scheduled jobs** — add `DATABASE_URL`, the `GRAPH_*`, `SHAREPOINT_SITE_ID` and `LLM_API_KEY`
   as GitHub Actions secrets; `.github/workflows/scan.yml` then runs link-health daily and the
   SharePoint re-crawl weekly.

## How it maps to the Phase 0 runbook
| Runbook step | Here |
| --- | --- |
| 2 Schema | `db/schema.sql`, `db/seed_vocab.sql`, `db/api.sql` |
| 3 Gazetteer | `ingest/seed_gazetteer.py` → `data/gazetteer.json` |
| 4 Portal ingest | `ingest/portal_layers.py` → `data/portal_records.json` |
| 5 SharePoint crawl | `scan/sharepoint_crawl.py` |
| 6 AI drafting + approval | `ingest/ai_enrich.py` + `web/curator.html` |
| 7 Search API + UI | `db/api.sql` (RPC) + `web/` |
| 8 Portal links | `?layer=<portal_layer_id>` deep links in `web/app.js` |
| 9 Scans | `scan/link_check.py` + `.github/workflows/scan.yml` |
| 10 Gaps + requests | `request` table + Request button in `web/` |

## Conventions
- Metadata + links only — never a stored copy of source data (one exception: internal GEE
  outputs live in SharePoint; the catalogue points there).
- Vocabulary values come from the `vocab_*` tables; code never hard-codes the lists.
- Jobs are idempotent (upsert on `portal_layer_id` / `access_url`).
- Secrets only via env / Actions secrets. `service_role` is server-side only.
- Finance / HR / Legal / Risk / Grants are **out of scope** — not crawled, not indexed.

## Status
Schema validated on Postgres 16; extraction + load + search proven end-to-end against the real
portal. Pending inputs before a live run: the Analytics SharePoint site id, the Entra app, an
LLM key, and a named curator (see the Phase 0 Runbook, "Prerequisites").
