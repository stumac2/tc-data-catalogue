#!/usr/bin/env python3
"""Read-only crawl of ONE SharePoint site (the Analytics site) via Microsoft Graph.

Captures mechanical metadata only (name, path, webUrl, size, modified, author,
extension) for data-like files and upserts them as draft catalogue records
(origin='sharepoint'). Never downloads or copies file bodies; never writes to
SharePoint. The AI enrich step (ai_enrich.py) fills richer metadata afterwards.

Requires an Entra app with Microsoft Graph **Sites.Selected** granted on this
one site only. Env:
  GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET
  SHAREPOINT_SITE_ID              e.g. contoso.sharepoint.com,<siteGuid>,<webGuid>
  DATABASE_URL
"""
import os
import sys
import msal
import requests
import psycopg2

GRAPH = "https://graph.microsoft.com/v1.0"
DATA_EXT = {".csv", ".xlsx", ".xls", ".tsv", ".json", ".geojson", ".shp", ".zip",
            ".gpkg", ".tif", ".tiff", ".kml", ".kmz", ".parquet", ".pdf"}
SKIP_HINT = ("template", "~$", "thumbs.db", "draft-", "copy of")


def token():
    app = msal.ConfidentialClientApplication(
        os.environ["GRAPH_CLIENT_ID"],
        authority=f"https://login.microsoftonline.com/{os.environ['GRAPH_TENANT_ID']}",
        client_credential=os.environ["GRAPH_CLIENT_SECRET"])
    res = app.acquire_token_for_client(["https://graph.microsoft.com/.default"])
    if "access_token" not in res:
        sys.exit(f"auth failed: {res.get('error_description')}")
    return res["access_token"]


def get(url, tok):
    r = requests.get(url, headers={"Authorization": f"Bearer {tok}"}, timeout=60)
    r.raise_for_status()
    return r.json()


def walk_drive(drive_id, tok, item_id="root"):
    """Yield file items under a drive, recursing into folders."""
    url = f"{GRAPH}/drives/{drive_id}/items/{item_id}/children?$top=200"
    while url:
        page = get(url, tok)
        for it in page.get("value", []):
            if it.get("folder"):
                yield from walk_drive(drive_id, tok, it["id"])
            elif it.get("file"):
                yield it
        url = page.get("@odata.nextLink")


def is_data_file(name):
    low = name.lower()
    if any(h in low for h in SKIP_HINT):
        return False
    return os.path.splitext(low)[1] in DATA_EXT


def ext_to_format(name):
    e = os.path.splitext(name.lower())[1]
    return {".csv": "csv", ".tsv": "csv", ".xlsx": "xlsx", ".xls": "xlsx",
            ".json": "json", ".geojson": "geojson", ".shp": "shp", ".gpkg": "gpkg",
            ".tif": "geotiff", ".tiff": "geotiff", ".pdf": "pdf"}.get(e, "other")


def main():
    site = os.environ["SHAREPOINT_SITE_ID"]
    tok = token()
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = conn.cursor()
    # avoid duplicate inserts on re-run: key on access_url
    cur.execute("create unique index if not exists dataset_sp_url_uix "
                "on dataset(access_url) where origin='sharepoint'")
    drives = get(f"{GRAPH}/sites/{site}/drives", tok)["value"]
    n = 0
    for d in drives:
        for it in walk_drive(d["id"], tok):
            if is_data_file(it["name"]):
                try:
                    cur.execute(
                        """insert into dataset (title, description, format, access_url, origin,
                             sensitivity, availability, status, update_frequency, source_code)
                           values (%s,%s,%s,%s,'sharepoint','internal','available','draft','unknown','think-city')
                           on conflict (access_url) where origin='sharepoint' do update
                             set title=excluded.title, format=excluded.format, updated_at=now()""",
                        (it["name"], f"SharePoint file: {it['name']}. "
                                     f"Modified {it.get('lastModifiedDateTime')}. "
                                     f"Size {it.get('size', 0)} bytes.",
                         ext_to_format(it["name"]), it.get("webUrl")))
                    n += 1
                except Exception as e:  # noqa
                    print("skip", it.get("name"), e)
    conn.commit()
    print(f"crawled {site}: {n} data files upserted as drafts")
    conn.close()


if __name__ == "__main__":
    main()
