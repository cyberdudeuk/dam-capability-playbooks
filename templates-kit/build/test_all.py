"""Behaviour + structure tests across the per-capability workbooks (directory argument)."""
import sys, os, glob, subprocess, json, shutil
from openpyxl import load_workbook
D = sys.argv[1]
RECALC = __import__("os").environ["RECALC"]  # path to a LibreOffice recalculation helper (see README)
def hdr(ws): return {ws.cell(row=7, column=c).value: c for c in range(1, ws.max_column + 1)}
def case(fname, fills, expect):
    T = "/tmp/t_" + fname; shutil.copy(os.path.join(D, fname), T); wb = load_workbook(T)
    for sheet, row, kv in fills:
        ws = wb[sheet]; h = hdr(ws)
        for k, v in kv.items(): ws.cell(row=row, column=h[k], value=v)
    wb.save(T); out = json.loads(subprocess.run([sys.executable, RECALC, T, "300"], capture_output=True, text=True).stdout); assert out["status"] == "success", out
    v = load_workbook(T, data_only=True); res = []
    for sheet, row, col, want in expect:
        ws = v[sheet]; got = ws.cell(row=row, column=hdr(ws)[col]).value; res.append((fname, sheet, col, got, want))
    return res
R = []
R += case("03-quality.xlsx", [("T-DQ-1 DQ rules", 8, {"Data element": "NHS number", "Importance (1-4)": 4, "Impact (1-4)": 3}),
                              ("T-DQ-2 DQ issues", 8, {"Rule ID": "RULE-001"}), ("T-DQ-2 DQ issues", 9, {"Rule ID": "RULE-999"}),
                              ("Your assets", 8, {"Asset identifier": "A-1"}), ("T-DQ-3 DQ statement", 8, {"Asset identifier": "A-1"}), ("T-DQ-3 DQ statement", 9, {"Asset identifier": "B"})],
          [("T-DQ-1 DQ rules", 8, "Combined score", 12), ("T-DQ-2 DQ issues", 8, "Rule found in DQ rules", "Yes"), ("T-DQ-2 DQ issues", 9, "Rule found in DQ rules", "Not found"),
           ("T-DQ-3 DQ statement", 8, "Asset in your list", "Yes"), ("T-DQ-3 DQ statement", 9, "Asset in your list", "Not found")])
R += case("06-risk.xlsx", [("Your assets", 8, {"Asset identifier": "A-1"}), ("T-RSK-1 Data risks", 8, {"Asset identifier": "A-1", "Likelihood": 2, "Impact": 5})],
          [("T-RSK-1 Data risks", 8, "Score", 10), ("T-RSK-1 Data risks", 8, "Asset in your list", "Yes")])
R += case("05-tools.xlsx", [("T-PRC-3 Evaluation", 8, {"Requirement ID": "NFR-002", "Moderated score": 3, "Weight": 5})],
          [("T-PRC-3 Evaluation", 8, "Weighted score", 15), ("T-PRC-3 Evaluation", 8, "Found in Non-functional", "Yes"), ("T-PRC-3 Evaluation", 8, "Found in Functional", "Not found")])
R += case("04-strategy.xlsx", [("T-STR-1 Prioritisation", 8, {"Asset identifier": "A-1", "Total score": 12}), ("T-STR-1 Prioritisation", 9, {"Asset identifier": "A-2", "Total score": 18})],
          [("T-STR-1 Prioritisation", 8, "Rank", 2), ("T-STR-1 Prioritisation", 9, "Rank", 1)])
R += case("01-governance.xlsx", [("T-GOV-2 Ownership", 8, {"Asset identifier": "A-1"}), ("T-GOV-4 Exceptions", 8, {"Policy deviated from": "DAM-R10", "Rationale": "r"})], [])
fails = [r for r in R if r[3] != r[4]]
print(f"{len(R) - len(fails)}/{len(R)} behaviour checks passed"); [print("FAIL", f) for f in fails]
bad = []
for f in sorted(glob.glob(os.path.join(D, "*.xlsx"))):
    c = load_workbook(f); names = set(c.defined_names.keys())
    for ws in c.worksheets:
        for dv in ws.data_validations.dataValidation:
            if dv.type == "list" and dv.formula1.lstrip("=") not in names: bad.append((f, ws.title, dv.formula1))
        if ws.title.startswith("T-") or ws.title == "Your assets":
            hs = [ws.cell(row=7, column=k).value for k in range(1, ws.max_column + 1) if ws.cell(row=7, column=k).value]
            if len(hs) != len(set(hs)): bad.append((f, ws.title, "duplicate header"))
            if not any(dv.showInputMessage for dv in ws.data_validations.dataValidation): bad.append((f, ws.title, "no prompts"))
            if not (ws["K3"].hyperlink): bad.append((f, ws.title, "no next-step handoff"))
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and "MISSING" in cell.value: bad.append((f, ws.title, cell.coordinate, "missing sheet"))
                h = cell.hyperlink
                if h and h.location and h.location.split("!")[0].strip("'") not in c.sheetnames: bad.append((f, ws.title, cell.coordinate, h.location))
                if h and h.target and h.target.startswith("#"): bad.append((f, ws.title, cell.coordinate, "internal link as target"))
# R-17: the principle mapping names real templates and real principles, and reaches each workbook's How to fill in
import glob as _g, os as _o
sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from principles import PRINCIPLES, TEMPLATE_PRINCIPLES
_ids = set()
for _f in sorted(_g.glob(_o.path.join(D, "*.xlsx"))):
    _w = load_workbook(_f); _ids |= {n.split()[0] for n in _w.sheetnames if n.startswith("T-")}
    if TEMPLATE_PRINCIPLES and "How to fill in" in _w.sheetnames:
        _h = _w["How to fill in"]
        for _r in range(5, _h.max_row + 1):
            _n = _h.cell(row=_r, column=1).value or ""
            if _n.split()[:1] and _n.split()[0] in TEMPLATE_PRINCIPLES and not _h.cell(row=_r, column=9).value:
                bad.append(("principles not shown", _o.path.basename(_f), _n))
bad += [("unknown template in mapping", t) for t in TEMPLATE_PRINCIPLES if t not in _ids]
bad += [("unknown principle", t, k) for t, ks in TEMPLATE_PRINCIPLES.items() for k in ks if k not in PRINCIPLES]
# G1 regression (1 Dec 2026): the repository's .gitignore hid build/, so the generator and tests were never committed
_here = _o.path.dirname(_o.path.abspath(__file__))
_git = subprocess.run(["git", "-C", _here, "ls-files", "."], capture_output=True, text=True)
if _git.returncode == 0:   # only inside a git checkout
    _tracked = set(_git.stdout.split())
    bad += [("not tracked by git", f) for f in ("build_tgov.py", "gen_all.py", "exports.py", "gen_catalog.py", "principles.py", "tgov_spec.py",
            "test_all.py", "test_tgov.py", "test_exports.py", "test_front_door.py", "kitlib.py") if f not in _tracked]
# C1 regression (1 Dec 2026, CodeQL): a list's custodian is decided by the source URL's host, not a substring of it
from kitlib import custodian
for _u, _want in [("https://www.gov.uk/guidance/x", "GOV.UK guidance owner (see source)"),
                  ("https://gov.uk.evil.example/x", "DAM capability playbooks maintainer"),
                  ("https://evil.example/?next=gov.uk", "DAM capability playbooks maintainer"),
                  ("https://cyberdudeuk.github.io/dcat-ap-uk/codelists.html#frequency", "DCAT-AP UK maintainer"),
                  ("https://evil.example/dcat-ap-uk/", "DAM capability playbooks maintainer"), ("", "DAM capability playbooks maintainer")]:
    if custodian(_u) != _want: bad.append(("custodian", _u, custodian(_u)))
print("structural faults:", len(bad), bad[:6]); sys.exit(1 if fails or bad else 0)
