"""Retirement in favour of the Data Asset Management Hub (tools/retire.py). Each rule has a deliberate break that must fail."""
import re, shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import retire  # noqa: E402

SITE = Path(__file__).resolve().parents[1] / "site"


def findings(site, out):
    f = []
    for p in sorted(site.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(site).as_posix()
        q = out / rel
        if not q.exists():
            f.append(f"{rel}: missing from the retired site")
        elif rel.endswith(".html") and not rel.startswith("embed/"):
            h = q.read_text(encoding="utf-8")
            t = retire.target(rel)
            if f'url={t}"' not in h or f'data-target="{t}"' not in h:
                f.append(f"{rel}: does not forward to {t}")
            if "script-src 'self';" not in h or re.search(r"<script>(?!</script>)", h) or " style=" in h:
                f.append(f"{rel}: weakens the security policy")
            if retire.MARK not in h:
                f.append(f"{rel}: lacks the retirement mark the Hub's merge relies on")
        elif p.read_bytes() != q.read_bytes():
            f.append(f"{rel}: changed, but data, downloads and embeds must be served unchanged")
    return f


@unittest.skipUnless((SITE / "index.html").exists(), "build the site first (python tools/build.py)")
class Retire(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "out"
        retire.retire(SITE, self.out)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_every_page_forwards_and_everything_else_is_kept(self):
        self.assertEqual(findings(SITE, self.out), [])

    def test_merged_pages_go_to_the_hub_page_that_holds_them(self):
        for page, hub in retire.MERGED.items():
            self.assertEqual(retire.target(page), retire.HUB + hub)

    def test_break_a_forward(self):
        p = self.out / "governance.html"
        p.write_text(p.read_text(encoding="utf-8").replace("governance.html", "nowhere.html"), encoding="utf-8")
        self.assertTrue(findings(SITE, self.out))

    def test_break_a_data_file(self):
        p = self.out / "data" / "playbooks.json"
        p.write_text(p.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertTrue(findings(SITE, self.out))

    def test_break_the_policy(self):
        p = self.out / "index.html"
        p.write_text(p.read_text(encoding="utf-8").replace("script-src 'self';", "script-src 'self' 'unsafe-inline';"), encoding="utf-8")
        self.assertTrue(findings(SITE, self.out))


if __name__ == "__main__":
    unittest.main()
