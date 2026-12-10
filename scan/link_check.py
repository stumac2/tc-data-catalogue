#!/usr/bin/env python3
"""Daily link-health check: verify each dataset's access_url still resolves.

Sets dataset.link_status ('ok'|'broken') and link_checked_at. Runs on a schedule
(GitHub Actions). Keeps the catalogue honest without a server.

Env: DATABASE_URL
"""
import os
import psycopg2
import requests

TIMEOUT = 20
HEADERS = {"User-Agent": "tc-data-catalogue-linkcheck/0.1"}


def check(url):
    try:
        r = requests.head(url, allow_redirects=True, timeout=TIMEOUT, headers=HEADERS)
        if r.status_code >= 400 or r.status_code == 405:
            r = requests.get(url, stream=True, timeout=TIMEOUT, headers=HEADERS)
        return "ok" if r.status_code < 400 else "broken"
    except requests.RequestException:
        return "broken"


def main():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = conn.cursor()
    cur.execute("select id, access_url from dataset where access_url is not null")
    rows = cur.fetchall()
    ok = broken = 0
    for did, url in rows:
        status = check(url)
        ok += status == "ok"
        broken += status == "broken"
        cur.execute("update dataset set link_status=%s, link_checked_at=now() where id=%s",
                    (status, did))
    conn.commit()
    print(f"checked {len(rows)} links: {ok} ok, {broken} broken")
    if broken:
        cur.execute("select title, access_url from dataset where link_status='broken' order by title")
        for t, u in cur.fetchall():
            print("  BROKEN:", t, "->", u)
    conn.close()


if __name__ == "__main__":
    main()
