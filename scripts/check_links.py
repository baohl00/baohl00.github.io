#!/usr/bin/env python3
"""Check every link on the site before pushing.

Usage:  python3 scripts/check_links.py [page.html ...]   (default: index.html)

Reports, per link: OK, BROKEN (4xx/5xx, timeout, missing local file),
EMPTY (href="" or "#"), or BLOCKED (sites like IEEE/LinkedIn/OpenReview that
refuse automated requests -- open those once in a browser).
Also flags duplicate id="..." attributes and #anchors that point nowhere.
"""
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
BLOCKED_CODES = {401, 403, 405, 418, 429, 999}


class Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.in_comment = [], [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        for key in ("href", "src"):
            if key in a and tag in ("a", "img", "link", "script"):
                self.links.append((tag, a[key] if a[key] is not None else "", self.getpos()[0]))


def check_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return "OK", r.status
    except urllib.error.HTTPError as e:
        return ("BLOCKED" if e.code in BLOCKED_CODES else "BROKEN"), e.code
    except Exception as e:  # timeouts, DNS, TLS
        return "BROKEN", type(e).__name__


def main(pages):
    problems = 0
    for page in pages:
        path = ROOT / page
        c = Collector()
        c.feed(path.read_text(encoding="utf-8"))
        print(f"\n== {page}: {len(c.links)} links ==")

        dupes = {i for i in c.ids if c.ids.count(i) > 1}
        for d in sorted(dupes):
            print(f"  DUPLICATE id=\"{d}\"")
            problems += 1

        external = sorted({h for _, h, _ in c.links if h.startswith(("http://", "https://"))})
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = dict(zip(external, ex.map(check_url, external)))

        for tag, href, line in c.links:
            if href in ("", "#"):
                status, detail = "EMPTY", ""
            elif href.startswith("#"):
                ok = href[1:] in c.ids
                status, detail = ("OK" if ok else "BROKEN"), ("anchor" if ok else "no such id")
            elif href.startswith(("mailto:", "tel:")):
                status, detail = "OK", "mailto"
            elif href.startswith(("http://", "https://")):
                status, detail = results[href]
            else:
                local = (path.parent / href.split("#")[0].split("?")[0])
                status, detail = ("OK", "local") if local.exists() else ("BROKEN", "file missing")
            if status != "OK":
                problems += status in ("BROKEN", "EMPTY")
            print(f"  {status:8} {str(detail):12} L{line:<4} {href}")

    print(f"\n{problems} problem(s). BLOCKED links can't be checked automatically -- open them in a browser.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["index.html"]))
