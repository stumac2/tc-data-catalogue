#!/usr/bin/env python3
"""Stamp a version onto local js/css references in web/*.html.

GitHub Pages serves assets with a 10-minute cache and the script tags carry
no version, so a returning visitor keeps running the previous deploy's code
until the cache expires. Giving each deploy its own query string makes a
changed file a new URL, so it is fetched immediately.

Run before committing any change to web/: python3 tools/stamp.py
"""
import glob, os, re, time

def version():
    # wall-clock, so two commits in the same minute still get distinct URLs
    return time.strftime('%Y%m%d%H%M%S', time.gmtime())

V = version()
LOCAL = re.compile(r'(?P<attr>\b(?:src|href)=")(?P<file>[A-Za-z0-9_.-]+\.(?:js|css))(?:\?v=\d+)?(?P<end>")')
changed = []
for path in sorted(glob.glob('web/*.html')):
    s = open(path, encoding='utf-8').read()
    new = LOCAL.sub(lambda m: f'{m.group("attr")}{m.group("file")}?v={V}{m.group("end")}', s)
    if new != s:
        open(path, 'w', encoding='utf-8').write(new)
        changed.append(os.path.basename(path))
print(f'version {V}; stamped: {", ".join(changed) if changed else "nothing to change"}')
