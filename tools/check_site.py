#!/usr/bin/env python3
"""Static checks on the built site and the repository. One check per function; each records the defect or rule it exists for.

Usage: python tools/check_site.py [--site site] [--repo .]
Exit code 0 when every check passes, 1 otherwise.
"""
import argparse
import csv
import html
import json
import re
import urllib.parse
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
TEXT_EXT = {'.html', '.css', '.js', '.json', '.jsonld', '.csv', '.ttl', '.xml', '.md', '.yaml', '.yml', '.py', '.txt', '.cff'}
MEDIA_EXT = {'.pptx', '.ppt', '.key', '.odp', '.mp4', '.mov', '.webm', '.m4v', '.avi'}


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.dup_ids, self.links, self.tags = set(), set(), [], []
        self.h1 = 0
        self.title = ''
        self._in_title = False
        self.scripts, self.inline_scripts, self.styles_attr = [], [], 0
        self.ldjson, self._in_ld, self._buf = [], False, ''
        self.lang = None
        self.metas = {}
        self.first_focusable = None
        self.tables, self._table = [], None
        self.svg_imgs = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if 'id' in a:
            (self.dup_ids if a['id'] in self.ids else self.ids).add(a['id'])
        if 'style' in a:
            self.styles_attr += 1
        if tag == 'html':
            self.lang = a.get('lang')
        if tag == 'title':
            self._in_title = True
        if tag == 'h1':
            self.h1 += 1
        if tag == 'meta' and a.get('name'):
            self.metas[a['name']] = a.get('content')
        if tag == 'meta' and a.get('http-equiv'):
            self.metas[a['http-equiv'].lower()] = a.get('content')
        if tag == 'a' and 'href' in a:
            self.links.append(a['href'])
            if self.first_focusable is None:
                self.first_focusable = a
        if tag == 'link' and 'href' in a:
            self.links.append(a['href'])
        if tag == 'script':
            if 'src' in a:
                self.scripts.append(a['src']); self.links.append(a['src'])
            elif a.get('type') == 'application/ld+json':
                self._in_ld, self._buf = True, ''
            elif a.get('type') != 'application/json':
                self.inline_scripts.append(a)
        if tag in ('button', 'input', 'select') and self.first_focusable is None:
            self.first_focusable = a
        if tag == 'table':
            self._table = {'caption': False, 'th': 0, 'th_scoped': 0}
        if tag == 'caption' and self._table is not None:
            self._table['caption'] = True
        if tag == 'th' and self._table is not None:
            self._table['th'] += 1
            if a.get('scope') in ('col', 'row'):
                self._table['th_scoped'] += 1
        if tag == 'svg' and a.get('role') == 'img':
            self.svg_imgs.append(a)

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        if tag == 'script' and self._in_ld:
            self.ldjson.append(self._buf); self._in_ld = False
        if tag == 'table' and self._table is not None:
            self.tables.append(self._table); self._table = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_ld:
            self._buf += data


def parse(path):
    p = Page()
    p.feed(path.read_text(encoding='utf-8'))
    return p


def text_files(base):
    for f in base.rglob('*'):
        if f.is_file() and '.git' not in f.parts and 'node_modules' not in f.parts and f.suffix.lower() in TEXT_EXT:
            yield f


# --- checks ------------------------------------------------------------------
def c01_page_basics(site, repo, pages):
    """Rule: every page is self-describing and accessible at the document level (build standard Launch; WCAG 2.2)."""
    errs = []
    need = ['artefact:id', 'artefact:version', 'artefact:class', 'artefact:as-of', 'artefact:review-date', 'content-security-policy']
    for name, p in pages.items():
        if p.lang != 'en-GB': errs.append(f'{name}: lang is {p.lang}')
        if not p.title.strip(): errs.append(f'{name}: empty title')
        if p.h1 != 1: errs.append(f'{name}: {p.h1} h1 elements')
        for k in need:
            if not p.metas.get(k): errs.append(f'{name}: missing meta {k}')
        ff = p.first_focusable or {}
        if ff.get('href') != '#main' or 'skip' not in (ff.get('class') or ''):
            errs.append(f'{name}: first focusable element is not the skip link')
        if 'main' not in p.ids: errs.append(f'{name}: no #main target')
    return errs


def c02_unique_ids(site, repo, pages):
    """Rule: unique ids on every page (QA bar)."""
    return [f'{n}: duplicate ids {sorted(p.dup_ids)}' for n, p in pages.items() if p.dup_ids]


def c03_links_resolve(site, repo, pages):
    """Rule: every internal link and anchor resolves (QA bar)."""
    errs = []
    for name, p in pages.items():
        for href in p.links:
            if re.match(r'^(https?:|mailto:|tel:|data:)', href):
                # Version 1.8: a share link may open the reader's own email with no recipient; any address is still refused
                if href.startswith('mailto:') and not href.startswith('mailto:?'): errs.append(f'{name}: mailto link {href}')
                continue
            path, _, frag = href.partition('#')
            target = name if not path else path
            f = site / target
            if not f.exists():
                errs.append(f'{name}: missing file {href}'); continue
            if frag and f.suffix == '.html':
                tp = pages.get(target) or parse(f)
                if frag.startswith('tour='):
                    # Version 1.8: a tour link starts a guided tour; the target page must carry that tour
                    tid = frag[5:]
                    src = f.read_text(encoding='utf-8')
                    if 'id="tour-data"' not in src or not re.search(r'"id":\s?"' + re.escape(tid) + '"', src):
                        errs.append(f'{name}: {href} starts a tour the page does not have')
                elif frag not in tp.ids:
                    # Version 1.16.0: a hash-routed page (the asset governance explorer) opens a view named by data-view, not an id
                    if not re.search(r'data-view="' + re.escape(frag) + '"', f.read_text(encoding='utf-8')):
                        errs.append(f'{name}: missing anchor {href}')
    return errs


def c04_no_email(site, repo, pages):
    """Defect D-003: no email address anywhere in content, code or published files (COL-02)."""
    errs = []
    for base in {site.resolve(), repo.resolve()}:
        for f in text_files(base):
            for m in EMAIL.finditer(f.read_text(encoding='utf-8', errors='ignore')):
                if m.group(0).endswith(('.example', '@example.com', '@example.org')):
                    continue
                errs.append(f'{f.relative_to(base)}: email address {m.group(0)}')
    return sorted(set(errs))


def c05_no_external_assets(site, repo, pages):
    """Rule: self-contained pages, no CDN, web font or remote script or stylesheet."""
    errs = []
    for name, p in pages.items():
        for tag, a in p.tags:
            if tag == 'script' and re.match(r'https?:|//', a.get('src', '')): errs.append(f'{name}: remote script {a["src"]}')
            # a canonical or alternate link is an address, not a load; anything the browser fetches must be local
            if tag == 'link' and re.match(r'https?:|//', a.get('href', '')) and (a.get('rel') or '').lower() not in ('canonical', 'alternate'):
                errs.append(f'{name}: remote {a.get("rel")} link {a["href"]}')
            if tag in ('img', 'iframe', 'source') and re.match(r'https?:|//', a.get('src', '')): errs.append(f'{name}: remote {tag}')
    for css in site.rglob('*.css'):
        t = css.read_text(encoding='utf-8')
        if re.search(r'@import|url\(\s*["\']?(https?:|//)', t): errs.append(f'{css.name}: remote import or url()')
    return errs


def c06_dqap_expansion(site, repo, pages):
    """Defect D-001: DQAP is a data quality action plan, never an 'assurance' plan."""
    bad = re.compile(r'data\s+quality\s+assurance\s+plan', re.I)
    return [f'{f}: wrong DQAP expansion' for base in (site, repo / 'content') for f in text_files(base) if bad.search(f.read_text(encoding='utf-8'))]


def c07_no_annex_a(site, repo, pages):
    """Defect D-002: the DAM Policy has no Annex A reporting template; never cite one."""
    bad = re.compile(r'annex\s+a\b', re.I)
    return [f'{f}: cites a non-existent annex' for base in (site, repo / 'content') for f in text_files(base) if bad.search(f.read_text(encoding='utf-8'))]


def c08_provenance_on_requirements(site, repo, pages):
    """Rule VER-07: every requirement row on the spine carries a provenance label and a source link."""
    t = (site / 'dam.html').read_text(encoding='utf-8')
    body = t.split('<tbody id="req-table">', 1)[-1].split('</tbody>', 1)[0]
    rows = re.findall(r'<tr.*?</tr>', body, re.S)
    errs = [] if rows else ['dam.html: no requirement rows']
    for r in rows:
        rid = re.search(r'id="(DAM-R\d+)"', r)
        rid = rid.group(1) if rid else '?'
        cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)
        if len(cells) < 5:
            errs.append(f'{rid}: expected at least 5 cells'); continue
        # the requirement cell itself must carry a label; the source cell's own label does not count
        if 'class="prov ' not in cells[3]: errs.append(f'{rid}: requirement has no provenance label')
        if 'href="https://' not in cells[4]: errs.append(f'{rid}: no source link')
    return errs


def c09_no_decks_or_films(site, repo, pages):
    """Rule: decks and films stay out of the repository unless the owner says otherwise."""
    return [f'{f.relative_to(repo)}: deck or film in repository' for f in repo.rglob('*')
            if f.is_file() and '.git' not in f.parts and 'node_modules' not in f.parts and f.suffix.lower() in MEDIA_EXT]


def c10_tables(site, repo, pages):
    """Rule: tables captioned and scoped, inside labelled scroll regions (QA bar)."""
    errs = []
    for name, p in pages.items():
        for i, t in enumerate(p.tables):
            if not t['caption']: errs.append(f'{name}: table {i + 1} has no caption')
            if t['th'] != t['th_scoped']: errs.append(f'{name}: table {i + 1} has unscoped headers')
        wraps = [a for tag, a in p.tags if tag == 'div' and 'table-wrap' in (a.get('class') or '')]
        for w in wraps:
            if w.get('role') != 'region' or not w.get('aria-labelledby'): errs.append(f'{name}: unlabelled table region')
        if len(wraps) != len(p.tables): errs.append(f'{name}: {len(p.tables)} tables but {len(wraps)} scroll regions')
    return errs


def c11_machine_readable(site, repo, pages):
    """Rule: machine-readable metadata and open data files parse."""
    errs = []
    for name, p in pages.items():
        if not p.ldjson: errs.append(f'{name}: no JSON-LD')
        for block in p.ldjson:
            try:
                j = json.loads(block)
                for k in ('@type', 'name', 'identifier', 'version', 'dateModified'):
                    if k not in j: errs.append(f'{name}: JSON-LD missing {k}')
            except ValueError as e:
                errs.append(f'{name}: JSON-LD does not parse ({e})')
    for f in (site / 'data').glob('*.json*'):
        try: json.loads(f.read_text(encoding='utf-8'))
        except ValueError as e: errs.append(f'{f.name}: does not parse ({e})')
    for f in (site / 'data').glob('*.csv'):
        rows = list(csv.reader(f.read_text(encoding='utf-8').splitlines()))
        if len(rows) < 2 or any(len(r) != len(rows[0]) for r in rows): errs.append(f'{f.name}: ragged or empty CSV')
    ttl = (site / 'data' / 'vocabulary.ttl').read_text(encoding='utf-8')
    if ttl.count(' a skos:Concept') < 1: errs.append('vocabulary.ttl: no concepts')
    return errs


def c12_csp_clean(site, repo, pages):
    """Rule: Content Security Policy holds, so no inline style attributes or executable inline scripts."""
    errs = []
    for name, p in pages.items():
        if p.styles_attr: errs.append(f'{name}: {p.styles_attr} inline style attributes')
        if p.inline_scripts: errs.append(f'{name}: {len(p.inline_scripts)} inline executable scripts')
        csp = p.metas.get('content-security-policy', '')
        if "script-src 'self'" not in csp or 'unsafe-inline' in csp: errs.append(f'{name}: weak CSP')
    return errs


def c13_accessible_graphics(site, repo, pages):
    """Rule: barcode, QR code and every graphic with role=img has an accessible name (colophon)."""
    errs = []
    for name, p in pages.items():
        if len(p.svg_imgs) < 2: errs.append(f'{name}: colophon codes missing')
        for a in p.svg_imgs:
            if not (a.get('aria-label') or '').strip(): errs.append(f'{name}: svg image without a name')
    return errs


def c14_colophon_and_contact(site, repo, pages):
    """Rule COL-02 and the usual footer: contact by form, licence, version, as-of date on every page."""
    errs = []
    for name in pages:
        t = (site / name).read_text(encoding='utf-8')
        foot = t.split('id="colophon"', 1)[-1]
        for needle in ('contact form', 'Open Government Licence', 'Version ', 'as of ', 'AI assistant'):
            if needle not in foot: errs.append(f'{name}: footer lacks "{needle}"')
    return errs


def c15_no_placeholders(site, repo, pages):
    """Rule VER-01: no placeholder or invented filler text is published."""
    bad = re.compile(r'lorem ipsum|\bTODO\b|\bTBD\b|placeholder for', re.I)
    return [f'{f.name}: placeholder text' for f in text_files(site) if bad.search(f.read_text(encoding='utf-8'))]


def visible_text(path):
    t = path.read_text(encoding='utf-8')
    t = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', t)


def c16_search_engines(site, repo, pages):
    """Rule: every indexable page is optimised for search engines (owner request, version 1.1)."""
    errs, titles = [], {}
    for name, p in pages.items():
        if name == '404.html':
            if 'noindex' not in (p.metas.get('robots') or ''): errs.append('404.html: not marked noindex')
            continue
        desc = p.metas.get('description') or ''
        if not 50 <= len(desc) <= 160: errs.append(f'{name}: description is {len(desc)} characters (want 50 to 160)')
        rels = {(a.get('rel') or '').lower(): a.get('href') for t, a in p.tags if t == 'link'}
        if not rels.get('canonical', '').startswith('https://'): errs.append(f'{name}: no absolute canonical link')
        if 'icon' not in rels: errs.append(f'{name}: no favicon')
        props = {a.get('property'): a.get('content') for t, a in p.tags if t == 'meta' and a.get('property')}
        for k in ('og:title', 'og:description', 'og:image', 'og:url'):
            if not props.get(k): errs.append(f'{name}: missing {k}')
        if p.title in titles: errs.append(f'{name}: title duplicates {titles[p.title]}')
        titles[p.title] = name
    robots = site / 'robots.txt'
    if not robots.exists() or 'Sitemap:' not in robots.read_text(): errs.append('robots.txt missing or has no sitemap line')
    sm = (site / 'sitemap.xml').read_text() if (site / 'sitemap.xml').exists() else ''
    for name in pages:
        if name not in ('404.html', 'index.html') and name not in sm: errs.append(f'sitemap.xml: {name} not listed')
    for f in ('favicon.svg', 'favicon-32.png', 'apple-touch-icon.png', 'og-image.png'):
        if not (site / 'assets' / f).exists(): errs.append(f'assets/{f} missing')
    # D-070: the tools in sub-folders (explorer, compass) are pages too and need a favicon that resolves
    for sub in sorted(site.glob('*/index.html')):
        rel = sub.relative_to(site).as_posix()
        hrefs = re.findall(r'<link[^>]*rel="icon"[^>]*href="([^"]+)"', sub.read_text(encoding='utf-8'))
        if not hrefs: errs.append(f'{rel}: no favicon')
        for h in hrefs:
            if not h.startswith('data:') and not (sub.parent / h).resolve().exists(): errs.append(f'{rel}: favicon {h} does not resolve')
    return errs


PERSONAL = re.compile(r'eman' r'uel|sil' r'va|cyberdudeuk|data management team|data management lead', re.I)


def c17_no_personal_details(site, repo, pages):
    """Owner request (version 1.1): no details about the author or their team in what readers see; contact form only."""
    errs = []
    for name in pages:
        for m in PERSONAL.finditer(visible_text(site / name)):
            errs.append(f'{name}: visible text names "{m.group(0)}"')
    for f in (repo / 'README.md', repo / 'LICENSE', repo / 'content' / 'playbooks.yaml', repo / 'CITATION.cff'):
        if f.exists():
            for m in re.finditer(r'eman' r'uel|sil' r'va', f.read_text(encoding='utf-8'), re.I):
                errs.append(f'{f.name}: names "{m.group(0)}"')
    # D-050: the Office of the Chief Data Officer was restructured and renamed the Government Data Directorate, and the
    # owner's team is never named. Check what readers see and every source file a reader of the repository sees.
    retired = re.compile(r'office of the chief data officer|\bOCDO\b|data management team', re.I)
    for name in pages:
        for m in retired.finditer(visible_text(site / name)):
            errs.append(f'{name}: visible text says "{m.group(0)}" (D-050)')
    srcs = [repo / 'README.md', repo / 'CHANGELOG.md'] + sorted((repo / 'content').glob('*.yaml')) + sorted((repo / 'docs').glob('*.md')) + sorted((repo / 'compass').glob('*.yaml'))
    for f in srcs:
        if f.exists():
            for m in retired.finditer(f.read_text(encoding='utf-8')):
                errs.append(f'{f.relative_to(repo)}: says "{m.group(0)}" (D-050)')
    return sorted(set(errs))


AVOID = re.compile(r'\b(click here|simply|easily|e\.g\.|i\.e\.|etc\.|utilise|leverage|going forward)\b', re.I)


def c18_plain_english(site, repo, pages):
    """Rule: GOV.UK content style; no words the style guide asks writers to avoid in visible text."""
    errs = []
    for name in pages:
        for m in AVOID.finditer(visible_text(site / name)):
            errs.append(f'{name}: avoid "{m.group(0)}"')
    return sorted(set(errs))


def c19_citations(site, repo, pages):
    """Owner request (version 1.2): every source and rulebook entry is cited in full, with its address, on the notices page."""
    import yaml
    d = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    fw = repo / 'content' / 'frameworks.yaml'
    if fw.exists():
        d['rulebook'] = d.get('rulebook', []) + yaml.safe_load(fw.read_text(encoding='utf-8')).get('rulebook_more', [])
    t = (site / 'notices.html').read_text(encoding='utf-8') if (site / 'notices.html').exists() else ''
    errs = [] if t else ['notices.html missing']
    for x in d['sources'] + d.get('rulebook', []):
        m = re.search(r'<li id="cite-' + re.escape(x['id']) + r'">(.*?)</li>', t, re.S)
        if not m: errs.append(f'{x["id"]}: no citation')
        elif x['url'].replace('&', '&amp;') not in m.group(1): errs.append(f'{x["id"]}: citation does not link the source address')
        elif 'Accessed:' not in m.group(1): errs.append(f'{x["id"]}: citation has no accessed date')
    if 'Open Government Licence v3.0' not in t or 'Contains public sector information' not in t: errs.append('notices.html: OGL attribution statement missing')
    return errs


def c20_page_governance(site, repo, pages):
    """Rule (G3): every page shows its owner role, dates and a feedback route; security.txt is published and in date."""
    import datetime as dt
    errs = []
    for name in pages:
        if name == '404.html':
            continue
        t = (site / name).read_text(encoding='utf-8')
        if 'class="page-meta"' not in t or 'Next review' not in t: errs.append(f'{name}: no page owner and review line')
        if 'template=feedback.yml' not in t: errs.append(f'{name}: no page feedback link')
        if 'href="accessibility.html"' not in t: errs.append(f'{name}: no link to the accessibility statement')
    st = site / '.well-known' / 'security.txt'
    if not st.exists():
        errs.append('security.txt missing')
    else:
        txt = st.read_text()
        m = re.search(r'^Expires: (\S+)', txt, re.M)
        if not m or not txt.startswith('Contact: https://'): errs.append('security.txt lacks Contact or Expires')
        elif dt.datetime.fromisoformat(m.group(1).replace('Z', '+00:00')).date() <= dt.date.today(): errs.append('security.txt has expired')
    return errs


# Short, distinctive fragments of the Data Maturity Assessment level descriptions. That framework is CC BY-NC-SA 4.0,
# which this portal's OGL content licence cannot carry, so its descriptions must be linked, never copied (version 1.4).
DMA_FRAGMENTS = ['only to a single specialist person or team', 'Discourages sharing data internally', 'Seen as an exemplar',
                 'Insular approach and siloed working', 'Futureproofing and prediction of future needs']


def c21_no_restricted_licence_text(site, repo, pages):
    """Rule (version 1.4): text published under a licence the portal cannot carry (Data Maturity Assessment, CC BY-NC-SA) is linked, not copied."""
    errs = []
    for f in sorted(site.rglob('*')):
        if f.is_file() and f.suffix in ('.html', '.js', '.json', '.csv', '.ttl', '.jsonld', '.yaml'):
            t = f.read_text(encoding='utf-8', errors='ignore').lower()
            errs += [f'{f.relative_to(site)}: contains framework text "{x}"' for x in DMA_FRAGMENTS if x.lower() in t]
    return errs


def c22_signposts_verified(site, repo, pages):
    """Rule (version 1.4): every deep link into GOV.UK guidance points to a section recorded as verified, and every capability shows its flag."""
    import json as _json
    import yaml
    errs = []
    af = repo / 'content' / 'source-anchors.json'
    if not af.exists():
        return ['content/source-anchors.json missing']
    anchors = _json.loads(af.read_text())['anchors']
    d = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    fw = repo / 'content' / 'frameworks.yaml'
    rb = yaml.safe_load(fw.read_text(encoding='utf-8')).get('rulebook_more', []) if fw.exists() else []
    url_to_id = {x['url']: x['id'] for x in d['sources'] + d.get('rulebook', []) + rb}
    # Version 1.17.0: the policy page now deep-links GOV.UK sections from its cross-reference register
    for name in ('capability-model.html', 'change.html', 'professions.html', 'dam.html'):
        if not (site / name).exists():
            errs.append(f'{name} missing'); continue
        t = (site / name).read_text(encoding='utf-8')
        for href in set(re.findall(r'href="(https://www\.gov\.uk/[^"#]+)#([^"]+)"', t)):
            doc = url_to_id.get(href[0].replace('&amp;', '&'))
            if doc in anchors and href[1] not in anchors[doc]:
                errs.append(f'{name}: {doc} has no verified section #{href[1]}')
        if name == 'capability-model.html':
            cards = re.findall(r'<li class="cr-card" id="(CR-\d+)"(.*?)</li>\s*(?=<li class="cr-card"|</ul>)', t, re.S)
            if not cards: errs.append('capability-model.html: no capability cards')
            for cid, body in cards:
                # D-016: signpost badges also use the flag style, so look only in the card heading
                head = body.split('\n<p>', 1)[0]
                if 'class="flag-badge' not in head: errs.append(f'{cid}: no explicit, implicit or inferred flag in the heading')
    return errs


def c23_repository_metadata(site, repo, pages):
    """Rule (D-017): CITATION.cff is complete and names the same version as the portal, so the repository's citation is never blank."""
    import yaml
    errs = []
    f = repo / 'CITATION.cff'
    if not f.exists():
        return ['CITATION.cff missing']
    try:
        c = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as e:
        return [f'CITATION.cff does not parse: {str(e).splitlines()[0]}']
    for k in ('cff-version', 'title', 'authors', 'version', 'license', 'repository-code', 'url'):
        if not c.get(k): errs.append(f'CITATION.cff has no {k}')
    meta = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))['meta']
    if c.get('version') and str(c['version']) != str(meta['version']): errs.append(f'CITATION.cff version {c["version"]} differs from portal version {meta["version"]}')
    return errs


# ADR 0005: the only actions not owned by the repository owner, each pinned to a commit checked against its release tag
# with git ls-remote on 5 November 2026. Update a commit only after checking the new one the same way.
REVIEWED_ACTIONS = {
    'actions/dependency-review-action': 'bbc44d14a204704ccc493733616cd1e93a0321ec',   # v5.0.1, the commit tag v5.0.1 resolves to (checked 27 November 2026)
    'actions/checkout': '3d3c42e5aac5ba805825da76410c181273ba90b1',                   # v7.0.1
    'actions/upload-artifact': 'cf430e030ddbb5b0abf93d22962f4752f3646cd9',            # v7.0.2
    'github/codeql-action/upload-sarif': '915412ff23e8b7659517e607487dbeae018f2934',  # v4.39.5, the commit tag v4.39.5 resolves to (checked 4 December 2026)
    'ossf/scorecard-action': '23f22cd43608bae7a1f1fa2603d7314dee9538a5',              # v2.6.0, the commit tag v2.6.0 resolves to (checked 27 November 2026)
}


def c24_actions_pinned(site, repo, pages):
    """Rule (supply chain, D-018, ADR 0005): workflows use only the owner's actions or the reviewed actions, each pinned to a full commit SHA."""
    import yaml
    errs = []
    wf = repo / '.github' / 'workflows'
    if not wf.exists():
        return ['.github/workflows missing']
    owner = str(yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))['meta']['repo']).split('/')[0].lower()
    for f in sorted(wf.glob('*.yml')):
        for n, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
            m = re.search(r'^\s*-?\s*uses:\s*([^\s#]+)', line)
            if not m or m.group(1).startswith('./'):
                continue
            ref = m.group(1)
            name, _, sha = ref.partition('@')
            if ref.split('/')[0].lower() != owner:
                if name not in REVIEWED_ACTIONS:
                    errs.append(f'{f.name}:{n}: {ref} is not owned by {owner} and is not a reviewed action (ADR 0005); the repository policy will refuse to start the run')
                elif sha != REVIEWED_ACTIONS[name]:
                    errs.append(f'{f.name}:{n}: {name} is pinned to {sha or "a tag"}, not the reviewed commit {REVIEWED_ACTIONS[name]}; check the new commit against its release tag, then update REVIEWED_ACTIONS')
            elif not re.search(r'@[0-9a-f]{40}$', ref):
                errs.append(f'{f.name}:{n}: {ref} is not pinned to a commit SHA')
    return errs


EXPECTED_WORKFLOWS = {'pages.yml', 'codeql.yml', 'release.yml', 'dependency-review.yml', 'artefacts.yml', 'scorecard.yml',  # last two: ADR 0005
                      'digest.yml', 'triage.yml', 'labels.yml'}  # estate contract, declared in ops/automation.yaml


def c25_workflow_inventory(site, repo, pages):
    """Rule (D-020, ADR 0005): only the reviewed workflows exist, and none publishes the raw repository instead of the built site."""
    wf = repo / '.github' / 'workflows'
    found = {f.name for f in wf.glob('*.y*ml')} if wf.exists() else set()
    errs = [f'unexpected workflow {n}: review it, then add it to EXPECTED_WORKFLOWS with the defect or decision that justifies it' for n in sorted(found - EXPECTED_WORKFLOWS)]
    errs += [f'expected workflow {n} is missing' for n in sorted(EXPECTED_WORKFLOWS - found)]
    for f in sorted(wf.glob('*.y*ml')) if wf.exists() else []:
        t = f.read_text(encoding='utf-8')
        if re.search(r'jekyll|source:\s*\./?\s*$', t, re.I | re.M):
            errs.append(f'{f.name}: builds or publishes the repository root, not the generated site/ folder')
    # D-036: the browser install depends on an outside package mirror, so it must retry and fall back rather than fail at once
    pg = wf / 'pages.yml'
    if pg.exists():
        t = pg.read_text(encoding='utf-8')
        if 'playwright install --with-deps' in t:
            if not ('for attempt in' in t and re.search(r'^\s+timeout \d+ python -m playwright install chromium\s*$', t, re.M)):
                errs.append('pages.yml: the browser install has no retry and fallback (D-036)')
            if re.search(r'^(?!.*timeout \d+ ).*python -m playwright install', t, re.M):
                errs.append('pages.yml: a browser install attempt has no time limit, so a hung mirror can stall the build for hours (D-036)')
    return errs


# D-021: GitHub's generic noreply address under the username "noreply" belongs to an unrelated account, so commits made
# with it were credited to that account. Only these identities may author or commit. Addresses are assembled at run
# time so that no address appears in the repository as text (C-04).
_AT, _GH = chr(64), 'users.noreply.github.com'
ALLOWED_COMMIT_EMAILS = {f'68606121+cyberdudeuk{_AT}{_GH}', f'noreply{_AT}github.com', f'noreply{_AT}anthropic.com',
                         f'49699333+dependabot[bot]{_AT}{_GH}', f'41898282+github-actions[bot]{_AT}{_GH}'}


def c26_commit_identity(site, repo, pages):
    """Rule (D-021): the latest commit is authored and committed by an identity GitHub links to the owner, a GitHub bot or the named assistant, never to an unrelated account."""
    import subprocess
    if not (repo / '.git').exists():
        return []
    r = subprocess.run(['git', '-C', str(repo), 'log', '-1', '--format=%ae%n%ce'], capture_output=True, text=True)
    if r.returncode != 0:
        return []
    return [f'latest commit uses {e}, which GitHub may credit to an unrelated account' for e in r.stdout.split() if e not in ALLOWED_COMMIT_EMAILS]


def c27_registers_in_repository(site, repo, pages):
    """Rule (version 1.5): the defect register and challenge review live in the repository, list every recorded item, and are not published on the portal."""
    import yaml
    d = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    errs = []
    reg = repo / 'docs' / 'defect-register.md'
    t = reg.read_text(encoding='utf-8') if reg.exists() else ''
    if not t:
        errs.append('docs/defect-register.md missing; run tools/build.py')
    want = {x['id'] for x in d['defects']}
    have = set(re.findall(r'^\| (D-\d{3}) \|', t, re.M))
    errs += [f'docs/defect-register.md: {i} missing; run tools/build.py' for i in sorted(want - have)]
    errs += [f'docs/defect-register.md: {i} is not in the content file' for i in sorted(have - want)]
    cr = repo / 'docs' / 'challenge-review.md'
    if not cr.exists() or cr.read_text(encoding='utf-8').count('\n| ') - 1 < len(d['adversarial']):
        errs.append('docs/challenge-review.md missing or out of date; run tools/build.py')
    for name in pages:
        h = (site / name).read_text(encoding='utf-8')
        if any(f'id="{x}"' in h for x in ('defects', 'adversarial', 'checkpoint', 'standards')):
            errs.append(f'{name}: publishes the defect register or challenge review, which belong in the repository')
    return errs


def c28_open_data_catalogue(site, repo, pages):
    """Rule (version 1.5.1): every published data file is described in a DCAT catalogue (JSON-LD and Turtle) with licence, publisher, contact point and date; every page links to it; the Open data page carries schema.org Dataset markup."""
    import json as _json
    errs = []
    data = site / 'data'
    try:
        cat = _json.loads((data / 'catalogue.jsonld').read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        return [f'data/catalogue.jsonld missing or invalid: {e}']
    if cat.get('@type') != 'dcat:Catalog':
        errs.append('catalogue.jsonld is not a dcat:Catalog')
    urls = set()
    for ds in cat.get('dcat:dataset', []):
        for k in ('dcterms:title', 'dcterms:description', 'dcterms:license', 'dcterms:publisher', 'dcat:contactPoint', 'dcterms:modified', 'dcterms:identifier'):
            if not ds.get(k): errs.append(f'{ds.get("@id")}: no {k}')
        if not ds.get('dcat:distribution'): errs.append(f'{ds.get("@id")}: no distributions')
        for dist in ds.get('dcat:distribution', []):
            u = dist.get('dcat:downloadURL', {}).get('@id', '')
            urls.add(u.split('/data/', 1)[-1])
            if not dist.get('dcat:mediaType'): errs.append(f'{u}: no media type')
    published = {str(f.relative_to(data)) for f in data.rglob('*') if f.is_file() and f.name not in ('catalogue.jsonld', 'catalogue.ttl')}
    errs += [f'data/{f} is published but not in the catalogue' for f in sorted(published - urls)]
    errs += [f'catalogue lists data/{f}, which does not exist' for f in sorted(urls - published)]
    ttl = data / 'catalogue.ttl'
    if not ttl.exists() or ttl.read_text(encoding='utf-8').count('a dcat:Dataset') != len(cat.get('dcat:dataset', [])):
        errs.append('catalogue.ttl missing or out of step with catalogue.jsonld')
    for name in pages:
        if 'href="data/catalogue.jsonld"' not in (site / name).read_text(encoding='utf-8'):
            errs.append(f'{name}: no link to the open data catalogue in its header')
    dp = site / 'data.html'
    if dp.exists():
        linked = set(re.findall(r'href="data/([^"#]+)"', dp.read_text(encoding='utf-8')))
        errs += [f'data.html: no download link for data/{f} (D-030)' for f in sorted(urls - linked) if f]
    if not dp.exists() or '"@type":"Dataset"' not in dp.read_text(encoding='utf-8').replace('": "', '":"'):
        errs.append('data.html: no schema.org Dataset markup')
    return errs


def c29_limitations_referenced(site, repo, pages):
    """Rule (version 1.5.1): every open-register item a reader can see mentioned on the portal is explained under known limitations."""
    errs = []
    about = (site / 'about.html').read_text(encoding='utf-8') if (site / 'about.html').exists() else ''
    for name in pages:
        text = re.sub(r'<[^>]+>', ' ', (site / name).read_text(encoding='utf-8'))
        for ref in sorted(set(re.findall(r'\bOR-\d\d\b', text))):
            if f'<tr id="{ref}">' not in about:
                errs.append(f'{name}: mentions {ref}, which is not explained under known limitations')
    return errs


def c30_testing_pack(site, repo, pages):
    """Rule (version 1.5.1): the testing page offers each task with a start link and a pre-filled feedback form, and the form exists."""
    errs = []
    form = repo / '.github' / 'ISSUE_TEMPLATE' / 'testing.yml'
    if not form.exists():
        errs.append('.github/ISSUE_TEMPLATE/testing.yml missing')
    elif 'id: task' not in form.read_text(encoding='utf-8') or 'id: ease' not in form.read_text(encoding='utf-8'):
        errs.append('testing.yml does not ask for the task and how easy it was')
    t = (site / 'test.html').read_text(encoding='utf-8') if (site / 'test.html').exists() else ''
    tasks = re.findall(r'<li class="cr-card test-task" id="(T-\d+)"(.*?)</li>\s*(?=<li class="cr-card test-task"|</ul>)', t, re.S)
    if not tasks:
        errs.append('test.html: no tasks')
    for tid, body in tasks:
        if 'template=testing.yml' not in body or f'task={tid}' not in body:
            errs.append(f'{tid}: no pre-filled feedback link')
        if 'Start this task' not in body:
            errs.append(f'{tid}: no start link')
    for name in pages:
        if name != '404.html' and 'href="test.html"' not in (site / name).read_text(encoding='utf-8'):
            errs.append(f'{name}: no link to the testing page')
    return errs


def _sel_present(sel, html, page):
    """Match the simple selectors tours use (#id, .class, [attr] and [attr=value]) against a built page."""
    if sel.startswith('#'):
        return sel[1:] in page.ids
    if sel.startswith('.'):
        return re.search(r'class="[^"]*\b' + re.escape(sel[1:]) + r'\b', html) is not None
    m = re.fullmatch(r'\[([\w-]+)(?:=([\w-]+))?\]', sel)
    if m:
        return re.search(r'\s' + re.escape(m.group(1)) + (r'="' + re.escape(m.group(2)) + '"' if m.group(2) else r'[\s=>]'), html) is not None
    return False


def c31_navigation_aids(site, repo, pages):
    """Rule (version 1.8): every page can be shared, the site map lists every page, llms.txt lists every page, and every tour step points at something on its page."""
    errs = []
    sm = (site / 'site-map.html').read_text(encoding='utf-8') if (site / 'site-map.html').exists() else ''
    m = re.search(r'<ul class="map-tree">.*?</main>', sm, re.S)
    sm = m.group(0) if m else ''
    if not m and (site / 'site-map.html').exists():
        errs.append('site-map.html: no map of pages')
    llms = (site / 'llms.txt').read_text(encoding='utf-8') if (site / 'llms.txt').exists() else ''
    if not sm:
        errs.append('site-map.html missing')
    if not llms:
        errs.append('llms.txt missing')
    if not (site / 'llms-full.txt').exists():
        errs.append('llms-full.txt missing')
    for name in pages:
        if name == '404.html':
            continue
        html = (site / name).read_text(encoding='utf-8')
        if '<details class="share">' not in html:
            errs.append(f'{name}: no share menu')
        if name != 'site-map.html' and f'href="{name}"' not in sm:
            errs.append(f'{name}: not on the site map')
        stem = '' if name == 'index.html' else name
        if sm and llms and not re.search(r'\]\([^)]*/' + re.escape(stem) + r'\)', llms):
            errs.append(f'{name}: not listed in llms.txt')
        m = re.search(r'<script type="application/json" id="tour-data">(.*?)</script>', html, re.S)
        if m:
            for tour in json.loads(m.group(1)):
                if tour.get('page') and tour['page'] + '.html' != name:
                    continue
                for s in tour['steps']:
                    if not _sel_present(s['sel'], html, pages[name]):
                        errs.append(f'{name}: tour {tour["id"]} step "{s["title"]}" points at {s["sel"]}, which is not on the page')
    return errs


def c32_mcp_server(site, repo, pages):
    """Rule (version 1.8): the reference MCP server starts, lists its tools, answers from the built content with page links, and reports the portal version."""
    import subprocess
    errs = []
    server = repo / 'integrations' / 'mcp' / 'server.py'
    data = site / 'data' / 'playbooks.json'
    if not server.exists():
        return ['integrations/mcp/server.py missing']
    if not data.exists():
        return ['site/data/playbooks.json missing']
    msgs = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'search_portal', 'arguments': {'query': 'owner'}}},
            {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'get_requirement', 'arguments': {'id': 'NO-SUCH'}}}]
    import os
    env = dict(os.environ, DAM_PLAYBOOKS_FILE=str(data))
    env.pop('DAM_PLAYBOOKS_URL', None)
    try:
        out = subprocess.run([sys.executable, '-I', str(server)], input='\n'.join(json.dumps(m) for m in msgs) + '\n', capture_output=True, text=True, timeout=60, env=env)
    except subprocess.TimeoutExpired:
        return ['MCP server did not answer within 60 seconds']
    resp = {}
    for line in out.stdout.splitlines():
        try:
            r = json.loads(line)
            resp[r.get('id')] = r
        except json.JSONDecodeError:
            errs.append(f'MCP server wrote a line that is not JSON: {line[:60]}')
    meta = json.loads(data.read_text(encoding='utf-8')).get('meta', {})
    init = resp.get(1, {}).get('result', {})
    if init.get('serverInfo', {}).get('version') != meta.get('version'):
        errs.append(f'MCP server version {init.get("serverInfo", {}).get("version")} does not match portal version {meta.get("version")}')
    names = {x['name'] for x in resp.get(2, {}).get('result', {}).get('tools', [])}
    reuse = (site / 'reuse.html').read_text(encoding='utf-8') if (site / 'reuse.html').exists() else ''
    for n in names:
        if f'<code>{n}</code>' not in reuse:
            errs.append(f'MCP tool {n} is not described on the reuse page')
    if len(names) < 5:
        errs.append(f'MCP server lists {len(names)} tools, expected at least 5')
    hits = resp.get(3, {}).get('result', {}).get('structuredContent', {}).get('matches', [])
    if not hits or not all(h.get('url', '').startswith(meta.get('site_url', 'https://')) for h in hits):
        errs.append('MCP search returned no matches, or matches without a page link')
    if not resp.get(4, {}).get('result', {}).get('isError'):
        errs.append('MCP server did not report an unknown identifier as an error')
    if 0 in resp or None in resp and 1 not in resp:
        errs.append('MCP server answered a notification')
    return errs


def c33_tooling_and_feedback(site, repo, pages):
    """Rule (version 1.8): the tools page shows every kind of tool, pairing and RFI question, the CSV matches, and the private feedback route appears where promised only when set."""
    errs = []
    sys.path.insert(0, str(repo / 'tools'))
    try:
        import importlib
        b = importlib.import_module('build')
        d = b.load(repo / 'content' / 'playbooks.yaml')
    except Exception as e:
        return [f'content does not load: {e}']
    finally:
        sys.path.pop(0)
    T = d.get('tooling')
    t = (site / 'tooling.html').read_text(encoding='utf-8') if (site / 'tooling.html').exists() else ''
    if T:
        if not t:
            errs.append('tooling.html missing')
        for c in T['categories']:
            if f'id="{c["id"]}"' not in t:
                errs.append(f'tooling.html: category {c["id"]} missing')
        for x in T['pairs']:
            if b.E(x['between']) not in t:
                errs.append(f'tooling.html: pairing "{x["between"]}" missing')
        qn = sum(len(g['items']) for g in T['questions'])
        shown = len(re.findall(r'<li id="RFI-\d\d">', t))
        if shown != qn:
            errs.append(f'tooling.html shows {shown} RFI questions, content has {qn}')
        f = site / 'data' / 'interoperability-questions.csv'
        rows = list(csv.reader(f.open(encoding='utf-8'))) if f.exists() else []
        if len(rows) - 1 != qn:
            errs.append(f'interoperability-questions.csv has {max(len(rows) - 1, 0)} questions, content has {qn}')
    url = (d.get('ms_form') or {}).get('url') or ''
    for name in ('contact.html', 'test.html'):
        html = (site / name).read_text(encoding='utf-8') if (site / name).exists() else ''
        has = 'id="private-feedback"' in html
        if url and not has:
            errs.append(f'{name}: private feedback form is set but not shown')
        if not url and has:
            errs.append(f'{name}: private feedback block shown with no form address')
        if url and has and b.E(url) not in html:
            errs.append(f'{name}: private feedback block does not link to the form')
    if url and not re.match(r'https://forms\.(office\.com|cloud\.microsoft)/', url):
        errs.append('ms_form.url must be an https Microsoft Forms address')
    errs += _private_form_wiring(site, d, url, pages)
    return errs


def _private_form_wiring(site, d, url, pages):
    """Rule (version 1.10.2): every page opens the private form with that page filled in, every test task opens it
    as task feedback with the task filled in, and pre-fill identifiers are well formed. Exists because, before
    8 November 2026, the form opened blank from everywhere, so a response could not be traced to a page or task,
    and Microsoft Forms silently ignores a pre-fill whose question id or choice text is wrong."""
    import html as _h
    import urllib.parse as _u
    errs = []
    if not url:
        return errs
    P = (d.get('ms_form') or {}).get('prefill') or {}
    for k in ('where', 'topic'):
        if not re.fullmatch(r'r[0-9a-f]{32}', P.get(k) or ''):
            errs.append(f'ms_form.prefill.{k} is not a Microsoft Forms question id')
    if 'task' not in (P.get('topics') or {}):
        errs.append('ms_form.prefill.topics has no task choice')

    def links(html):
        out = []
        for a in re.findall(r'<a [^>]*href="([^"]+)"[^>]*data-ms-form', html):
            a = _h.unescape(a)
            if not a.startswith(url):
                out.append(('BAD', a))
                continue
            out.append(('OK', dict(_u.parse_qsl(_u.urlparse(a).query))))
        return out
    for name in pages:
        if name == '404.html':
            continue
        html = (site / name).read_text(encoding='utf-8')
        found = links(html)
        if any(s == 'BAD' for s, _ in found):
            errs.append(f'{name}: a private form link goes somewhere other than the form')
        wheres = [q.get(P.get('where'), '') for s, q in found if s == 'OK']
        if not any(w.endswith(f'({name})') for w in wheres):
            errs.append(f'{name}: no private form link with this page filled in')
    t = (site / 'test.html').read_text(encoding='utf-8') if (site / 'test.html').exists() else ''
    topic = json.dumps((P.get('topics') or {}).get('task', ''), ensure_ascii=False)
    for tid, body in re.findall(r'<li class="cr-card test-task" id="(T-\d+)"(.*?)</li>\s*(?=<li class="cr-card test-task"|</ul>)', t, re.S):
        qs = [q for s, q in links(body) if s == 'OK']
        if not any(q.get(P.get('topic')) == topic and q.get(P.get('where'), '').startswith(tid + ': ') for q in qs):
            errs.append(f'{tid}: no private form link with the task filled in as task feedback')
    about = (site / 'about.html').read_text(encoding='utf-8') if (site / 'about.html').exists() else ''
    if (d.get('ms_form') or {}).get('privacy') and 'id="privacy-feedback-form"' not in about:
        errs.append('about.html: the private form privacy wording is missing')
    return errs


def c34_sister_portals(site, repo, pages):
    """Rule (version 1.8.1): signposts to sister portals go only to those portals, name the portal and its status every time, sit outside this portal's own journeys, and the cross-reference manifest points only at anchors that exist."""
    import yaml
    errs = []
    fw = yaml.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))
    R = fw.get('related') or {}
    P = {p['id']: p for p in R.get('portals', [])}
    for key, items in (R.get('placements') or {}).items():
        name = f'{key}.html'
        html = (site / name).read_text(encoding='utf-8') if (site / name).exists() else ''
        m = re.search(r'<aside class="related" id="related-' + re.escape(key) + r'".*?</aside>', html, re.S)
        if not m:
            errs.append(f'{name}: related signposts missing'); continue
        box = m.group(0)
        at = html.find(box)
        start = html.rfind('role="tabpanel"', 0, at)
        if start > -1:
            seg = html[start:at]
            if seg.count('<section') + 1 > seg.count('</section>'):
                errs.append(f'{name}: related signposts sit inside a tab, inside this portal\'s own journey')
        links = re.findall(r'<li><a href="([^"]+)"', box)
        if len(links) != len(items):
            errs.append(f'{name}: {len(links)} related links shown, content has {len(items)}')
        for href in links:
            if not any(href.startswith(p['url']) for p in P.values()):
                errs.append(f'{name}: related link {href} does not go to a sister portal')
        for p in {it['portal'] for it in items}:
            if P[p]['name'] not in box or P[p]['status'] not in box:
                errs.append(f'{name}: related links do not name {p} and its status')
    xf = site / 'data' / 'xref.json'
    if not xf.exists():
        return errs + ['data/xref.json missing']
    man = json.loads(xf.read_text(encoding='utf-8'))
    base = man.get('url', '')
    for group, rows in man.get('keys', {}).items():
        if not rows:
            errs.append(f'xref.json: {group} is empty')
        for r in rows:
            u = r.get('url', '')
            if not u.startswith(base):
                errs.append(f'xref.json: {group} {u} is not on this portal'); continue
            page, _, frag = u[len(base):].partition('#')
            if not (site / page).exists():
                errs.append(f'xref.json: {group} points at missing page {page}'); continue
            if frag and frag not in pages.get(page, parse(site / page)).ids:
                errs.append(f'xref.json: {group} points at missing anchor {page}#{frag}')
    return errs


def c35_estate_compass(site, repo, pages):
    """Rule (version 1.8.2): the estate compass is self-contained and cannot call the network, links only to the four portals, every link into this portal lands on a page and anchor that exist, every situation has a route across at least two portals, and it carries the usual footer."""
    import yaml
    errs = []
    f = site / 'compass' / 'index.html'
    if not f.exists():
        return ['compass/index.html missing']
    html = f.read_text(encoding='utf-8')
    c = yaml.safe_load((repo / 'compass' / 'compass.yaml').read_text(encoding='utf-8'))
    bases = {p['id']: p['url'] for p in c['portals']}
    csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"', html)
    if not csp or "default-src 'none'" not in csp.group(1) or 'connect-src' in csp.group(1):
        errs.append('compass: Content Security Policy must forbid network requests')
    for need, what in (('<html lang="en-GB">', 'language'), ('class="skip"', 'skip link'), ('<h1>', 'heading'), ('id="sc-sum"', 'self-check'),
                       ('aria-label="Barcode of build identifier', 'barcode colophon'), ('aria-label="QR code linking to', 'QR colophon'), ('contact form', 'contact form')):
        if need not in html:
            errs.append(f'compass: no {what}')
    # CodeQL js/xss-through-dom on PR 11: values read from the page must be matched to the data, never stored or rendered as they are
    for bad, why in ((r'=\s*e\.target\.value\b', 'stores a form value as it is'), (r'=\s*b\.dataset\.route\b', 'stores a data attribute as it is'),
                     (r"x\.id===\$\('#area'\)\.value", 'looks up the area by the text of the select')):
        if re.search(bad, html):
            errs.append(f'compass: script {why}; match it to the compass data first')
    if '"\'":\'&#39;\'' not in html:
        errs.append('compass: the escape function does not escape apostrophes')
    m = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    if not m:
        return errs + ['compass: no data']
    d = json.loads(m.group(1).replace('<\\/', '</'))
    urls = re.findall(r'href="(https?://[^"]+)"', html)
    for r in d['routes'].values():
        if len({s['p'] for s in r['steps']}) < 2:
            errs.append(f'compass: route {r["title"]} stays in one portal')
        urls += [bases[s['p']] + s['path'] for s in r['steps'] if s['path'] != 'role']
    urls += [bases['dam'] + o['dam'] for o in d['questions'][1]['options']]
    urls += [u for a in d['areas'] for k in ('dam', 'dq', 'cat', 'ap') for _, u in a.get(k, [])]
    urls += [bases[p['id']] + p['start']['path'] for p in d['portals']]
    # version 1.2 (compass): the DAMA wheel drill-down. Every activity, capability and requirement link resolves, every capability sits on
    # the wheel, every activity belongs to a capability, and the drill-down, lineage, traceability table and pathway are on the page.
    # D-038: writing the address while the page loads makes the browser scroll to and focus a tab panel on arrival
    if "document.readyState==='loading'" not in html:
        errs.append('compass: the address can be written while the page is loading (D-038)')
    rose_links = re.findall(r'<a href="([^"]+)" class="rose-link"', html)
    if sorted(rose_links) != sorted(bases.values()):
        errs.append('compass: the compass rose must label and link each of the four portals at its bearing')
    w = d.get('wheel')
    if not w:
        errs.append('compass: no DAMA wheel data')
    else:
        for need in ('id="wheel"', 'id="drill"', 'id="graph"', 'id="mx"', 'id="pathway"', 'id="crumbs"'):
            if need not in html:
                errs.append(f'compass: DAMA wheel part {need} missing')
        area_ids = {a['id'] for a in w['areas']}
        for cid, cap in w['caps'].items():
            if not cap['areas'] or not set(cap['areas']) <= area_ids:
                errs.append(f'compass: capability {cid} is not on the DAMA wheel')
            urls += [cap['url'], cap['page']]
        acts = {x['id'] for x in w['acts']}
        for x in w['acts']:
            if not x['steps'] or not x['caps'] or any(c not in w['caps'] for c in x['caps']):
                errs.append(f'compass: activity {x["id"]} has no steps or an unknown capability')
            if not x['url'].startswith(bases['dam']):
                errs.append(f'compass: activity {x["id"]} is not located in the DAM playbooks')
            urls += [x['url']] + [u for _, u in x.get('reqs', [])]
        for cid, cap in w['caps'].items():
            if any(a not in acts for a in cap['acts']):
                errs.append(f'compass: capability {cid} lists an unknown activity')
        urls += [a['wheel'] for a in w['areas']] + [u for a in w['areas'] for k in ('dq', 'cat', 'ap') for _, u in a[k]]
    # compass 2.0: a menu drawer that flags what is new or changed, sub-tabs instead of long pages, and no history of an earlier name
    # the page menu is a retractable drawer behind a labelled switch outside the masthead, holding in-page navigation only;
    # release notes live in Help, and the drawer only flags which sections and items changed in the latest release
    for need in ('id="drawer"', 'id="dnav"', 'class="subtabs"', 'id="drawer-toggle"', 'role="switch"', 'id="relnotes"'):
        if need not in html:
            errs.append(f'compass: menu, release notes or sub-tab part {need} missing')
    hdr = html[html.find('<header'):html.find('</header>')]
    if 'drawer-toggle' in hdr:
        errs.append('compass: the drawer switch must sit outside the masthead')
    drw = html[html.find('id="drawer"'):html.find('</nav>', html.find('id="drawer"'))]
    if 'relnotes' in drw or 'Release notes' in drw or 'ab-what' in drw:
        errs.append('compass: the drawer holds in-page navigation only, not release notes or about text')
    # container tags balance (review, 13 November 2026: a stray </section> was left after the directory sub-panels)
    from html.parser import HTMLParser

    class _Bal(HTMLParser):
        def __init__(self):
            super().__init__(); self.st, self.bad = [], []

        def handle_starttag(self, t, a):
            if t in ('section', 'div', 'nav', 'main', 'details'):
                self.st.append(t)

        def handle_endtag(self, t):
            if t in ('section', 'div', 'nav', 'main', 'details'):
                if self.st and self.st[-1] == t:
                    self.st.pop()
                else:
                    self.bad.append(f'</{t}> at line {self.getpos()[0]}')
    _b = _Bal(); _b.feed(html.split('<script')[0])
    if _b.bad or _b.st:
        errs.append(f'compass: unbalanced containers: {", ".join(_b.bad[:3] + [f"<{x}> never closed" for x in _b.st[:3]])}')
    # every tooltip key names an element that exists (review, 13 November 2026: four sub-tab tooltips pointed at ids that did not exist)
    mt = re.search(r'const TT=\{(.*?)\};', html, re.S)
    for k in re.findall(r"'?([a-z]+_[a-z-]+)'?:'", mt.group(1) if mt else ''):
        if f'id="{k.replace("_", "-", 1)}"' not in html:
            errs.append(f'compass: tooltip {k} points at an element that does not exist')
    # CodeQL alerts 44 and 45: menu items were built as HTML from text read off the page; they must be built as DOM nodes
    if re.search(r"\$\('#(?:dnav|wn)'\)\.innerHTML|insertAdjacentHTML", html):
        errs.append('compass: the menu is built from page text as HTML; build it with DOM nodes (CodeQL 44, 45)')
    if "a.href='#'+" in html:
        errs.append('compass: a menu link address is built from page text; use the fixed address list (CodeQL 46)')
    rel = d.get('releases') or []
    if not rel or not rel[0].get('changes') or any(x.get('flag') not in ('new', 'updated') for r in rel for x in r['changes']):
        errs.append('compass: release notes must exist and flag each change as new or updated')
    if 'Estate compass' in html or 'name was' in html:
        errs.append('compass: do not explain an earlier name readers never saw')
    # compass 2.1 (issue 28): every page in the pages register is in the directory, so the directory covers the whole of each website
    try:
        import yaml as _y
        _reg = _y.safe_load((repo / 'compass' / 'pages.yaml').read_text(encoding='utf-8'))['pages']
    except FileNotFoundError:
        _reg = []
    _base = {p['id']: p['url'] for p in d.get('portals', [])}
    _durls = {e['url'] for e in d.get('directory', [])}
    # D-051: the daily sync drops a page it finds gone and flags it for a person, so that page may be missing from the directory.
    # Any other missing page is still an error, so a page cannot drop out silently.
    _gone = set((d.get('sync') or {}).get('bad') or [])
    for g in _reg:
        _u = _base.get(g['portal'], '') + g['path']
        if g['portal'] in _base and _u not in _durls and _u not in _gone:
            errs.append(f'compass: {g["portal"]} page {g["path"]} is in the pages register but not in the directory')
    # compass 2.0: the directory and the profession hub. Every entry has a unique id, a secure link, a known kind and known professions;
    # entries placed in one of the four portals link into it; links into this portal land on a page and anchor that exist.
    dr, auds = d.get('directory'), {a['id'] for a in d.get('audiences', [])}
    if not dr or not auds:
        errs.append('compass: no directory or no professions')
    else:
        for need in ('id="dir"', 'id="dq-q"', 'id="aud-grid"', 'id="aud-hub"', 'id="sq"'):
            if need not in html:
                errs.append(f'compass: directory part {need} missing')
        ids = [e['id'] for e in dr]
        if len(ids) != len(set(ids)):
            errs.append('compass: directory entries share an id')
        for e in dr:
            if not e['url'].startswith('https://') or not e['title'].strip():
                errs.append(f'compass: directory entry {e["id"]} has no title or no secure link')
            if any(a not in auds for a in e.get('aud', [])):
                errs.append(f'compass: directory entry {e["id"]} names an unknown profession')
            if e['where'] in bases and not e['url'].startswith(bases[e['where']]):
                errs.append(f'compass: directory entry {e["id"]} says it is in {e["where"]} but links elsewhere')
            if e['where'] == 'dam':
                urls.append(e['url'])
    for o in d['questions'][0]['options']:
        if o['id'] not in d['routes']:
            errs.append(f'compass: situation {o["id"]} has no route')
    for u in sorted(set(urls)):
        if not any(u.startswith(b) for b in bases.values()):
            errs.append(f'compass: link {u} goes outside the four portals'); continue
        if u.startswith(bases['dam']):
            page, _, frag = u[len(bases['dam']):].partition('#')
            page = page or 'index.html'
            if not (site / page).exists():
                errs.append(f'compass: link to missing page {page}'); continue
            if frag and frag not in pages.get(page, parse(site / page)).ids:
                errs.append(f'compass: link to missing anchor {page}#{frag}')
    return errs


def c36_have_your_say(site, repo, pages):
    """Rule (version 1.9): Have your say is reachable from every page; research sign-up is private, never GitHub; every idea link goes to this repository's discussions;
    every backlog item is published with a score that matches the weighted criteria (weights sum to 100, votes only raise demand); Now respects its limit;
    any item placed differently from its score has a decision; an unpublished strategy is labelled unconfirmed; and no address appears anywhere in it."""
    import yaml
    errs = []
    f = site / 'research.html'
    if not f.exists():
        return ['research.html missing']
    html = f.read_text(encoding='utf-8')
    meta = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))['meta']
    R = yaml.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))['research']
    gh = f'https://github.com/{meta["repo"]}'
    for name, p in pages.items():
        if name != '404.html' and 'research.html' not in p.links:
            errs.append(f'{name}: no link to Have your say')
    # sign-up is private
    i = html.find('id="sign-up"')
    j = html.find('<h2', i + 1)
    sec = html[i:j] if i >= 0 else ''
    if not sec:
        errs.append('research: no sign-up section')
    for u in re.findall(r'href="([^"]+)"', sec):
        host = (urllib.parse.urlparse(u).hostname or '').lower()
        if host == 'github.com' or host == 'github.io' or host.endswith('.github.io'):  # whole host (CodeQL #23, #24)
            errs.append(f'research: sign-up links to GitHub ({u}); sign-up must be a private form')
    btn = re.search(r'<a class="btn" href="([^"]+)"[^>]*>.*?Sign up to take part', sec)
    if btn and not btn.group(1).startswith(('https://forms.cloud.microsoft/', 'https://forms.office.com/', 'https://forms.microsoft.com/', 'https://forms.service.gov.uk/')):
        errs.append(f'research: sign-up button goes to {btn.group(1)}, not a private form')
    for u in re.findall(r'href="(https://github\.com/[^"]*discussions[^"]*)"', html):
        if not u.startswith(gh + '/discussions'):
            errs.append(f'research: idea link {u} is not this repository\'s discussions')
    # scores, recomputed independently
    if sum(c['weight'] for c in R['criteria']) != 100:
        errs.append('research: criteria weights do not sum to 100')
    jf = site / 'data' / 'backlog.json'
    if not jf.exists():
        return errs + ['research: data/backlog.json missing']
    J = json.loads(jf.read_text(encoding='utf-8'))
    pub = {x['id']: x for x in J['items']}
    decided = {x['item'] for x in R['decisions']}
    for x in R['backlog']:
        y = pub.get(x['id'])
        if not y:
            errs.append(f'research: {x["id"]} not in backlog.json'); continue
        a = dict(x['assess'])
        band_v = max([b for t, b in R['vote_bands'] if y.get('votes', 0) >= t] or [0])
        a['demand'] = max(a['demand'], band_v)
        s = round(sum(c['weight'] * a[c['id']] / 3 for c in R['criteria']))
        if y['score'] != s:
            errs.append(f'research: {x["id"]} published score {y["score"]} but the criteria give {s}')
        row = re.search(rf'<tr[^>]*>(?:(?!</tr>).)*id="bl-{x["id"]}".*?</tr>', html, re.S)
        cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row.group(0), re.S) if row else []
        if len(cells) < 6 or cells[5].strip() != str(s):
            errs.append(f'research: {x["id"]} missing from the backlog table or shows the wrong score')
        band = next(b for m, b, _ in R['bands'] if s >= m)
        if x['status'] in ('now', 'next', 'later') and band != x['status'] and (x['id'] not in decided or f'id="decision-{x["id"]}"' not in html):
            errs.append(f'research: {x["id"]} placed in {x["status"]} against its score with no published decision')
    m = re.search(r'<section class="rm-col rm-now".*?</section>', html, re.S)
    if not m or m.group(0).count('class="cr-card rm-card"') > R['wip_limit']:
        errs.append(f'research: Now column missing or over its limit of {R["wip_limit"]}')
    for s in R['strategies']:
        if not s['ref']:
            li = re.search(rf'<li id="strategy-{s["id"]}">.*?</li>', html, re.S)
            if not li or 'unconfirmed' not in li.group(0):
                errs.append(f'research: unpublished strategy {s["id"]} not labelled unconfirmed')
    for name in ('research.html', 'data/backlog.json', 'data/backlog.csv'):
        p = site / name
        if p.exists() and EMAIL.search(p.read_text(encoding='utf-8')):
            errs.append(f'{name}: contains an address')
    return errs


def c37_involvement_and_reuse(site, repo, pages):
    """Rule (version 1.10): boards and networks each show purpose, terms of reference status, provenance and a source link; Get involved shows every route,
    template and badge, and every badge exists as valid SVG and PNG; every requirement and capability has an embed page that links back; the releases feed
    lists the current version; the ontology and lineage parse; the offline copy holds every page; every capability has a Check this flag link; every page
    but the accessibility statement and 404 shows its level; and no address appears in any of it."""
    import yaml
    import zipfile
    import xml.etree.ElementTree as ET
    errs = []
    F = yaml.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))
    P = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    version = P['meta']['version']
    for name in pages:
        if name not in ('404.html', 'accessibility.html') and 'class="level-tag' not in (site / name).read_text(encoding='utf-8'):
            errs.append(f'{name}: no level label')
    b = (site / 'bodies.html').read_text(encoding='utf-8') if (site / 'bodies.html').exists() else ''
    if not b:
        errs.append('bodies.html missing')
    for x in F['bodies']['items']:
        i = b.find(f'<li class="cr-card body-card" id="{x["id"]}"')
        if i < 0:
            errs.append(f'bodies: {x["id"]} missing'); continue
        ends = [j for j in (b.find('<li class="cr-card body-card"', i + 1), b.find('</ul><h2', i)) if j > 0]
        c = b[i:min(ends) if ends else len(b)]
        for need, what in (('Purpose:', 'purpose'), ('Terms of reference', 'terms of reference'), ('class="prov', 'provenance'), (f'href="{x["url"]}"', 'source link')):
            if need not in c:
                errs.append(f'bodies: {x["id"]} has no {what}')
    v = (site / 'involve.html').read_text(encoding='utf-8') if (site / 'involve.html').exists() else ''
    if not v:
        errs.append('involve.html missing')
    for r in F['involve']['routes']:
        if f'id="{r["id"]}"' not in v:
            errs.append(f'involve: route {r["id"]} missing')
    for t in F['involve']['toolkit']:
        if f'id="{t["id"]}-text"' not in v:
            errs.append(f'involve: template {t["id"]} missing')
    for bd in F['involve']['badges']:
        if f'id="badge-{bd["id"]}"' not in v:
            errs.append(f'involve: badge {bd["id"]} not described')
        sv, pn = site / 'badges' / f'{bd["id"]}.svg', site / 'badges' / f'{bd["id"]}.png'
        try:
            root = ET.fromstring(sv.read_text(encoding='utf-8'))
            if root.find('{http://www.w3.org/2000/svg}title') is None or not root.get('aria-label'):
                errs.append(f'badges/{bd["id"]}.svg: no title or label')
        except (OSError, ET.ParseError):
            errs.append(f'badges/{bd["id"]}.svg: missing or not valid SVG')
        if not pn.exists() or pn.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
            errs.append(f'badges/{bd["id"]}.png: missing or not a PNG')
    if not (repo / '.github' / 'ISSUE_TEMPLATE' / 'badge-claim.yml').exists() or 'template=badge-claim.yml' not in v:
        errs.append('involve: badge claim form missing')
    ids = [r['id'] for r in P['requirements']] + [c['id'] for c in F['capmap']]
    for i in ids:
        f = site / 'embed' / f'{i}.html'
        if not f.exists():
            errs.append(f'embed/{i}.html missing'); continue
        h = f.read_text(encoding='utf-8')
        m = re.search(r'href="([^"]+)" target="_top"', h)
        if "default-src 'none'" not in h or not m:
            errs.append(f'embed/{i}.html: no strict CSP or no link back')
            continue
        page, _, frag = m.group(1).split('/')[-1].partition('#')
        if page not in pages or (frag and frag not in pages[page].ids):
            errs.append(f'embed/{i}.html: links to missing {page}#{frag}')
    try:
        feed = ET.fromstring((site / 'feed.xml').read_text(encoding='utf-8'))
        titles = [e.findtext('{http://www.w3.org/2005/Atom}title') for e in feed.findall('{http://www.w3.org/2005/Atom}entry')]
        if f'Release {version}' not in titles:
            errs.append(f'feed.xml: no entry for {version}')
    except (OSError, ET.ParseError):
        errs.append('feed.xml missing or not valid XML')
    try:
        import rdflib
        for n in ('ontology.ttl', 'lineage.ttl'):
            g = rdflib.Graph().parse(site / 'data' / n, format='turtle')
            if len(g) < 20:
                errs.append(f'data/{n}: too few statements ({len(g)})')
    except ImportError:
        pass
    except Exception as e:
        errs.append(f'ontology or lineage does not parse: {type(e).__name__}')
    try:
        with zipfile.ZipFile(site / 'dam-playbooks-offline.zip') as z:
            names = set(z.namelist())
        for p in pages:
            if f'dam-playbooks/{p}' not in names:
                errs.append(f'offline copy: {p} missing')
    except (OSError, zipfile.BadZipFile):
        errs.append('offline copy missing or not a zip')
    cm = (site / 'capability-model.html').read_text(encoding='utf-8')
    for c in F['capmap']:
        if not re.search(rf'template=flag-check\.yml[^"]*capability={c["id"]}\b', cm):
            errs.append(f'capability-model: {c["id"]} has no Check this flag link')
    if not (repo / '.github' / 'ISSUE_TEMPLATE' / 'flag-check.yml').exists():
        errs.append('flag-check.yml issue form missing')
    if '`' in visible_text(site / 'whats-new.html'):
        errs.append("whats-new.html: shows raw Markdown backticks (D-031)")
    if 'data-ask' not in (site / 'index.html').read_text(encoding='utf-8'):
        errs.append('index: no Ask a question box')
    for name in ['bodies.html', 'involve.html', 'feed.xml', 'data/lineage.ttl'] + [f'badges/{bd["id"]}.svg' for bd in F['involve']['badges']] + [f'embed/{i}.html' for i in ids]:
        p = site / name
        if p.exists() and EMAIL.search(p.read_text(encoding='utf-8')):
            errs.append(f'{name}: contains an address')
    return errs



def c38_pilot_requirements(site, repo, pages):
    """Rule (version 1.11.0): what a pilot team (Project Compass, 11 November 2026) asked for stays in place. Template pages say names and work
    emails may be kept in working copies but not published, and never again say they must not be recorded; every template shows whether it is for
    business as usual, change or both, and has its own download that exists; every workbook is a valid OpenDocument spreadsheet with one tab per
    sheet; the data dictionary gives a type, format, cardinality and example for every property, and every value list it links to is on the page;
    and every sector supplement groups its obligations by kind. Exists because the old template wording read as banning named people from a
    team's own RACI, and the dictionary had no technical detail."""
    import html as _h
    import yaml
    import zipfile
    errs = []
    P = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    old = 'never named individuals or personal email addresses'
    for name in pages:
        if old in (site / name).read_text(encoding='utf-8'):
            errs.append(f'{name}: still says never to record named individuals')
    for c in P['capabilities']:
        page = {'gov': 'governance', 'cat': 'cataloguing', 'dq': 'quality'}[c['id']] + '.html'
        h = (site / page).read_text(encoding='utf-8')
        if 'id="template-privacy"' not in h:
            errs.append(f'{page}: no note on names and email addresses in templates')
        for t in c.get('templates', []):
            i = h.find(f'<section class="template" id="{t["id"]}">')
            if i < 0:
                errs.append(f'{page}: {t["id"]} missing'); continue
            sec = h[i:h.find('</section>', i)]
            if 'class="pill mode-' not in sec:
                errs.append(f'{t["id"]}: does not say whether it is for business as usual, change or both')
            own = [_h.unescape(x) for x in re.findall(r'href="(data/templates/[^"]+)"', sec)]
            if not own:
                errs.append(f'{t["id"]}: no download of its own')
            for f in own:
                if not (site / f).exists():
                    errs.append(f'{t["id"]}: {f} does not exist')
            if t.get('sheets'):
                f = site / 'data' / 'templates' / f'{t["id"]}.ods'
                try:
                    z = zipfile.ZipFile(f)
                    first = z.infolist()[0]
                    if first.filename != 'mimetype' or first.compress_type != zipfile.ZIP_STORED or z.read('mimetype') != b'application/vnd.oasis.opendocument.spreadsheet':
                        errs.append(f'{f.name}: mimetype must be the first, uncompressed entry')
                    tabs = re.findall(r'<table:table table:name="([^"]+)"', z.read('content.xml').decode('utf-8'))
                    if tabs != [sh['name'] for sh in t['sheets']]:
                        errs.append(f'{f.name}: tabs {tabs} do not match the template')
                except (OSError, KeyError, zipfile.BadZipFile, IndexError) as e:
                    errs.append(f'{f.name}: not a readable spreadsheet ({e})')
    k = (site / 'knowledge.html').read_text(encoding='utf-8')
    i = k.find('id="t-dict"')
    body = k[i:k.find('</table>', i)] if i >= 0 else ''
    if not body:
        errs.append('knowledge.html: data dictionary missing')
    for row in re.findall(r'<tr>(.*?)</tr>', body, re.S)[1:]:
        cells = [re.sub(r'<[^>]+>', '', x).strip() for x in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row, re.S)]
        if len(cells) != 8 or not all(cells[3:7]):
            errs.append(f'data dictionary row {cells[:1]}: needs type, format, how many and example')
    for ref in set(re.findall(r'href="#(vl-[a-z-]+)"', k)):
        if f'id="{ref}"' not in k:
            errs.append(f'knowledge.html: value list #{ref} is linked but missing')
    sec = (site / 'sectors.html').read_text(encoding='utf-8')
    for sup in P['supplements']:
        i = sec.find(f'<section class="module supplement" id="{sup["id"]}"')
        if i < 0 or 'class="ref-groups"' not in sec[i:sec.find('</section>', i)]:
            errs.append(f'{sup["id"]}: obligations are not grouped by kind')
    return errs


def c39_backlog_18_22(site, repo, pages):
    """Rule (version 1.12.0): what backlog issues #18 to #22 added stays in place. A data architecture supplement exists and the
    sector finder can reach it; the worked relationship diagram is drawn from the worked entity list and matches it line for line;
    the data sharing agreement template carries the lawful basis, legal gateway, retention and ending the sharing; the ownership
    register and catalogue record carry retention fields; the governance page shows every layer with what it may and may not
    change; and the health supplement signposts section 251 and the medical devices rules. Exists because each was raised by a
    pilot team and none had a home before."""
    import yaml
    errs = []
    P = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    sec = (site / 'sectors.html').read_text(encoding='utf-8')
    if 'id="SUP-ARC"' not in sec:
        errs.append('sectors.html: data architecture supplement missing')
    if not any('SUP-ARC' in q['sups'] for q in P['applicability']):
        errs.append('sector finder: no question leads to the data architecture supplement')
    ex = P.get('erd_example') or []
    mmd = (site / 'data' / 'templates' / 'T-CAT-4-example.mmd')
    text = mmd.read_text(encoding='utf-8') if mmd.exists() else ''
    if not text.startswith('erDiagram'):
        errs.append('T-CAT-4-example.mmd: not a Mermaid entity relationship diagram')
    for x in ex:
        if f'    {x["id"]} {{' not in text:
            errs.append(f'T-CAT-4-example.mmd: entity {x["id"]} missing')
        if x.get('to') and not re.search(rf'^    {x["id"]} \S+ {x["to"]} : "{re.escape(x["rel"])}"$', text, re.M):
            errs.append(f'T-CAT-4-example.mmd: relationship {x["id"]} to {x["to"]} missing')
    tm = {t['id']: t for c in P['capabilities'] for t in c.get('templates', [])}
    need = {'T-GOV-6': ['Lawful basis for each party', 'Legal gateway or power', 'Retention and deletion of shared data', 'Ending the sharing (deletion or return of data)'],
            'T-GOV-2': ['Retention schedule reference', 'Retention period', 'Disposal action (destroy, review or transfer to archive)'],
            'T-CAT-2': ['Retention period', 'Disposal action']}
    for tid, fields in need.items():
        for f in fields:
            if f not in (tm.get(tid) or {}).get('fields', []):
                errs.append(f'{tid}: field "{f}" missing')
    g = (site / 'governance.html').read_text(encoding='utf-8')
    i = g.find('id="t-layers"')
    body = g[i:g.find('</table>', i)] if i >= 0 else ''
    for x in P.get('governance_layers', []):
        if f'{x["n"]}. {x["name"]}' not in body:
            errs.append(f'governance.html: layer {x["n"]} ({x["name"]}) missing from the table')
    if len(re.findall(r'<li class="layer layer-\d">', g)) != len(P.get('governance_layers', [])):
        errs.append('governance.html: the layer stack does not show every layer')
    # The MVP assessment (version 1.12.0) shows every assessed item with its DAMA areas and verdict.
    import yaml as _y
    F = _y.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))
    r = (site / 'research.html').read_text(encoding='utf-8')
    i = r.find('id="t-mvp"')
    mvp = r[i:r.find('</table>', i)] if i >= 0 else ''
    for x in F['research']['backlog']:
        if x.get('mvp'):
            row = re.search(rf'<a href="#bl-{x["id"]}">.*?</tr>', mvp, re.S)
            if not row or F['research']['mvp']['verdicts'][x['mvp']['verdict']] not in row.group(0) or 'class="pill dama-' not in row.group(0):
                errs.append(f'research.html: {x["id"]} missing from the MVP assessment, or without its verdict or DAMA areas')
    i = sec.find('id="SUP-HLT"')
    hlt = sec[i:sec.find('</section>', i)]
    for rb in ('RB-S251', 'RB-UKMDR'):
        if rb not in [r for s_ in P['supplements'] if s_['id'] == 'SUP-HLT' for r in s_['refs']]:
            errs.append(f'SUP-HLT: {rb} not referenced')
    # The steps themselves, not the reference titles, which also contain 'section 251' (found by this check's deliberate-break test).
    for step in ('sets aside the duty of confidentiality', 'check whether it is a medical device'):
        if step not in hlt:
            errs.append(f'sectors.html: health supplement step "{step}" missing')
    return errs

def c40_tooltips_and_standards(site, repo, pages):
    """Rule (version 1.13.0): tooltips and standards links reach the whole portal. Glossary terms and named frameworks,
    methodologies and standards are linked with a tooltip in body text on pages well beyond the three playbooks; no tooltip
    link sits inside a heading, button, code, summary, table header or another link; every tooltip has text; each
    capability's Overview lists its frameworks, methodologies and standards by kind, and every step names the ones that
    apply; and the DAMA wheel drills down to playbook steps and publishes what a fuller drill-down and a data
    architecture playbook would take. Exists because the owner asked for tooltips and contextual standards links
    across the portal (11 November 2026)."""
    import yaml
    from html.parser import HTMLParser
    errs = []
    fw = yaml.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))
    P = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    rb = {x['id']: x for x in P['rulebook'] + fw['rulebook_more']}
    bad_parents = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'a', 'button', 'code', 'summary', 'th'}
    void = {'br', 'img', 'input', 'meta', 'hr', 'link', 'wbr', 'source', 'col', 'area', 'base', 'embed', 'track', 'path', 'circle', 'rect', 'line'}

    class Walk(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack, self.found, self.bad, self.empty, self.in_main = [], {'term': 0, 'std': 0}, [], 0, 0

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == 'main':
                self.in_main += 1
            if tag == 'a' and a.get('class') in ('term', 'std'):
                if self.in_main:
                    self.found[a['class']] += 1
                par = [t for t in self.stack if t in bad_parents]
                if par:
                    self.bad.append(f'{a["class"]} link to {a.get("href")} inside <{par[-1]}>')
                if not (a.get('data-tip') or '').strip():
                    self.empty += 1
            elif 'data-tip' in a and not (a['data-tip'] or '').strip():
                self.empty += 1
            if tag not in void:
                self.stack.append(tag)

        def handle_endtag(self, tag):
            if tag == 'main':
                self.in_main -= 1
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass

    seen = {}
    for name in pages:
        w = Walk()
        w.feed((site / name).read_text(encoding='utf-8'))
        seen[name] = w.found
        errs += [f'{name}: {b}' for b in w.bad[:3]]
        if w.empty:
            errs.append(f'{name}: {w.empty} tooltip(s) with no text')
    for name in ('index.html', 'dam.html', 'sectors.html', 'together.html', 'personas.html', 'notices.html', 'learning.html', 'capability-model.html', 'about.html'):
        if name in seen and not seen[name]['term']:
            errs.append(f'{name}: no glossary tooltips in the page text')
    for name in ('whats-new.html', 'data.html', 'reuse.html', 'bodies.html', 'about.html'):
        if name in seen and not seen[name]['std']:
            errs.append(f'{name}: no framework or standard linked in the page text')
    if sum(v['term'] for v in seen.values()) < 150:
        errs.append('fewer than 150 glossary tooltips across the portal')
    if sum(v['std'] for v in seen.values()) < 30:
        errs.append('fewer than 30 framework and standard links across the portal')
    sm = fw['standards_map']
    urls = {E_(x['url']) for x in rb.values()}
    for c in P['capabilities']:
        page = {'gov': 'governance.html', 'cat': 'cataloguing.html', 'dq': 'quality.html'}[c['id']]
        h = (site / page).read_text(encoding='utf-8')
        i = h.find('id="frameworks-standards"')
        if i < 0:
            errs.append(f'{page}: no frameworks, methodologies and standards section on the Overview')
        else:
            sec = h[i:h.find('</div></div>', i) + 12]
            kinds = set(re.findall(r'data-kind="(\w+)"', sec))
            for k in ('law', 'standard', 'framework', 'methodology'):
                if k not in kinds:
                    errs.append(f'{page}: no {k} entries in the frameworks and standards section')
        for st in c['stages']:
            j = h.find(f'id="{c["id"]}-{st["id"]}"')
            k = h.find('class="meets std-refs"', j)
            nxt = h.find('class="sbs-step', j + 10)
            if j < 0 or k < 0 or (nxt > 0 and k > nxt):
                errs.append(f'{page}: step {st["id"]} does not name the frameworks and standards that apply')
                continue
            seg = h[k:h.find('</p>', k)]
            hrefs = re.findall(r'href="([^"]+)"', seg)
            want = sm['stages'][f'{c["id"]}.{st["id"]}']
            if len(hrefs) != len(want) or any(x not in urls for x in hrefs):
                errs.append(f'{page}: step {st["id"]} standards do not match the content file')
    cm = (site / 'capability-model.html').read_text(encoding='utf-8')
    for t in ('id="drilldown"', 't-drill-levels', 't-arc-playbook', 'id="arc-playbook"'):
        if t not in cm:
            errs.append(f'capability-model.html: drill-down assessment missing {t}')
    for a in fw['dama']['areas']:
        i = cm.find(f'id="{a["id"].lower()}"')
        if i < 0 or 'Drill down' not in cm[i:cm.find('</section>', i)]:
            errs.append(f'capability-model.html: area {a["id"]} has no drill-down')
    for cid, aid in fw['dama']['cap_area'].items():
        i = cm.find(f'id="{aid.lower()}"')
        card = cm[i:cm.find('</section>', i)]
        c = next(x for x in P['capabilities'] if x['id'] == cid)
        for st in c['stages']:
            if f'#{cid}-{st["id"]}"' not in card:
                errs.append(f'capability-model.html: {aid} does not drill down to step {cid}.{st["id"]}')
    # D-042: the assessment said areas had no activities after version 1.14.0 had built them
    ap = repo / 'content' / 'areas.yaml'
    if ap.exists():
        built = {a['id'] for a in yaml.safe_load(ap.read_text(encoding='utf-8'))['areas'] if a.get('activities')}
        dd = fw['dama']['drilldown']
        if built:
            if any(w in x['now'] for x in dd['levels'] for w in ('have none', 'no activities')):
                errs.append('capability-model.html: the drill-down assessment says areas have no activities, but the Knowledge areas page has them (D-042)')
            for x in dd['arc']['parts']:
                if 'DM-ARC' in built and x['part'] in ('Step by step', 'Measures and escalation', 'Standards') and str(x['now']) in ('None', ''):
                    errs.append(f'capability-model.html: the data architecture assessment says "{x["part"]}" does not exist, but DM-ARC has activities (D-042)')
    rs = (site / 'research.html').read_text(encoding='utf-8')
    for b in fw['dama']['drilldown']['backlog']:
        if f'id="{b}"' not in rs:
            errs.append(f'research.html: backlog item {b} from the drill-down assessment missing')
    return errs


def c43_compass_name(site, repo, pages):
    """Rule (13 November 2026): the compass is called the data portals compass everywhere a reader sees it. The old name stayed in the
    footer of every page after the rename; only release notes for versions already published keep it, as a record."""
    errs = []
    for f in sorted(site.glob('*.html')):
        h = f.read_text(encoding='utf-8')
        if f.name == 'whats-new.html':
            h = h.split('Unreleased', 1)[-1].split('<h2', 2)[0] if 'Unreleased' in h else ''
        for _m in re.findall(r'[Ee]state compass', h):
            errs.append(f'{f.name}: still calls the compass the estate compass')
            break
    return errs


def c44_pathways(site, repo, pages):
    """Rule (version 1.15.0): every learning pathway in the content is shown in full on the Learning page: its modules in order,
    each tagged; the alignment rows; every gap; the case against with its answer; and every resource with its status. External
    activity links name the website they open and use rel="noopener". The published JSON carries the pathways for reuse."""
    import yaml
    errs = []
    d = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
    h = (site / 'learning.html').read_text(encoding='utf-8')
    for p in d.get('pathways', []):
        m = re.search(r'<section class="pathway card" id="pathway-' + re.escape(p['id']) + r'".*?</section>', h, re.S)
        if not m:
            errs.append(f'learning.html: pathway {p["id"]} missing'); continue
        s = m.group(0)
        steps = re.search(r'<ol class="path pathway-steps">(.*?)</ol>', s, re.S)
        shown = re.findall(r'href="#(M\d+)"', steps.group(1)) if steps else []
        if shown != p['modules']:
            errs.append(f'pathway {p["id"]}: route shows {shown}, content has {p["modules"]}')
        for mid in p['modules']:
            sec = re.search(r'<section class="module" id="' + mid + r'".*?</section>', h, re.S)
            if not sec or 'chip pw' not in sec.group(0):
                errs.append(f'{mid}: module section missing or not tagged with its pathway')
        rows = re.search(r'<table><caption id="t-pw-' + re.escape(p['id']) + r'">.*?<tbody>(.*?)</tbody>', s, re.S)
        if not rows or rows.group(1).count('<tr') != len(p['alignment']['rows']):
            errs.append(f'pathway {p["id"]}: alignment rows missing or incomplete')
        if p['alignment']['url'] not in s:
            errs.append(f'pathway {p["id"]}: course page not linked')
        for g in p['gaps']:
            if f'id="{g["id"]}"' not in s: errs.append(f'pathway {p["id"]}: gap {g["id"]} not shown')
        if 'The case against' not in s or 'Our answer' not in s:
            errs.append(f'pathway {p["id"]}: case against or its answer missing')
        for r in p['resources']:
            if not re.search(r'<a href="' + re.escape(html.escape(r['url'])) + r'" rel="noopener">[^<]+</a> <span class="chip">' + re.escape(html.escape(r['status'])), s):
                errs.append(f'pathway {p["id"]}: resource {r["name"]} missing or without its status')
    for a in re.findall(r'<li class="activity">.*?</li>', h, re.S):
        for link in re.findall(r'<a href="(https://[^"]+)"([^>]*)>', a):
            if 'noopener' not in link[1] or '<span class="hint">(' not in a:
                errs.append(f'learning.html: external activity link {link[0]} does not say where it goes or lacks rel="noopener"')
    # D-044: a keyframe that fades opacity fails colour contrast while it runs, and axe reads the page mid-animation
    css = (site / 'assets' / 'style.css').read_text(encoding='utf-8')
    for name, body in re.findall(r'@keyframes\s+([\w-]+)\s*\{((?:[^{}]*\{[^{}]*\})*)\s*\}', css):
        if 'opacity' in body:
            errs.append(f'assets/style.css: keyframes {name} animates opacity')
    j = json.loads((site / 'data' / 'playbooks.json').read_text(encoding='utf-8'))
    if [p['id'] for p in j.get('pathways', [])] != [p['id'] for p in d.get('pathways', [])]:
        errs.append('data/playbooks.json: pathways missing')
    return errs


def c42_icons_resolve(site, repo, pages):
    """Rule (D-039): every icon a page uses, whether written in its HTML or named in the data its scripts draw from, has a
    symbol on that page. Six professions on the compass showed no icon because their icons were named only in data."""
    errs = []
    for f in sorted(site.rglob('*.html')):
        h = f.read_text(encoding='utf-8')
        sym = set(re.findall(r'<symbol id="i-([a-z0-9-]+)"', h))
        used = set(re.findall(r'href="#i-([a-z0-9-]+)"', h))
        for blob in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', h, re.S):
            used |= set(re.findall(r'"icon":\s*"([a-z0-9-]+)"', blob))
        # icons drawn by script, such as ic('link'), must have a symbol too
        used |= set(re.findall(r"\bic\('([a-z0-9-]+)'\)", h)) | set(re.findall(r'#i-\$\{\'([a-z0-9-]+)\'\}', h))
        for n in sorted(used - sym):
            errs.append(f'{f.relative_to(site)}: icon {n} is used but has no symbol, so nothing is drawn')
    return errs


def c41_knowledge_areas(site, repo, pages):
    """Rule (version 1.14.0, BL-35): every DAMA knowledge area drills down to activities. Areas without a DAM playbook have
    activities at each adoption stage on the Knowledge areas page; each activity shows its steps, evidence, who is accountable,
    the DAM requirements it supports and its standards; the capability model and the compass reach every activity."""
    import yaml
    errs = []
    f = site / 'areas.html'
    if not f.exists():
        return ['areas.html missing']
    html = f.read_text(encoding='utf-8')
    G = yaml.safe_load((repo / 'content' / 'areas.yaml').read_text(encoding='utf-8'))
    fw = yaml.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))
    covered = set(fw['dama'].get('cap_area', {}).values()) | {a['id'] for a in G['areas'] if not a.get('playbook')}
    for a in fw['dama']['areas']:
        if a['id'] not in covered:
            errs.append(f'areas: knowledge area {a["id"]} has neither a playbook nor activities')
    cm = (site / 'capability-model.html').read_text(encoding='utf-8')
    cp = site / 'compass' / 'index.html'
    cdata = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', cp.read_text(encoding='utf-8'), re.S).group(1)) if cp.exists() else {}
    cacts = {x['id'] for x in cdata.get('wheel', {}).get('acts', [])}
    for a in G['areas']:
        if f'id="{a["id"]}"' not in html:
            errs.append(f'areas.html: no section for {a["id"]}')
        for x in a['activities']:
            k = html.find(f'<li class="cr-card area-act" id="{x["id"]}"')
            if k < 0:
                errs.append(f'areas.html: activity {x["id"]} missing'); continue
            ends = [e for e in (html.find('<li class="cr-card area-act"', k + 10), html.find('</section>', k)) if e > 0]
            card = html[k:min(ends)] if ends else html[k:]
            if card.count('<li>') < len(x['steps']) or '<ol>' not in card:
                errs.append(f'areas.html: {x["id"]} does not show all its steps')
            for need in ('Evidence it is done', 'Accountable:', 'Standards and guidance'):
                if need not in card:
                    errs.append(f'areas.html: {x["id"]} does not show "{need}"')
            for r in x['reqs']:
                if f'href="dam.html#{r}"' not in card:
                    errs.append(f'areas.html: {x["id"]} does not link requirement {r}')
            if f'href="areas.html#{x["id"]}"' not in cm:
                errs.append(f'capability-model.html: the DAMA wheel does not drill down to {x["id"]}')
            if cdata and x['id'] not in cacts:
                errs.append(f'compass: the DAMA wheel does not reach {x["id"]}')
    if 'DAMA International' not in html or 'Draft' not in html:
        errs.append('areas.html: must say it is a draft and that DAMA-DMBOK text is not copied')
    return errs


def E_(s):
    import html
    return html.escape(s, quote=True)



def _content(repo, name):
    import yaml
    f = repo / 'content' / name
    return yaml.safe_load(f.read_text(encoding='utf-8')) if f.exists() else None


def c45_capability_playbooks(site, repo, pages):
    """Rule (version 1.16.0): every capability playbook in the content is on the Capability playbooks page with all its
    activities and templates, and every capability in the capability model has activity-level guidance somewhere: a core
    playbook, a capability playbook or at least one knowledge area activity. The activities are also open data."""
    import csv
    errs = []
    G, F = _content(repo, 'capability-playbooks.yaml'), _content(repo, 'frameworks.yaml')
    A = _content(repo, 'areas.yaml') or {'areas': []}
    if not G:
        return ['content/capability-playbooks.yaml is missing']
    f = site / 'capabilities.html'
    if not f.exists():
        return ['capabilities.html is missing']
    h = f.read_text(encoding='utf-8')
    n = 0
    for pl in G['playbooks']:
        if f'id="{pl["id"]}"' not in h: errs.append(f'capabilities.html: capability {pl["id"]} missing')
        for x in pl['activities']:
            n += 1
            if not re.search(r'class="cr-card area-act" id="' + re.escape(x['id']) + '"', h): errs.append(f'capabilities.html: activity {x["id"]} missing')
        for tp in pl['templates']:
            if f'id="{tp["id"]}"' not in h: errs.append(f'capabilities.html: template {tp["id"]} missing')
    pb_caps = {pl['id'] for pl in G['playbooks']}
    area_caps = {c for a in A['areas'] for x in a['activities'] for c in x['caps']}
    for c in F['capmap']:
        page = c['playbook'].split('#')[0]
        core = page in ('governance.html', 'cataloguing.html', 'quality.html')
        if not (core or c['id'] in pb_caps or c['id'] in area_caps):
            errs.append(f'{c["id"]}: no activity-level guidance in a playbook, a capability playbook or a knowledge area')
        if c['coverage'] == 'New':
            errs.append(f'{c["id"]}: still marked New although every capability now has guidance; update its coverage')
    csvf = site / 'data' / 'capability-activities.csv'
    rows = list(csv.reader(csvf.open(encoding='utf-8'))) if csvf.exists() else []
    if len(rows) - 1 != n: errs.append(f'data/capability-activities.csv: {max(len(rows) - 1, 0)} activities, content has {n}')
    return errs


def c46_leader_route(site, repo, pages):
    """Rule (version 1.16.0): the route for people new to or leading data asset management shows Must, Should and Could
    aims; every outcome; the five checkpoints (30, 60 and 90 days, 6 and 12 months) in order with a maturity target for
    every strand; its templates; and the plan as open data."""
    import csv
    errs = []
    G, F = _content(repo, 'capability-playbooks.yaml'), _content(repo, 'frameworks.yaml')
    f = site / 'leading.html'
    if not G or not f.exists():
        return ['leading.html or its content is missing']
    L, h = G['leader'], f.read_text(encoding='utf-8')
    ids = re.findall(r'class="cr-card plan-step" id="([a-z0-9]+)"', h)
    if ids != ['d30', 'd60', 'd90', 'm6', 'm12']: errs.append(f'leading.html: checkpoints shown {ids}')
    for m in ('Must', 'Should', 'Could'):
        if f'moscow-{m.lower()}' not in h: errs.append(f'leading.html: no {m} aims shown')
    for o in L['outcomes']:
        if f'>{o["id"]}<' not in h: errs.append(f'leading.html: outcome {o["id"]} missing')
    tb = re.search(r'<caption id="t-ldr-targets">.*?<tbody>(.*?)</tbody>', h, re.S)
    if not tb or tb.group(1).count('<tr') != len(F['maturity']['strands']): errs.append('leading.html: maturity targets need a row for every strand')
    for tp in L['templates']:
        if f'id="{tp["id"]}"' not in h: errs.append(f'leading.html: template {tp["id"]} missing')
    csvf = site / 'data' / 'leader-plan.csv'
    rows = list(csv.reader(csvf.open(encoding='utf-8'))) if csvf.exists() else []
    if len(rows) != 6: errs.append('data/leader-plan.csv: needs a header and five checkpoints')
    return errs


def c47_portals_in_sync(site, repo, pages):
    """Rule (version 1.16.0): the playbooks, the data portals compass and the asset governance explorer stay joined. Every
    page reaches the compass and the explorer from the global bar; the compass and the explorer name the same 32
    capabilities, with the same names, as the capability model; every capability on the capability model links to the
    other views; the compass directory lists the new pages; and the explorer links back to the playbooks."""
    errs = []
    F = _content(repo, 'frameworks.yaml')
    names = {c['id']: c['name'] for c in F['capmap']}
    for name in pages:
        if '/' in name or name == '404.html':
            continue
        src = (site / name).read_text(encoding='utf-8')
        bar = re.search(r'<nav class="gbar".*?</nav>', src, re.S)
        if bar and ('href="compass/index.html"' not in bar.group(0) or 'href="explorer/index.html"' not in bar.group(0)):
            errs.append(f'{name}: global bar does not reach both the compass and the explorer')
    ex = site / 'explorer' / 'explorer.js'
    if not ex.exists():
        errs.append('explorer: explorer/explorer.js is missing from the site')
    else:
        js = ex.read_text(encoding='utf-8').replace("\\'", "'")
        found = set(re.findall(r"CR-\d\d", js))
        if found != set(names): errs.append(f'explorer: capabilities differ from the capability model: {sorted(found ^ set(names))}')
        for k, v in names.items():
            if v not in js: errs.append(f'explorer: {k} is not named "{v}"')
        if 'dam-capability-playbooks/' not in (site / 'explorer' / 'index.html').read_text(encoding='utf-8'):
            errs.append('explorer: does not link back to the playbooks')
    cf = site / 'compass' / 'index.html'
    if cf.exists():
        h = cf.read_text(encoding='utf-8')
        i = h.index('<script type="application/json" id="data">') + len('<script type="application/json" id="data">')
        d = json.loads(h[i:h.index('</script>', i)].replace('<\\/', '</'))
        wc = {k: v['name'] for k, v in (d.get('wheel') or {}).get('caps', {}).items()}
        if wc != names: errs.append(f'compass: wheel capabilities differ from the capability model: {sorted(k for k in set(wc) | set(names) if wc.get(k) != names.get(k))}')
        urls = {e['url'] for e in d.get('directory', [])}
        for pg in ('capabilities.html', 'leading.html', 'explorer/index.html'):
            if not any(u.endswith('/' + pg) for u in urls): errs.append(f'compass: directory does not list {pg}')
    cm = site / 'capability-model.html'
    if cm.exists():
        h = cm.read_text(encoding='utf-8')
        for k in names:
            m = re.search(r'data-xlinks="' + k + r'">(.*?)</p>', h, re.S)
            if not m or 'explorer/index.html' not in m.group(1) or 'compass/index.html' not in m.group(1):
                errs.append(f'capability-model.html: {k} does not link to the compass and the explorer')
    return errs


def c48_procurement_and_learning(site, repo, pages):
    """Rule (version 1.16.0): every ready-made requirement and contract clause is on the Tools and interoperability page
    with how to prove it, and in the CSV and the pre-filled schedule; the page says it is not commercial advice. The
    Learning page has learn, keep and share tips, signposted certifications with provenance, the CPD note that this portal
    awards no credits, and the learning record and refreshers wired to the progress store."""
    import csv
    import zipfile
    errs = []
    P, G = _content(repo, 'procurement.yaml'), _content(repo, 'capability-playbooks.yaml')
    h = (site / 'tooling.html').read_text(encoding='utf-8')
    allr = P['functional'] + P['nonfunctional']
    for x in allr + P['clauses']:
        if f'id="{x["id"]}"' not in h: errs.append(f'tooling.html: {x["id"]} missing')
    for x in allr:
        if x['test'].replace("'", '&#x27;') not in h and x['test'] not in h: errs.append(f'tooling.html: {x["id"]} does not say how to prove it')
    if 'not commercial or legal advice' not in h: errs.append('tooling.html: the not-advice notice is missing')
    rows = list(csv.reader((site / 'data' / 'procurement-requirements.csv').open(encoding='utf-8')))
    if len(rows) - 1 != len(allr): errs.append('data/procurement-requirements.csv: row count differs from the content')
    ods = site / 'data' / 'templates' / 'T-PRC-1-prefilled.ods'
    body = zipfile.ZipFile(ods).read('content.xml').decode('utf-8') if ods.exists() else ''
    for x in allr + P['clauses']:
        if f'>{x["id"]}<' not in body: errs.append(f'T-PRC-1-prefilled.ods: {x["id"]} missing')
    lh = (site / 'learning.html').read_text(encoding='utf-8')
    LR = G['learning']
    for m in LR['methods']:
        if f'id="learn-{m["id"]}"' not in lh: errs.append(f'learning.html: {m["name"]} tips missing')
    for c in LR['certifications']:
        sec = re.search(r'id="' + c['id'] + r'".*?</tr>', lh, re.S)
        if not sec or 'class="prov' not in sec.group(0): errs.append(f'learning.html: {c["id"]} missing or without a provenance label')
    if 'does not award credits' not in lh: errs.append('learning.html: must say this portal does not award CPD credits')
    for i in ('lr-csv', 'refresher-list'):
        if f'id="{i}"' not in lh: errs.append(f'learning.html: #{i} missing')
    js = (site / 'assets' / 'app.js').read_text(encoding='utf-8')
    if 'DCP_MODINFO' not in js or 'dcp-progress-dates-v1' not in js: errs.append('app.js: learning record is not wired to the progress store')
    return errs


def c49_tailoring_and_journeys(site, repo, pages):
    """Rule (version 1.16.0): the role routes can be tailored by role, profession, organisation maturity and data literacy.
    The page carries the four controls, the data the script reads (every persona, profession, maturity level and literacy
    level, and activities and steps to recommend), the same guidance as static tables for readers without JavaScript, and
    the script reads the self-assessment. Every role's route includes at least one activity beyond the core playbook steps."""
    import yaml
    errs = []
    h = (site / 'personas.html').read_text(encoding='utf-8')
    for i in ('tl-persona', 'tl-prof', 'tl-mat', 'tl-lit', 'tl-ctx', 'tl-phase', 'tl-out', 'tailor-data'):
        if f'id="{i}"' not in h: errs.append(f'personas.html: #{i} missing')
    m = re.search(r'<script type="application/json" id="tailor-data">(.*?)</script>', h, re.S)
    if m:
        td = json.loads(m.group(1).replace('<\\/', '</'))
        P = yaml.safe_load((repo / 'content' / 'playbooks.yaml').read_text(encoding='utf-8'))
        F = yaml.safe_load((repo / 'content' / 'frameworks.yaml').read_text(encoding='utf-8'))
        if {x['id'] for x in td['personas']} != {x['id'] for x in P['personas']}: errs.append('tailoring: personas differ from the content')
        if [x['level'] for x in td['maturity']] != F['maturity']['levels']: errs.append('tailoring: maturity levels differ from the maturity model')
        if {x['id'] for x in td['profs']} != {x['id'] for x in F['professions']['profs']}: errs.append('tailoring: professions differ from the content')
        if len(td['acts']) < 50: errs.append('tailoring: too few activities to recommend from')
        if [c['id'] for c in td.get('contexts', [])] != ['bau', 'change', 'both']: errs.append('tailoring: business as usual, change and both contexts are needed')
        if set(td.get('persona_context', {})) != {x['id'] for x in P['personas']}: errs.append('tailoring: every persona needs a usual context')
        if {x['id'] for x in td.get('phases', [])} != {s['id'] for s in F['change']['stages']}: errs.append('tailoring: programme phases differ from the Delivery and change page')
        if not any(x.get('x') == 'Change' for x in td['acts']) or not any(x.get('x') == 'BAU' for x in td['acts']): errs.append('tailoring: activities need their business as usual or change mode')
        for p in P['personas']:
            if not any('a' in tk for j in p['journey'] for tk in j['tasks']):
                errs.append(f'persona {p["id"]}: route has no activity beyond the core playbook steps')
    for cap in ('t-tailor-mat', 't-tailor-lit', 't-tailor-ctx'):
        if f'id="{cap}"' not in h: errs.append(f'personas.html: static table {cap} missing')
    js = (site / 'assets' / 'app.js').read_text(encoding='utf-8')
    if 'dcp-selfassess-v1' not in js.split('tailor recommendations')[-1]: errs.append('app.js: tailoring does not read the self-assessment')
    # D-055: links built from form values and stored choices must pass an allowlist (CodeQL js/xss-through-dom)
    tail = js.split('tailor recommendations')[-1]
    if not re.search(r'a\.href = SAFE_HREF\.test\(href\) \? href : .#.', tail): errs.append('app.js: tailoring links are not limited to pages of this portal')
    return errs


def c50_stages_gates_assessments(site, repo, pages):
    """Rule (version 1.16.0): the Delivery and change page shows, for every stage, the gates and assessments, the Service
    Standard points linked to their GOV.UK pages (cited by number, not copied), what reviewers want to see about critical
    data, and evidence that links to where it comes from in this portal. The evidence is also open data."""
    import csv
    errs = []
    G = _content(repo, 'capability-playbooks.yaml')
    h = (site / 'change.html').read_text(encoding='utf-8')
    if 'id="assessments"' not in h: return ['change.html: stages, gates and assessments section missing']
    for s in G['assessments']['stages']:
        m = re.search(r'id="assess-' + s['id'] + r'".*?</li></ol>|id="assess-' + s['id'] + r'".*?(?=<li class="cr-card" id="assess-)', h, re.S)
        if not m: errs.append(f'change.html: stage {s["id"]} missing'); continue
        sec = m.group(0)
        for n in s['points']:
            if f'https://www.gov.uk/service-manual/service-standard/point-{n}-' not in sec: errs.append(f'change.html: {s["id"]} does not link Service Standard point {n}')
        if sec.count('<li><a href="') < len(s['evidence']): errs.append(f'change.html: {s["id"]} evidence is not linked to where it comes from')
    if 'not repeated' not in h: errs.append('change.html: must say the published guidance is linked, not repeated')
    rows = list(csv.reader((site / 'data' / 'assessment-evidence.csv').open(encoding='utf-8')))
    if len(rows) - 1 != sum(len(s['evidence']) for s in G['assessments']['stages']): errs.append('data/assessment-evidence.csv: row count differs from the content')
    return errs


def c51_cross_references(site, repo, pages):
    """Rule (version 1.17.0): the policy page shows the GOV.UK cross-reference register: every row, linked to its page and,
    where given, to a section recorded as verified; every finding it cites exists; it says these are suggestions with the
    date they were checked; and the CSV holds the same rows."""
    import csv
    import json as _json
    errs = []
    X = _content(repo, 'frameworks.yaml').get('crossrefs')
    if not X: return ['content/frameworks.yaml: crossrefs missing']
    P = _content(repo, 'playbooks.yaml')
    fw = _content(repo, 'frameworks.yaml')
    docs = {x['id']: x for x in P['sources'] + P['rulebook'] + fw.get('rulebook_more', [])}
    anchors = _json.loads((repo / 'content' / 'source-anchors.json').read_text())['anchors']
    h = (site / 'dam.html').read_text(encoding='utf-8')
    m = re.search(r'<h2 id="crossrefs">.*?(?=<h2 id=)', h, re.S)
    if not m: return ['dam.html: cross-references section missing']
    sec = m.group(0)
    if 'data-filter="xr-list"' not in sec or 'id="xr-list"' not in sec: errs.append('dam.html: cross-references cannot be filtered')
    if X['limits'] not in sec.replace('&#x27;', "'").replace('&#39;', "'"): errs.append('dam.html: must say the cross-references are suggestions, not GDS positions')
    for g in X['groups']:
        if f'id="xr-{g["id"]}"' not in sec: errs.append(f'dam.html: group {g["id"]} missing')
    # D-060: a lowercased group name read 'dam policy', and each caption repeated its heading
    if re.search(r'\bdam (policy|guidance|collection)\b', re.sub(r'<[^>]+>', ' ', sec)): errs.append('dam.html: DAM is written in lower case in the cross-references')
    for g in X['groups']:
        cap = re.search(r'<caption id="t-xr-' + g['id'] + r'">(.*?)</caption>', sec)
        if cap and cap.group(1) == g['name']: errs.append(f'dam.html: the {g["id"]} table caption repeats its heading')
    # D-061: the priority pill wrapped mid-word ('Sho', 'uld') in a narrow column
    css = (site / 'assets' / 'style.css').read_text(encoding='utf-8')
    if '.chip.xr-pri{white-space:nowrap}' not in css.replace(' ', ''): errs.append('style.css: priority pills in the cross-references may wrap mid-word')
    if sec.count('class="chip xr-pri"') != len(X['items']): errs.append('dam.html: every cross-reference priority needs the no-wrap pill')
    about = (site / 'about.html').read_text(encoding='utf-8')
    for x in X['items']:
        row = re.search(r'<tr data-item data-group="[^"]+" data-moscow="[^"]+"><th scope="row"[^>]*><span id="' + x['id'] + r'">.*?</tr>', sec, re.S)
        if not row: errs.append(f'dam.html: {x["id"]} missing or not filterable'); continue
        url = docs[x['doc']]['url'] if x.get('doc') else x['url']
        if x.get('a'):
            if x['a'] not in anchors.get(x['doc'], []): errs.append(f'{x["id"]}: {x["doc"]} has no verified section #{x["a"]}')
            url += '#' + x['a']
        if f'href="{url.replace("&", "&amp;")}"' not in row.group(0): errs.append(f'dam.html: {x["id"]} does not link {url}')
        if x.get('finding'):
            if f'href="about.html#{x["finding"]}"' not in row.group(0): errs.append(f'dam.html: {x["id"]} does not link its finding')
            if f'id="{x["finding"]}"' not in about: errs.append(f'about.html: finding {x["finding"]} missing')
    for href in set(re.findall(r'href="(https://www\.gov\.uk/[^"#]+)#([^"]+)"', sec)):
        doc = next((k for k, v in docs.items() if v['url'] == href[0].replace('&amp;', '&')), None)
        if doc not in anchors or href[1] not in anchors[doc]: errs.append(f'dam.html: #{href[1]} on {href[0]} is not a recorded section')
    with (site / 'data' / 'cross-references.csv').open(encoding='utf-8') as fh:
        rows = list(csv.reader(fh))
    if [r[0] for r in rows[1:]] != [x['id'] for x in X['items']]: errs.append('data/cross-references.csv: rows differ from the content')
    return errs


def c52_grids_fit_narrow_screens(site, repo, pages):
    """Rule (defect D-064): a repeating grid never asks for a column wider than its container. With
    minmax(15rem, 1fr) a step's two columns needed 240 px inside a 208 px box at 320 px, so the page scrolled
    sideways once a step was opened on the Method tab. Every repeat(auto-fit|auto-fill) column minimum is capped
    with min(..., 100%)."""
    import re as _re
    errs = []
    css = (site / 'assets' / 'style.css').read_text(encoding='utf-8')
    for m in _re.finditer(r'repeat\((auto-fit|auto-fill),\s*minmax\(([^,()]+),', css):
        errs.append(f'assets/style.css: repeat({m.group(1)}, minmax({m.group(2).strip()}, ...)) can overflow a narrow container; use minmax(min({m.group(2).strip()}, 100%), ...)')
    return errs



def c53_tool_homes(site, repo, pages):
    """Rule (defect D-068): the Tools list on the data quality playbook says where each tool lives. It said the Data
    Quality Commons was the home of every tool after a GOV.UK template and DAM Policy Explorer tools were added. The
    sentence above the list must name the home of every tool it links."""
    import re as _re
    t = (site / 'quality.html').read_text(encoding='utf-8')
    m = _re.search(r'<h2 id="tools">.*?</h2><p>(.*?)</p><ul class="link-list">(.*?)</ul>', t, _re.S)
    if not m:
        return ['quality.html: the Tools section was not found']
    intro, errs = m.group(1), []
    homes = {'assets.publishing.service.gov.uk': 'GOV.UK', 'www.gov.uk': 'GOV.UK', 'cyberdudeuk.github.io/dam-policy-explorer': 'DAM Policy Explorer',
             'cyberdudeuk.github.io/dq-commons': 'Data Quality Commons'}
    for h in _re.findall(r'href="([^"]+)"', m.group(2)):
        home = next((v for k, v in homes.items() if k in h), None)
        if home is None:
            errs.append(f'quality.html: tool link with no known home: {h}')
        elif home not in intro:
            errs.append(f'quality.html: the Tools introduction does not name {home}, the home of {h}')
    return errs

def c54_templates_kit_published(site, repo, pages):
    """Rule (defects D-080, D-081): the templates kit lives in the Data Asset Management Hub. D-080 found the kit merged but
    never published; D-081 found two copies drifting apart (this site's lacked the Hub's cover pages and lineage). The old
    address must forward to the Hub's front door, keeping any #section, and no workbook copy may be published here."""
    kit, errs = site / 'templates-kit', []
    door = kit / 'index.html'
    if not door.is_file():
        return ['templates-kit/index.html (the forwarding page) is not in the built site']
    h = door.read_text(encoding='utf-8')
    want = 'https://gds-dtx.github.io/data-asset-management-hub/playbooks/templates-kit/index.html'
    if f'data-target="{want}"' not in h or f'url={want}' not in h:
        errs.append('templates-kit/index.html does not forward to the Hub front door')
    if not (site / 'assets' / 'retired.js').is_file():
        errs.append('assets/retired.js is missing, so forwarding would drop the #section')
    copies = sorted(p.name for p in kit.iterdir() if p.suffix in ('.xlsx', '.ods', '.json'))
    if copies:
        errs.append(f'templates-kit publishes copies that belong to the Hub: {copies[:4]}')
    if (kit / 'build').exists():
        errs.append('templates-kit/build (the generator and tests) is published; it belongs in the repository only')
    return errs


def c55_ai_guides_use_hub_addresses(site, repo, pages):
    """Rule (defect D-082): the playbooks are read in the Data Asset Management Hub, but llms.txt and llms-full.txt listed
    this sandbox's retired addresses, so an AI assistant cited pages that only say "this page has moved"."""
    errs = []
    for f in ('llms.txt', 'llms-full.txt'):
        p = site / f
        if not p.is_file():
            errs.append(f'{f} is missing'); continue
        t = p.read_text(encoding='utf-8')
        if 'cyberdudeuk.github.io/dam-capability-playbooks' in t:
            errs.append(f'{f} gives the retired site\'s addresses instead of the Hub\'s')
        if 'gds-dtx.github.io/data-asset-management-hub/playbooks/' not in t:
            errs.append(f'{f} gives no Hub address')
    return errs


CHECKS = [c01_page_basics, c02_unique_ids, c03_links_resolve, c04_no_email, c05_no_external_assets, c06_dqap_expansion,
          c07_no_annex_a, c08_provenance_on_requirements, c09_no_decks_or_films, c10_tables, c11_machine_readable,
          c12_csp_clean, c13_accessible_graphics, c14_colophon_and_contact, c15_no_placeholders, c16_search_engines,
          c17_no_personal_details, c18_plain_english, c19_citations, c20_page_governance, c21_no_restricted_licence_text,
          c22_signposts_verified, c23_repository_metadata, c24_actions_pinned,
          c25_workflow_inventory, c26_commit_identity,
          c27_registers_in_repository, c28_open_data_catalogue, c29_limitations_referenced, c30_testing_pack,
          c31_navigation_aids, c32_mcp_server, c33_tooling_and_feedback, c34_sister_portals, c35_estate_compass, c36_have_your_say, c37_involvement_and_reuse,
          c38_pilot_requirements, c39_backlog_18_22, c40_tooltips_and_standards, c41_knowledge_areas, c42_icons_resolve, c43_compass_name, c44_pathways, c45_capability_playbooks, c46_leader_route, c47_portals_in_sync, c48_procurement_and_learning, c49_tailoring_and_journeys, c50_stages_gates_assessments, c51_cross_references, c52_grids_fit_narrow_screens, c53_tool_homes, c54_templates_kit_published, c55_ai_guides_use_hub_addresses]


def run(site, repo, only=None, quiet=False):
    site, repo = Path(site), Path(repo)
    pages = {f.name: parse(f) for f in sorted(site.glob('*.html'))}
    failed = {}
    for c in CHECKS:
        if only and c.__name__ not in only:
            continue
        errs = c(site, repo, pages)
        if errs:
            failed[c.__name__] = errs
        if not quiet:
            print(('FAIL ' if errs else 'pass ') + c.__name__ + ': ' + (c.__doc__ or '').strip().split('\n')[0])
            for e in errs[:12]:
                print('     ', e)
    return failed


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--site', default=str(ROOT / 'site'))
    ap.add_argument('--repo', default=str(ROOT))
    a = ap.parse_args(argv)
    failed = run(a.site, a.repo)
    print(f'{len(CHECKS) - len(failed)} of {len(CHECKS)} static checks passed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
