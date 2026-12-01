"""catalog.json for the templates front door: every workbook, sheet and column, in route order, with handoffs and code lists."""
import json, sys, os, glob, csv, importlib
import os
DCAT_DIR = os.environ.get("DCAT_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "dcat-ap-uk"))
sys.path[:0] = ["specs", "."]
OUT = sys.argv[1]
wbs = []
for f in sorted(glob.glob("specs/spec_*.py")):
    name = os.path.basename(f)[5:-3]; S = importlib.import_module(os.path.basename(f)[:-3])
    fid = name.replace("_", "-")
    sheets = []
    for s in S.SHEETS:
        hw = S.HOW.get(s["name"]) if hasattr(S, "HOW") else None
        sheets.append(dict(name=s["name"], key=s["key"], purpose=s.get("purpose", ""), when=(hw[2] if hw else ""), who=(hw[3] if hw else ""),
                           columns=[dict(h=c["h"], ob=c["ob"], t=c["t"], lst=c.get("lst"), calc=c["ob"] == "CALC") for c in s["fields"]]))
    wbs.append(dict(id=fid, title=S.TITLE, file=f"{fid}.xlsx", ods=f"{fid}.ods", sheets=sheets, next=getattr(S, "NEXT_WORKBOOK", None),
                    exports=[e[0] for e in getattr(S, "EXPORTS", [])]))
codes = {}
for r in csv.DictReader(open(os.path.join(DCAT_DIR, "codelists.csv"), encoding="utf-8")):
    if r["codelist"] in ("access-rights", "security-classification", "personal-data", "licences", "frequency"):
        codes.setdefault(r["codelist"], []).append(dict(code=r["code"], label=r["label"], iri=r["iri"]))
json.dump(dict(version="0.1.0", as_of="2026-12-01", workbooks=wbs, codes=codes), open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(wbs), "workbooks", sum(len(w["sheets"]) for w in wbs), "sheets")
