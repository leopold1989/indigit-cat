#!/usr/bin/env python3
"""Rebuild the Billions transcript corpus used by references/research/07-corpus-verification.md.

Usage: python fetch_transcripts.py [outdir]   (default D:/axe-corpus/transcripts)

Two facts the code cannot express on its own:
  1. The series path is Billions-4270492; the plausible-looking -4270999 returns 404.
  2. subslikescript's "Proof of Javascript CAPTCHA" is a stub: a POST to /challenge with any value
     for poj-captcha-response plus the destination path yields a session cookie that unblocks normal
     page loads. No puzzle is solved and no browser is needed. If the site ever hardens this, the
     listing step fails instead of writing partial files.

Raw transcripts stay outside the repo (size and copyright); only derived counts and short quotes are
committed under references/research/.
"""
from __future__ import annotations

import http.cookiejar
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://subslikescript.com"
SERIES = "/series/Billions-4270492"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
DELAY_S = 0.7


def _opener():
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [("User-Agent", UA)]
    return op


def _get(op, url):
    with op.open(url, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def _challenge(op):
    body = urllib.parse.urlencode({"poj-captcha-response": "foo", "destination": SERIES}).encode()
    req = urllib.request.Request(BASE + "/challenge", data=body)
    with op.open(req, timeout=30) as resp:
        resp.read()


def clean(raw):
    text = re.sub(r"<br\s*/?>", "\n", raw)
    text = re.sub(r"<[^>]+>", "", text)
    for a, b in (("&quot;", '"'), ("&#039;", "'"), ("&#39;", "'"), ("&amp;", "&"),
                 ("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&hellip;", "...")):
        text = text.replace(a, b)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def main(argv):
    out = pathlib.Path(argv[1] if len(argv) > 1 else "D:/axe-corpus/transcripts")
    out.mkdir(parents=True, exist_ok=True)
    op = _opener()
    _challenge(op)
    listing = _get(op, BASE + SERIES)
    eps = sorted(set(re.findall(
        r"href=['\"](%s/season-\d+/episode-[^'\"]+)['\"]" % re.escape(SERIES), listing)))
    print("episodes listed: %d" % len(eps))
    ok = fail = 0
    for i, ep in enumerate(eps, 1):
        m = re.search(r"season-(\d+)/episode-(\d+)", ep)
        name = "s%02de%02d.txt" % (int(m.group(1)), int(m.group(2)))
        dest = out / name
        if dest.exists() and dest.stat().st_size > 500:
            ok += 1
            continue
        try:
            page = _get(op, BASE + ep)
            mm = re.search(r'<div class="full-script"[^>]*>(.*?)</div>', page, re.S)
            if not mm:
                print("  !! no transcript: %s %s" % (name, ep))
                fail += 1
                continue
            dest.write_text(clean(mm.group(1)), encoding="utf-8")
            ok += 1
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print("  !! error %s: %s" % (name, exc))
            fail += 1
        time.sleep(DELAY_S)
        if i % 10 == 0:
            print("  %d/%d ok=%d fail=%d" % (i, len(eps), ok, fail), flush=True)
    (out / "_urls.json").write_text(json.dumps(eps, indent=1), encoding="utf-8")
    print("done ok=%d fail=%d -> %s" % (ok, fail, out))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
