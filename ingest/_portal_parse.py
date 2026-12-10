"""Shared helpers to extract data definitions from the Analytics Portal index.html.

The portal embeds its data as JS object/array literals (`const NAME = {...};`).
Boundary layers (STATES / MAP / MKMAP) are valid JSON; the layer registries
(GEE_COLS / RASTER / HEXGROUPS) are JS, so we regex those.

Nothing here downloads or copies portal *data* — we read definitions/metadata only.
"""
import re
import json


def read_portal(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def extract_literal(text, name):
    """Return the substring of the first balanced {...} or [...] after `name =`."""
    m = re.search(r"\b" + re.escape(name) + r"\s*=\s*", text)
    if not m:
        raise ValueError(f"{name} not found")
    i = m.end()
    if text[i] not in "{[":
        raise ValueError(f"{name} is not an object/array literal")
    open_ch = text[i]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    for j in range(i, len(text)):
        c = text[j]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
    raise ValueError(f"unterminated literal for {name}")


def extract_json(text, name):
    """Extract a JSON literal (double-quoted) and parse it."""
    return json.loads(extract_literal(text, name))


# ── Layer registries (JS literals → regex) ──────────────────────────────────

def parse_gee_cols(text):
    """{col: {label, ramp, unit, mn, mx}} — skips the huge base64 `d` blob."""
    blob = extract_literal(text, "GEE_COLS")
    out = {}
    pat = re.compile(
        r"'(?P<col>[A-Za-z0-9_]+)':\{label:'(?P<label>[^']*)',"
        r"ramp:'(?P<ramp>[^']*)',unit:'(?P<unit>[^']*)',"
        r"mn:(?P<mn>-?[0-9.eE+-]+),mx:(?P<mx>-?[0-9.eE+-]+)")
    for m in pat.finditer(blob):
        out[m.group("col")] = {
            "label": m.group("label"), "ramp": m.group("ramp"),
            "unit": m.group("unit"),
            "mn": float(m.group("mn")), "mx": float(m.group("mx")),
        }
    return out


def parse_raster(text):
    """The RASTER array of earth-observation tile layers."""
    blob = extract_literal(text, "RASTER")
    out = []
    pat = re.compile(
        r"\{key:'(?P<key>[^']+)',title:'(?P<title>[^']+)',"
        r"tiles:'(?P<tiles>[^']+)',minZoom:\d+,maxZoom:\d+,"
        r"min:(?P<min>[^,]+),max:(?P<max>[^,]+),unit:'(?P<unit>[^']*)',"
        r"palette:\[[^\]]*\],attribution:'(?P<attr>[^']+)'")
    for m in pat.finditer(blob):
        out.append({
            "key": m.group("key"), "title": m.group("title"),
            "tiles": m.group("tiles"), "unit": m.group("unit"),
            "attribution": m.group("attr"),
        })
    return out


def parse_hexgroups(text):
    """Descriptions for hex columns: {col: {group, title, desc}} keyed by col (hx_ stripped)."""
    blob = extract_literal(text, "HEXGROUPS")
    out = {}
    # group name markers
    for gm in re.finditer(r"\{name:'(?P<group>[^']*)',[^[]*\[(?P<rows>.*?)\]\}", blob, re.S):
        group = gm.group("group")
        for rm in re.finditer(r"\['(?P<key>hx_[A-Za-z0-9_]+)','(?P<title>[^']*)','(?P<desc>[^']*)'\]",
                              gm.group("rows")):
            col = rm.group("key")[3:]  # strip hx_
            out[col] = {"group": group, "title": rm.group("title"), "desc": rm.group("desc")}
    return out


def footer_note(text):
    m = re.search(r"Sources:\s*(.*?)</div>", text, re.S)
    return re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
