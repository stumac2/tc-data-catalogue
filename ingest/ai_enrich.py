#!/usr/bin/env python3
"""AI-assisted metadata drafting for records that need it (mainly SharePoint files).

For each draft record missing rich metadata, ask an LLM to propose values —
constrained to the controlled vocabularies and gazetteer loaded from the DB —
and write them back with a per-field confidence. A human then approves in the
curator queue (web/curator.html). Nothing here auto-approves.

The model is told: only use codes from the provided lists; return null if unknown;
never invent licence or sensitivity. Those stay for a human.

Env: DATABASE_URL, LLM_API_KEY, LLM_MODEL (default a small capable model),
     LLM_PROVIDER = anthropic | openai  (default anthropic)
"""
import json
import os
import re
import sys
import psycopg2
import psycopg2.extras as extras
import requests

PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")
MODEL = os.environ.get("LLM_MODEL", "claude-haiku-4-5")


def load_vocab(cur):
    v = {}
    for tbl, col in [("vocab_theme", "code"), ("vocab_format", "code"),
                     ("vocab_source", "code")]:
        cur.execute(f"select {col}, label from {tbl}")
        v[tbl] = {code: label for code, label in cur.fetchall()}
    return v


def build_prompt(rec, vocab):
    themes = ", ".join(f"{c} ({l})" for c, l in vocab["vocab_theme"].items())
    formats = ", ".join(vocab["vocab_format"].keys())
    sources = ", ".join(f"{c} ({l})" for c, l in vocab["vocab_source"].items())
    return f"""You are cataloguing an internal data file for Think City (urban data, Malaysia).
Propose metadata as STRICT JSON with these keys only:
  title, description, theme, keywords (array), spatial_resolution, time_start (YYYY or null),
  time_end (YYYY or null), format, confidence (0..1 object per field).

Rules:
- theme MUST be one of: {themes}
- format MUST be one of: {formats}
- source hint only (do not set licence or sensitivity — a human sets those).
- spatial_resolution one of: country, state, district, mukim, point, hex, raster, or null.
- If a value is unknown, use null. DO NOT GUESS. Lower the confidence when unsure.
- Geographies are Malaysian states/districts/mukims; put place names in keywords, not codes.

File:
  name: {rec['title']}
  current description: {rec.get('description') or ''}
  format guess: {rec.get('format')}
Return ONLY the JSON object.
Known sources for reference (optional): {sources}
"""


def call_llm(prompt):
    key = os.environ["LLM_API_KEY"]
    if PROVIDER == "anthropic":
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": MODEL, "max_tokens": 700,
                  "messages": [{"role": "user", "content": prompt}]}, timeout=90)
        r.raise_for_status()
        return r.json()["content"][0]["text"]
    else:  # openai-compatible
        base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
        r = requests.post(f"{base}/chat/completions",
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": MODEL, "messages": [{"role": "user", "content": prompt}]},
                          timeout=90)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def parse_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else {}


def year_date(y, end=False):
    if not y:
        return None
    m = re.search(r"(19|20)\d{2}", str(y))
    return f"{m.group(0)}-12-31" if end and m else (f"{m.group(0)}-01-01" if m else None)


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = conn.cursor(cursor_factory=extras.RealDictCursor)
    vocab = load_vocab(cur)
    cur.execute("""select id, title, description, format from dataset
                   where status='draft' and origin='sharepoint'
                     and (theme is null or ai_confidence is null)
                   order by created_at limit %s""", (limit,))
    rows = cur.fetchall()
    print(f"enriching {len(rows)} records")
    up = conn.cursor()
    for rec in rows:
        try:
            proposal = parse_json(call_llm(build_prompt(rec, vocab)))
        except Exception as e:  # noqa
            print("  llm error on", rec["title"], e); continue
        theme = proposal.get("theme")
        if theme not in vocab["vocab_theme"]:
            theme = None
        fmt = proposal.get("format") if proposal.get("format") in vocab["vocab_format"] else rec["format"]
        conf = proposal.get("confidence") or {}
        avg_conf = round(sum(v for v in conf.values() if isinstance(v, (int, float))) /
                         max(1, len([v for v in conf.values() if isinstance(v, (int, float))])), 2)
        up.execute(
            """update dataset set
                 title=coalesce(%s,title), description=coalesce(%s,description),
                 theme=%s, keywords=%s, spatial_resolution=%s,
                 time_start=%s, time_end=%s, format=%s, ai_confidence=%s, updated_at=now()
               where id=%s""",
            (proposal.get("title"), proposal.get("description"), theme,
             proposal.get("keywords") or [], proposal.get("spatial_resolution"),
             year_date(proposal.get("time_start")), year_date(proposal.get("time_end"), end=True),
             fmt, avg_conf, rec["id"]))
    conn.commit()
    print("done — review in the curator queue; nothing was auto-approved")
    conn.close()


if __name__ == "__main__":
    main()
