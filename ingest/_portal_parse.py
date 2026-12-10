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


# ─────────────────────────────────────────────────────────────
# Tolerant JS value parser.
#
# The later portal registries were appended by hand over time, so one literal
# can mix double-quoted JSON with single-quoted JS, bare identifier keys, and
# string concatenation against a const defined just above it (PROV uses HIES,
# BASIC and MET that way). json.loads chokes on all three. This reads the
# literal directly instead, and returns the sentinel SKIP for any value it
# cannot represent (arrow functions in DLAYERS' `fmt`, mainly), so the caller
# can drop that key and keep the rest of the object.
# ─────────────────────────────────────────────────────────────

SKIP = object()

_WS = " \t\r\n"
_IDENT_START = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$"
_IDENT = _IDENT_START + "0123456789"


class JSParseError(ValueError):
    pass


class _JS:
    def __init__(self, text, consts=None):
        self.s = text
        self.i = 0
        self.consts = consts or {}

    # -- helpers ------------------------------------------------------
    def ws(self):
        while self.i < len(self.s):
            c = self.s[self.i]
            if c in _WS:
                self.i += 1
            elif self.s.startswith("/*", self.i):
                end = self.s.find("*/", self.i + 2)
                self.i = len(self.s) if end < 0 else end + 2
            elif self.s.startswith("//", self.i):
                end = self.s.find("\n", self.i)
                self.i = len(self.s) if end < 0 else end + 1
            else:
                return

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def eat(self, ch):
        if self.peek() != ch:
            raise JSParseError(f"expected {ch!r} at {self.i}: {self.s[self.i:self.i+40]!r}")
        self.i += 1

    # -- scalars ------------------------------------------------------
    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "\\":
                nxt = self.s[self.i + 1]
                if nxt == "u":
                    out.append(chr(int(self.s[self.i + 2:self.i + 6], 16)))
                    self.i += 6
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b",
                            "f": "\f", "0": "\0"}.get(nxt, nxt))
                self.i += 2
                continue
            if c == q:
                self.i += 1
                return "".join(out)
            out.append(c)
            self.i += 1
        raise JSParseError("unterminated string")

    def ident(self):
        start = self.i
        while self.i < len(self.s) and self.s[self.i] in _IDENT:
            self.i += 1
        return self.s[start:self.i]

    def number(self):
        start = self.i
        if self.s[self.i] in "+-":
            self.i += 1
        while self.i < len(self.s) and (self.s[self.i].isdigit() or self.s[self.i] in ".eE+-"):
            # stop a trailing exponent sign from swallowing the next entry
            if self.s[self.i] in "+-" and self.s[self.i - 1] not in "eE":
                break
            self.i += 1
        raw = self.s[start:self.i]
        try:
            return int(raw)
        except ValueError:
            return float(raw)

    # -- containers ---------------------------------------------------
    def array(self):
        self.eat("[")
        out = []
        while True:
            if self.peek() == "]":
                self.i += 1
                return out
            out.append(self.value())
            if self.peek() == ",":
                self.i += 1

    def obj(self):
        self.eat("{")
        out = {}
        while True:
            c = self.peek()
            if c == "}":
                self.i += 1
                return out
            key = self.string() if c in "\"'" else self.ident()
            self.eat(":")
            val = self.value()
            if val is not SKIP:
                out[key] = val
            if self.peek() == ",":
                self.i += 1

    # -- any value ----------------------------------------------------
    def value(self):
        c = self.peek()
        if c == "{":
            return self.obj()
        if c == "[":
            return self.array()
        if c in "\"'":
            return self.concat(self.string())
        if c.isdigit() or c in "+-.":
            return self.number()
        if c in _IDENT_START:
            word = self.ident()
            if word == "true":
                return True
            if word == "false":
                return False
            if word in ("null", "undefined"):
                return None
            if word in self.consts:
                return self.concat(self.consts[word])
            # an arrow function, a call, anything else: skip to the value's end
            self.skip_rest()
            return SKIP
        raise JSParseError(f"unexpected {c!r} at {self.i}")

    def concat(self, first):
        """Fold `A + 'b' + C` into one string; a non-string operand aborts."""
        out = first
        while True:
            save = self.i
            if self.peek() != "+":
                return out
            self.i += 1
            c = self.peek()
            if c in "\"'":
                out += self.string()
            elif c in _IDENT_START:
                word = self.ident()
                if word not in self.consts:
                    self.i = save
                    return out
                out += self.consts[word]
            else:
                self.i = save
                return out

    def skip_rest(self):
        """Advance past a value we cannot represent, to its ',' or closing brace."""
        depth = 0
        while self.i < len(self.s):
            c = self.s[self.i]
            if c in "\"'":
                self.string()
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth == 0:
                    return
                depth -= 1
            elif c == "," and depth == 0:
                return
            self.i += 1


def js_value(text, consts=None):
    """Parse one JS literal (object or array) into Python."""
    return _JS(text, consts).value()


def js_literal(text, name):
    """Return the source of `const <name> = <literal>`, brace-matched."""
    for m in re.finditer(r"\bconst\s+" + re.escape(name) + r"\s*=\s*", text):
        start = m.end()
        if start >= len(text) or text[start] not in "{[":
            continue
        op = text[start]
        cl = "}" if op == "{" else "]"
        depth, i, q, esc = 0, start, None, False
        while i < len(text):
            c = text[i]
            if q:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == q:
                    q = None
            elif c in "\"'`":
                q = c
            elif c == op:
                depth += 1
            elif c == cl:
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            i += 1
        return text[start:i]
    return None


def parse_registry(text, name, consts=None):
    """Parse a top-level `const <name> = {...}` / `[...]` registry."""
    lit = js_literal(text, name)
    if lit is None:
        return None
    return js_value(lit, consts)


def parse_prov(text):
    """Indicator provenance: key -> [source, year, geography, direction, rationale].

    PROV's source strings are built by concatenating three consts declared on
    the lines above it, so those are resolved first.
    """
    consts = {}
    for m in re.finditer(r"\b(HIES|BASIC|MET)\s*=\s*('(?:[^'\\]|\\.)*')", text):
        consts[m.group(1)] = js_value(m.group(2))
    return parse_registry(text, "PROV", consts) or {}


def parse_guide(text):
    """GUIDE: layer key -> {name, lede, ask}.

    The lede is prose plus, after a bold "Source:" marker, the layer's stated
    provenance - the upstream collection, its version and often the compositing
    window. Returns each entry with that split out as `blurb` and `source`.
    """
    guide = parse_registry(text, "GUIDE") or {}
    out = {}
    for key, g in guide.items():
        if not isinstance(g, dict):
            continue
        lede = g.get("lede", "") or ""
        m = re.search(r"<b>\s*Source:\s*</b>\s*(.*)$", lede, re.S | re.I)
        source = strip_tags(m.group(1)) if m else ""
        blurb = strip_tags(lede[:m.start()] if m else lede)
        out[key] = {"name": g.get("name", ""), "blurb": blurb,
                    "source": source, "lede": lede}
    return out


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = (s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
          .replace("&nbsp;", " ").replace("&#39;", "'").replace("&quot;", '"'))
    return re.sub(r"\s+", " ", s).strip()


def year_span(*strings):
    """First plausible year or year range in the text, as (start, end).

    Handles "1981-2023", "2023-24" (the short second year) and a bare year.
    Returns (None, None) when nothing year-like is there, which is the right
    answer for a terrain layer rather than a gap.
    """
    for s in strings:
        if not s:
            continue
        m = re.search(r"\b((?:19|20)\d{2})\s*[-–]\s*((?:19|20)?\d{2})\b", s)
        if m:
            a = int(m.group(1))
            b = int(m.group(2))
            if b < 100:                      # "2023-24" -> 2024
                b += (a // 100) * 100
            if b >= a:
                return a, b
        m = re.search(r"\b((?:19|20)\d{2})\b", s)
        if m:
            y = int(m.group(1))
            return y, y
    return None, None
