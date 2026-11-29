"""Retire the standalone playbooks site in favour of the Data Asset Management Hub (owner decision, 29 November 2026).

The playbooks are now one portal with the Hub (gds-dtx/data-asset-management-hub). This repository stays the single place
where DAM content is written; CI keeps building, checking and health-running the full site, publishes it to the
`published-site` branch for the Hub to merge, and publishes the result of this script to GitHub Pages:

  - every page forwards to the same page in the Hub (or, for the five pages the Hub merged into its own, to that page),
    keeping any #section in the address;
  - data files, downloads, feeds, templates and the embeddable fragments under embed/ keep being served unchanged at
    their addresses, so harvesters and intranets that use them do not break.

Usage: python tools/retire.py [--site site] [--out site-retired] [--hub https://gds-dtx.github.io/data-asset-management-hub/]
"""
import argparse, html, shutil
from pathlib import Path

HUB = "https://gds-dtx.github.io/data-asset-management-hub/"
# pages the Hub merged into its own pages (Hub release 2026-11-29.6); everything else keeps its path under playbooks/
MERGED = {"test.html": "index.html#test", "research.html": "index.html#say", "contact.html": "index.html#say--contact",
          "site-map.html": "index.html#sitemap", "guide.html": "index.html#help"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; object-src 'none'")
MARK = "dmh-retired"   # the Hub's merge refuses any page carrying this, so it never merges a forwarding page
JS = """// Forward to the same place in the Data Asset Management Hub, keeping any #section (retire.py).
(function () {
  var t = document.documentElement.getAttribute('data-target');
  if (t && /^https:\\/\\/gds-dtx\\.github\\.io\\/data-asset-management-hub\\//.test(t)) {
    var h = location.hash && t.indexOf('#') < 0 ? location.hash : '';
    location.replace(t + h);
  }
})();
"""


def target(rel, hub=HUB):
    return hub + (MERGED[rel] if rel in MERGED else "playbooks/" + rel)


def forward_page(rel, hub=HUB):
    t = html.escape(target(rel, hub))
    up = "../" * rel.count("/")
    return (f'<!doctype html><html lang="en-GB" data-target="{t}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
            f'<meta name="{MARK}" content="2026-11-29"><meta name="robots" content="noindex">'
            f'<title>This page has moved to the Data Asset Management Hub</title>'
            f'<meta name="description" content="The DAM capability playbooks are now part of the Data Asset Management Hub. This address forwards there.">'
            f'<link rel="canonical" href="{t}"><meta http-equiv="refresh" content="0; url={t}">'
            f'<script src="{up}assets/retired.js"></script></head><body>'
            f'<main><h1>This page has moved</h1><p>The DAM capability playbooks are now part of the Data Asset Management Hub, '
            f'with the same content. <a href="{t}">Go to this page in the Hub</a>.</p></main></body></html>\n')


def retire(site, out, hub=HUB):
    site, out = Path(site), Path(out)
    if out.exists():
        shutil.rmtree(out)
    pages = kept = 0
    for p in sorted(site.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(site).as_posix()
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".html") and not rel.startswith("embed/"):
            dest.write_text(forward_page(rel, hub), encoding="utf-8")
            pages += 1
        else:
            shutil.copy2(p, dest)
            kept += 1
    (out / "assets").mkdir(parents=True, exist_ok=True)
    (out / "assets" / "retired.js").write_text(JS, encoding="utf-8")
    return pages, kept


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--site", default="site")
    a.add_argument("--out", default="site-retired")
    a.add_argument("--hub", default=HUB)
    x = a.parse_args()
    n, k = retire(x.site, x.out, x.hub)
    print(f"Retired {n} pages to forward to {x.hub}; kept {k} files unchanged")
