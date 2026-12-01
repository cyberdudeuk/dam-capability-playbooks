"""Build the T-GOV-1 to T-GOV-5 governance workbook from tgov_spec.py.

Usage: python3 build_tgov.py OUT.xlsx PLAYBOOK_DATA_DIR
PLAYBOOK_DATA_DIR is the playbooks' published data folder (glossary.csv, requirements.csv).
"""
import csv, io, sys, re, datetime
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.formatting.rule import FormulaRule
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.comments import Comment
import os, importlib
def _rd(path, enc="utf-8"):
    """Read a whole text file and close it (CodeQL: file not always closed)."""
    with open(path, encoding=enc) as fh:
        return fh.read()


def _wr(path, text, enc="utf-8"):
    with open(path, "w", encoding=enc) as fh:
        fh.write(text)
S = importlib.import_module(os.environ.get('SPEC', 'tgov_spec'))
TITLE = getattr(S, 'TITLE', 'Data governance logs (T-GOV-1 to T-GOV-5)')
LOGO = os.environ.get('LOGO')
FRONT_DOOR = 'https://gds-dtx.github.io/data-asset-management-hub/playbooks/templates-kit/'
SHEETNAMES = {s['name'] for s in S.SHEETS}

OUT, DATA = sys.argv[1], Path(sys.argv[2])
VERSION, ASAT = "0.1.0", "01/12/2026"

F = "Arial"
NAVY, TEAL, GREY, PALE, EXBLUE = "1F3A5F", "2A6F7F", "E7E9EC", "F4F6F8", "EAF1FB"
thin = Side(style="thin", color="B7BDC5")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
def font(**k): return Font(name=F, **k)
def fill(c): return PatternFill("solid", fgColor=c)
WRAP = Alignment(wrap_text=True, vertical="top")

wb = Workbook()
start = wb.active; start.title = "Start here"

# ------------------------------------------------------------------ reference data
gloss = {r["id"]: r for r in csv.DictReader(io.StringIO(_rd(DATA / "glossary.csv")))}
reqs = list(csv.DictReader(io.StringIO(_rd(DATA / "requirements.csv"))))

def banner(ws, title, sub=None, width=10):
    ws.sheet_view.showGridLines = False
    ws["A1"] = f'=IF(\'Start here\'!$C$6="","",\'Start here\'!$C$6&" · ")&"{title}"'
    ws["A1"].font = font(bold=True, size=15, color="FFFFFF")
    for c in range(1, width + 1):
        ws.cell(row=1, column=c).fill = fill(NAVY)
    ws.row_dimensions[1].height = 28
    ws["A1"].alignment = Alignment(vertical="center")
    if sub:
        ws["A2"] = sub; ws["A2"].font = font(size=10, color="333333")
        ws["A2"].alignment = Alignment(vertical="top", wrap_text=True)
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(width, 6)); ws.row_dimensions[2].height = 30  # defect V5

from openpyxl.worksheet.hyperlink import Hyperlink
def link(cell, url, text=None):
    cell.value = text or url
    if url.startswith("#"):
        # defect L1 (link check, 1 Dec 2026): in-workbook jumps were written as external targets; use a location instead
        cell.hyperlink = Hyperlink(ref=cell.coordinate, location=url[1:], display=text)
    else:
        cell.hyperlink = url
    cell.font = font(color="1F5FAD", underline="single", size=10)

# ------------------------------------------------------------------ Lists sheet (named ranges)
L = wb.create_sheet("Lists")
banner(L, "Lists (controlled vocabularies)", "Every drop-down in the workbook reads from this sheet. Add values at the bottom of a list's own column, then extend its named range (Formulas > Name Manager).", 12)
# Each list is a registry entry (Taxonomy Oversight Group draft guidance on managing taxonomies, after the W3C registry process):
# scope and purpose, status, custodian, change policy and version are stated for every list.
L["A4"] = "List"; L["B4"] = "Provenance"; L["C4"] = "Scope and purpose"; L["D4"] = "Source"; L["E4"] = "Status"; L["F4"] = "Custodian"; L["G4"] = "Change policy"; L["H4"] = "Version"
for c in "ABCDEFGH": L[f"{c}4"].font = font(bold=True); L[f"{c}4"].fill = fill(GREY)
col0 = 10  # values start at column J
STATUS = {"V": "Published standard or code list", "PB": "Defined by the playbook template", "P": "Practitioner convention (unpublished source)", "O": "Workbook convention: candidate for endorsement", "K": "Unverified convention: check before relying on it"}
from kitlib import custodian  # C1: tested directly in test_all.py
CHANGE = "Add new values at the end and extend the named range. Never delete or reuse a value already in use: mark it deprecated instead. Published code lists change only through their custodian."
r = 5
NUMERIC = {"CadenceMonths", "Scale5"}
for i, (name, (vals, prov, desc, src)) in enumerate(S.LISTS.items()):
    L.cell(row=r, column=1, value=name).font = font(bold=True)
    L.cell(row=r, column=2, value=prov).font = font()
    L.cell(row=r, column=3, value=desc).font = font(size=9); L.cell(row=r, column=3).alignment = WRAP
    link(L.cell(row=r, column=4), src, "Source")
    for j, v in ((5, STATUS.get(prov, prov)), (6, custodian(src)), (7, CHANGE), (8, "0.1.0 (" + ASAT + ")")):
        c = L.cell(row=r, column=j, value=v); c.font = font(size=8); c.alignment = WRAP
    col = col0 + i
    L.cell(row=4, column=col, value=name).font = font(bold=True)
    L.cell(row=4, column=col).fill = fill(GREY)
    for j, v in enumerate(vals):
        c = L.cell(row=5 + j, column=col, value=int(v) if name in NUMERIC else v); c.font = font(size=10)
    letter = get_column_letter(col)
    wb.defined_names[name] = DefinedName(name, attr_text=f"Lists!${letter}$5:${letter}${4 + len(vals)}")
    L.column_dimensions[letter].width = max(12, min(34, max(len(str(v)) for v in vals) + 2))
    r += 1
for c_, w_ in zip("ABCDEFGHI", [18, 10, 48, 9, 22, 20, 40, 12, 3], strict=True): L.column_dimensions[c_].width = w_
for rr in range(5, r): L.row_dimensions[rr].height = 36
r += 1
L.cell(row=r, column=1, value="Scales used on the Risks sheet").font = font(bold=True, size=11); r += 1
for txt in ["Likelihood: 1 rare, 2 unlikely, 3 possible, 4 likely, 5 almost certain.",
            "Impact: 1 minimal, 2 minor, 3 moderate, 4 major, 5 severe.",
            "Rating from score (likelihood × impact): Low 1-7, Medium 8-14, High 15-25. This workbook's own banding (provenance O): if your organisation's risk policy uses other bands, change the Rating formula on the Risks sheet."]:
    L.cell(row=r, column=1, value=txt).font = font(size=10); r += 1
L.freeze_panes = "A5"

# ------------------------------------------------------------------ Requirements sheet
RQ = wb.create_sheet("Requirements")
banner(RQ, "DAM Policy requirements", "What each requirement code means, how strong it is and the exact GOV.UK section it comes from. The Exceptions sheet looks requirement text up from here.", 5)
hdr = ["Requirement", "Capability", "Strength", "What it says", "GOV.UK section"]
for j, h in enumerate(hdr, 1):
    c = RQ.cell(row=4, column=j, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(TEAL); c.border = BOX
CAPN = {"gov": "Governance", "cat": "Cataloguing", "dq": "Data quality"}
for i, q in enumerate(reqs):
    row = 5 + i
    vals = [q["id"], CAPN.get(q["capability"], q["capability"]), q["strength"], q["requirement"]]
    for j, v in enumerate(vals, 1):
        c = RQ.cell(row=row, column=j, value=v); c.font = font(size=10); c.alignment = WRAP; c.border = BOX
    link(RQ.cell(row=row, column=5), q["source_url"], "Open on GOV.UK"); RQ.cell(row=row, column=5).border = BOX
    RQ.row_dimensions[row].height = 48
last = 4 + len(reqs)
wb.defined_names["ReqID"] = DefinedName("ReqID", attr_text=f"Requirements!$A$5:$A${last}")
wb.defined_names["ReqText"] = DefinedName("ReqText", attr_text=f"Requirements!$D$5:$D${last}")
for col, w in zip("ABCDE", [12, 13, 10, 80, 16], strict=True): RQ.column_dimensions[col].width = w
RQ.freeze_panes = "A5"
tab = Table(displayName="Requirements", ref=f"A4:E{last}"); tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
RQ.add_table(tab)

# ------------------------------------------------------------------ log sheets
HEAD, EXR, FIRST = 7, 6, 8
STATUS_RED = ["Overdue", "Expired", "No owner", "No successor", "Duplicate", "Not logged", "Not found", "Check identifier", "No expiry", "No review date", "Late", "High"]
STATUS_AMBER = ["Due within", "Expires within", "Medium"]
STATUS_GREEN = ["In date", "Active", "Low"]
sheet_objs = {}

for sh in S.SHEETS:
    ws = wb.create_sheet(sh["name"]); sheet_objs[sh["name"]] = ws
    fields = sh["fields"]; n = len(fields)
    letters = {f["h"]: get_column_letter(i + 1) for i, f in enumerate(fields)}
    banner(ws, sh["title"], sh["purpose"], n)
    # links row
    page = S.PB + sh.get("page", "governance.html")
    link(ws["A3"], page + sh["anchor"], "Playbook template" if sh["anchor"] else "Related playbook page")  # defect V8: long labels overlapped in narrow columns
    link(ws["C3"], (page + sh["stage_anchor"]) if sh.get("ctx") is None else "#'How to fill in'!A1", (f"When: {sh['stage']}" if sh.get("ctx") is None else "When and why"))
    link(ws["E3"], "#'How to fill in'!A1", "Steps")
    link(ws["G3"], "#'Data dictionary'!A1", "Columns")
    link(ws["I3"], S.GLOSSARY, "Glossary")
    # handoff (front door request, 1 Dec 2026): every sheet says what comes next, so nobody has to work out the route
    i_sh = [x["name"] for x in S.SHEETS].index(sh["name"])
    if i_sh + 1 < len(S.SHEETS):
        nxt = S.SHEETS[i_sh + 1]["name"]; link(ws["K3"], f"#'{nxt}'!A1", f"Next: {nxt} >")
    elif getattr(S, "NEXT_WORKBOOK", None):
        nw = S.NEXT_WORKBOOK; link(ws["K3"], FRONT_DOOR + "#" + nw["title"], f"Done here? Next workbook: {nw['title'][3:].replace('-', ' ').title()} >")
        ws["K5"] = nw["carry"]; ws["K5"].font = font(size=8, italic=True, color="555555")
    else:
        link(ws["K3"], "#'Summary'!A1", "Done: check the Summary >")
    ws["K3"].font = font(bold=True, color="1F5FAD", underline="single", size=10)
    ws["A4"] = "Headings: dark = must fill in, mid = should fill in, light = optional (fold them away with the outline buttons above the column letters), grey = worked out for you. Select any cell to see what to put in it. Dates as DD/MM/YYYY. Name roles, not people."
    ws["A4"].font = font(size=9, italic=True, color="444444")
    ws["A5"] = "Example of a filled-in row (not counted in the Summary):"
    ws["A5"].font = font(size=9, bold=True, color="1F5FAD")
    last_row = FIRST + sh["rows"] - 1
    for i, f in enumerate(fields):
        col = i + 1; L_ = get_column_letter(col)
        ws.column_dimensions[L_].width = f.get("w", 16)
        calc = f["ob"] == "CALC"
        h = ws.cell(row=HEAD, column=col, value=f["h"])
        h.font = font(bold=True, color="FFFFFF" if not calc else "1F1F1F", size=10)
        ob = f["ob"]
        h.fill = fill({"M": TEAL, "R": "4E8F99", "O": "D6E4E7", "CALC": "C9CED6"}[ob])
        h.font = font(bold=True, color="FFFFFF" if ob in ("M", "R") else "1F1F1F", size=10)
        h.alignment = Alignment(wrap_text=True, vertical="center"); h.border = BOX
        if ob == "O": ws.column_dimensions[L_].outlineLevel = 1   # optional: can be folded away with the outline buttons
        # example row
        exv = f.get("ex", "")
        e = ws.cell(row=EXR, column=col)
        if calc:
            e.value = "(worked out)"
        elif f["t"] == "Date" and exv:
            e.value = datetime.datetime.strptime(exv, "%Y-%m-%d" if re.match(r"\d{4}-", exv) else "%d/%m/%Y"); e.number_format = "DD/MM/YYYY"
        elif f.get("lst") == "Scale5" and exv:
            e.value = int(exv)
        else:
            e.value = exv
        e.font = font(size=9, italic=True, color="1F5FAD"); e.fill = fill(EXBLUE); e.alignment = WRAP; e.border = BOX
        # body
        for rr in range(FIRST, last_row + 1):
            c = ws.cell(row=rr, column=col); c.border = BOX; c.font = font(size=10); c.alignment = WRAP
            if calc:
                c.value = re.sub(r"\{c:([^}]+)\}", lambda m, L=letters: L[m.group(1)], f["f"]).replace("{r}", str(rr))
                c.fill = fill(PALE); c.font = font(size=10, color="333333")
            if f["t"] == "Date": c.number_format = "DD/MM/YYYY"
        for ph, vals in (sh.get("prefill") or {}).items():   # rows filled from the source (for example the 11 principles)
            if f["h"] == ph:
                for k, v in enumerate(vals): ws.cell(row=FIRST + k, column=col, value=v).font = font(size=10, color="333333")
        if i == 0 and sh["idp"]:
            for k, rr in enumerate(range(FIRST, last_row + 1), 1):
                ws.cell(row=rr, column=1, value=f"{sh['idp']}{k:03d}").font = font(size=10, color="555555")
        # validation and prompts (not on calculated columns)
        if not calc:
            rng = f"{L_}{FIRST}:{L_}{last_row}"
            title = f["h"][:32]
            prompt = (f.get("tip") or "")[:255]
            if f.get("lst"):
                dv = DataValidation(type="list", formula1=f"={f['lst']}", allow_blank=True)
                if f.get("strict"):
                    dv.errorStyle = "stop"; dv.error = "Pick a value from the list."
                else:
                    dv.errorStyle = "warning"; dv.error = "This is not on the list. Keep it if it is your organisation's own term."
                dv.errorTitle = "Check this value"
            elif f["t"] == "Date":
                dv = DataValidation(type="date", operator="between", formula1="DATE(2000,1,1)", formula2="DATE(2100,12,31)", allow_blank=True)
                dv.errorStyle = "stop"; dv.errorTitle = "Date needed"; dv.error = "Type a date as DD/MM/YYYY."
                if f["h"] == "Expiry date":
                    s_ = letters["Start date"]
                    dv = DataValidation(type="custom", formula1=f"=AND(ISNUMBER({L_}{FIRST}),{L_}{FIRST}>{s_}{FIRST})", allow_blank=True)
                    dv.errorStyle = "stop"; dv.errorTitle = "Check the expiry date"; dv.error = "Type a date as DD/MM/YYYY, after the start date."
            else:
                dv = DataValidation(type=None, allow_blank=True)
            dv.showInputMessage = True; dv.promptTitle = title; dv.prompt = prompt
            dv.showErrorMessage = f.get("lst") is not None or f["t"] == "Date"
            ws.add_data_validation(dv); dv.add(rng)
        # header note with definition, glossary term and DCAT-AP UK property
        note = f["d"]
        if f.get("g"): note += f"\nGlossary: {f['g']}"
        if f.get("dc"): note += f"\nDCAT-AP UK: {f['dc'][0]}"
        note += f"\nOrigin: {dict(PB='DAM playbook field', SPLIT='split from a playbook field', ADD='added by this workbook (proposal)', CALC='calculated')[f['o']]}"
        h.comment = Comment(note, "DAM playbooks"); h.comment.width = 300; h.comment.height = 120
        # status colours
        if calc:
            rng = f"{L_}{FIRST}:{L_}{last_row}"
            for words, colr in ((STATUS_RED, "F8D7DA"), (STATUS_AMBER, "FFF3CD"), (STATUS_GREEN, "D4EDDA")):
                cond = "OR(" + ",".join(f'ISNUMBER(SEARCH("{w}",{L_}{FIRST}))' for w in words) + ")"
                ws.conditional_formatting.add(rng, FormulaRule(formula=[cond], fill=fill(colr)))
    ws.row_dimensions[HEAD].height = 44; ws.row_dimensions[EXR].height = 42
    ws.freeze_panes = ws.cell(row=FIRST, column=2)
    t = Table(displayName=re.sub(r"[^A-Za-z0-9]", "_", sh["name"]), ref=f"A{HEAD}:{get_column_letter(n)}{last_row}")
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
    ws.add_table(t)
    ws.print_options.gridLines = False
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{HEAD}:{HEAD}"
    ws.oddFooter.left.text = "&A · page &P of &N"; ws.oddFooter.right.text = "Template v" + VERSION + " · prototype, not official guidance"

# ------------------------------------------------------------------ exports for the person's own tools
import exports as X
EXPORT_SHEETS = []
for kind, src in getattr(S, "EXPORTS", []):
    if kind == "catalogue": EXPORT_SHEETS += [X.catalogue(wb, src, font, fill, BOX, WRAP, link, banner).title, "Tool crosswalk"]
    if kind == "tasks": EXPORT_SHEETS.append(X.tasks(wb, src, font, fill, BOX, WRAP, link, banner).title)

# ------------------------------------------------------------------ Summary
SM = wb.create_sheet("Summary", 1)
banner(SM, "Summary and measures", "Worked out from the logs every time the workbook recalculates. Targets are the governance playbook's measures. Use these in board papers and as evidence for the annual return.", 6)
cols = ["Measure", "Value", "Target", "Status", "Where it comes from", "Why it matters"]
for j, h in enumerate(cols, 1):
    c = SM.cell(row=4, column=j, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(TEAL); c.border = BOX
O, X, D3, RK, IS, AC, DP, CH = "'T-GOV-2 Ownership'", "'T-GOV-4 Exceptions'", "'T-GOV-3 Decisions'", "'T-GOV-5 Risks'", "'T-GOV-5 Issues'", "'T-GOV-5 Actions'", "'T-GOV-5 Dependencies'", "'T-GOV-1 Charter'"
def c_(sheet, header, rows=200):
    found = [s for s in S.SHEETS if s["name"] == sheet.strip("'")]
    if not found: return "MISSING"  # measure is dropped below when its sheet is not in this workbook
    sh = found[0]
    i = [f["h"] for f in sh["fields"]].index(header)
    Lt = get_column_letter(i + 1)
    return f"{sheet}!${Lt}${FIRST}:${Lt}${FIRST + sh['rows'] - 1}"
assets = f'COUNTIF({c_(O,"Asset identifier")},"?*")'
M = [
 ("Critical data assets in the register", f"={assets}", "", "", ("Ownership", "#'T-GOV-2 Ownership'!A1"), "The denominator for the ownership measures.", None),
 ("Critical data assets with a named owner", f'=IF({assets}=0,"",COUNTIFS({c_(O,"Asset identifier")},"?*",{c_(O,"Data owner (role)")},"?*")/{assets})', 1, "pct", ("Ownership", "#'T-GOV-2 Ownership'!A1"), "DAM-R05: every identified asset has a named data owner.", "0%"),
 ("Owners with a named successor", f'=IF({assets}=0,"",COUNTIFS({c_(O,"Asset identifier")},"?*",{c_(O,"Successor (role)")},"?*")/{assets})', 1, "pct", ("Ownership", "#'T-GOV-2 Ownership'!A1"), "DAM-R10: a successor is ready when an owner leaves.", "0%"),
 ("Ownership entries past their review date", f'=COUNTIF({c_(O,"Review status")},"Overdue")', 0, "zero", ("Ownership", "#'T-GOV-2 Ownership'!A1"), "DAM-R04: review metadata every year.", "0"),
 ("Longer retention not logged as an exception", f'=COUNTIF({c_(O,"Longer retention logged as exception")},"Not logged")', 0, "zero", ("Ownership", "#'T-GOV-2 Ownership'!A1"), "The playbook asks for longer retention to be logged in the exception register.", "0"),
 ("Duplicate asset identifiers", f'=COUNTIF({c_(O,"Duplicate identifier")},"Duplicate")', 0, "zero", ("Ownership", "#'T-GOV-2 Ownership'!A1"), "One row per asset; returns must not count an asset twice.", "0"),
 ("Charters past their review date", f'=COUNTIF({c_(CH,"Review status")},"Overdue")', 0, "zero", ("Charter", "#'T-GOV-1 Charter'!A1"), "Playbook measure: policies with an owner and an in-date review.", "0"),
 ("Decisions logged", f'=COUNTIF({c_(D3,"Decision")},"?*")', "", "", ("Decisions", "#'T-GOV-3 Decisions'!A1"), "Evidence that decisions are made on the record.", None),
 ("Days since the last decision was logged", f'=IF(COUNT({c_(D3,"Date")})=0,"",TODAY()-MAX({c_(D3,"Date")}))', 90, "max", ("Decisions", "#'T-GOV-3 Decisions'!A1"), "Playbook tip: an empty decision log after three months is a warning, not efficiency.", "0"),
 ("Open exceptions", f'=COUNTIF({c_(X,"Status")},"Active")+COUNTIF({c_(X,"Status")},"Expires within 30 days")+COUNTIF({c_(X,"Status")},"Expired: review now")+COUNTIF({c_(X,"Status")},"No expiry: add one")', "", "", ("Exceptions", "#'T-GOV-4 Exceptions'!A1"), "Deviations from policy currently in force.", None),
 ("Open exceptions past their expiry date", f'=COUNTIF({c_(X,"Status")},"Expired: review now")', 0, "zero", ("Exceptions", "#'T-GOV-4 Exceptions'!A1"), "Playbook measure, target 0.", "0"),
 ("Exceptions with no expiry date", f'=COUNTIF({c_(X,"Status")},"No expiry: add one")', 0, "zero", ("Exceptions", "#'T-GOV-4 Exceptions'!A1"), "An exception without an expiry is an undocumented policy change.", "0"),
 ("Open high-rated risks", f'=COUNTIFS({c_(RK,"Rating")},"High",{c_(RK,"Status")},"Open")', "", "", ("Risks", "#'T-GOV-5 Risks'!A1"), "Risks to bring to the board.", None),
 ("Open risks past their review date", f'=COUNTIF({c_(RK,"Review overdue")},"Overdue")', 0, "zero", ("Risks", "#'T-GOV-5 Risks'!A1"), "Keeps the risk log current.", "0"),
 ("Open critical or high issues", f'=COUNTIFS({c_(IS,"Priority")},"Critical",{c_(IS,"Status")},"<>Resolved",{c_(IS,"Status")},"<>Closed")+COUNTIFS({c_(IS,"Priority")},"High",{c_(IS,"Status")},"<>Resolved",{c_(IS,"Status")},"<>Closed")', "", "", ("Issues", "#'T-GOV-5 Issues'!A1"), "Issues framework: critical issues need action immediately.", None),
 ("Issues past their target date", f'=COUNTIF({c_(IS,"Overdue")},"Overdue")', 0, "zero", ("Issues", "#'T-GOV-5 Issues'!A1"), "", "0"),
 ("Actions past their due date", f'=COUNTIF({c_(AC,"Overdue")},"Overdue")', 0, "zero", ("Actions", "#'T-GOV-5 Actions'!A1"), "", "0"),
 ("Late dependencies", f'=COUNTIF({c_(DP,"Flag")},"Late")', 0, "zero", ("Dependencies", "#'T-GOV-5 Dependencies'!A1"), "Who you need to chase.", "0"),
]
TG = {"Ownership": "T-GOV-2 Ownership", "Charter": "T-GOV-1 Charter", "Decisions": "T-GOV-3 Decisions", "Exceptions": "T-GOV-4 Exceptions",
      "Risks": "T-GOV-5 Risks", "Issues": "T-GOV-5 Issues", "Actions": "T-GOV-5 Actions", "Dependencies": "T-GOV-5 Dependencies"}
M = [m for m in M if TG.get(m[4][0]) in SHEETNAMES]
for sh in S.SHEETS:
    if sh["name"] in TG.values(): continue
    key = next((f for f in sh["fields"] if f["ob"] != "CALC" and not (sh["idp"] and f is sh["fields"][0])), sh["fields"][0])
    M.append((f"Entries on {sh['name']}", f'=COUNTIF({c_("\'" + sh["name"] + "\'", key["h"])},"?*")', "", "", (sh["name"][8:] or sh["name"], f"#'{sh['name']}'!A1"), f"Rows with '{key['h']}' filled in.", None))
    for f in sh["fields"]:
        if f["ob"] == "CALC" and f["h"].startswith(("Asset in", "Rule found", "Found in")):
            M.append((f"{sh['name']}: {f['h'].lower()}: not found", f'=COUNTIF({c_("\'" + sh["name"] + "\'", f["h"])},"Not found")', 0, "zero", (sh["name"][8:] or sh["name"], f"#'{sh['name']}'!A1"), "Cross-references that point to nothing.", "0"))
for i, (m, fml, tgt, kind, src, why, _fmt) in enumerate(M):
    r = 5 + i
    SM.cell(row=r, column=1, value=m).font = font(size=10)
    v = SM.cell(row=r, column=2, value=fml); v.font = font(size=11, bold=True)
    if kind == "pct": v.number_format = "0%"
    t = SM.cell(row=r, column=3, value=tgt); t.font = font(size=10)
    if kind == "pct": t.number_format = "0%"
    if kind == "max": t.value = 90; SM.cell(row=r, column=3).number_format = '"at most "0'
    if kind:
        cond = {"pct": f'IF(B{r}="","",IF(B{r}>=C{r},"Met","Not met"))',
                "zero": f'IF(B{r}="","",IF(B{r}<=C{r},"Met","Not met"))',
                "max": f'IF(B{r}="","No decisions yet",IF(B{r}<=C{r},"Met","Not met"))'}[kind]
        SM.cell(row=r, column=4, value="=" + cond)
    link(SM.cell(row=r, column=5), src[1], src[0])
    SM.cell(row=r, column=6, value=why).font = font(size=9)
    for j in range(1, 7):
        SM.cell(row=r, column=j).border = BOX; SM.cell(row=r, column=j).alignment = WRAP
lastm = 4 + len(M)
SM.conditional_formatting.add(f"D5:D{lastm}", FormulaRule(formula=['$D5="Not met"'], fill=fill("F8D7DA")))
SM.conditional_formatting.add(f"D5:D{lastm}", FormulaRule(formula=['$D5="Met"'], fill=fill("D4EDDA")))
for col, w in zip("ABCDEF", [44, 10, 11, 12, 14, 60], strict=True): SM.column_dimensions[col].width = w
SM.cell(row=lastm + 2, column=1, value="Status uses text as well as colour, so it reads the same in greyscale and with a screen reader.").font = font(size=9, italic=True)
link(SM.cell(row=lastm + 3, column=1), S.GOV + "#measures", "Measures in the governance playbook")

# ------------------------------------------------------------------ How to fill in
HT = wb.create_sheet("How to fill in", 2)
banner(HT, "How to fill in each sheet", "What each template is, why you need it, when to fill it in, who does it and the steps. The playbook's Governance page gives the wider method; these steps are for the sheet itself.", 8)
cols = ["Sheet", "What it is", "Why you need it", "When", "Who (from the playbook's RACI)", "Step by step", "Playbook", "Requirements it evidences"]
from principles import principles_for   # R-17: Data Management Best Practice Guidance principles
_tid = lambda n: n.split()[0] if n.startswith("T-") else ""
HAS_PR = any(principles_for(_tid(s["name"])) for s in S.SHEETS)
if HAS_PR: cols.append("Best-practice principles it evidences")
for j, h in enumerate(cols, 1):
    c = HT.cell(row=4, column=j, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(TEAL); c.border = BOX; c.alignment = WRAP
HOW = {
 "T-GOV-1 Charter": ("A one-page statement of a governance body's purpose, scope, authority, membership, decision rights and review cadence.",
   "Everything else in data governance operates under it. Without a charter, nobody can say who may decide what, and decisions are challenged or ignored.",
   "Mandate step: at the start of DAM Policy adoption, when a new governance need arises, and at the annual refresh.",
   "Accountable: chief data officer. Responsible: data governance board and lead policy coordinator. Consulted: data owners, data protection officer.",
   ["Confirm the sponsor (CDO, SIRO or equivalent) and type their post in 'Authority and sponsor'.",
    "Name the body, then write its purpose in one or two plain sentences.",
    "Write what is in scope and what is excluded. Start narrow, with critical data assets.",
    "List the member posts, separated by semicolons.",
    "Write what the body may decide and what it must escalate. Use the governance layers table on the playbook page.",
    "Pick the review cadence from the drop-down.",
    "When it is approved, record who signed it off (role) and the date. 'Next review due' fills itself in.",
    "Log the approval as a decision on the Decisions sheet, and publish the charter to everyone found during scoping."],
   "#T-GOV-1", "DAM-R08, DAM-R14"),
 "T-GOV-2 Ownership": ("A register with one row per critical data asset: its owner, information asset owner, steward, custodian, successor, review date and retention.",
   "The policy requires a named data owner for every identified asset (DAM-R05), a chosen ownership option (DAM-R09) and a successor when an owner leaves (DAM-R10). The register is also the source for the owner fields of the catalogue record and the return.",
   "Assign step: once policies are adopted and critical assets are identified; then every time a role holder changes, and at least once a year.",
   "Accountable: chief data officer. Responsible: lead policy coordinator, data owners, data stewards. Consulted: information asset owner, data custodian, governance board.",
   ["Copy each critical data asset's identifier and title from your data catalogue. One row per asset; the Duplicate column warns you if you repeat one.",
    "Pick the ownership option your organisation decided (log that decision on the Decisions sheet).",
    "Type the post titles of the data owner, information asset owner, steward and custodian. Pick from the list or type your own post titles.",
    "Name a successor post for every owner. The 'Owner and successor named' column shows any gaps.",
    "Add the effective date, whether training is done, and the next review date (within a year).",
    "Add the retention schedule reference, the period in your schedule's words, the disposal action and the retention review date.",
    "If the data is kept longer than the schedule allows, record who approved it and log an exception with this asset's identifier. The register checks you did.",
    "Copy the role posts into the catalogue record (DCAT-AP UK qualifiedAttribution) so the catalogue and the register agree."],
   "#T-GOV-2", "DAM-R04, DAM-R05, DAM-R09, DAM-R10"),
 "T-GOV-3 Decisions": ("A running log of governance decisions: what, who, why, which assets and what would prompt a review.",
   "It makes decisions visible and traceable, and it is the evidence the annual return and assurance reviews ask for. An empty log after three months means decisions are being made off the record.",
   "Operate step: whenever the board, an owner or a forum makes a governance decision; from the first decision on the ownership option onwards.",
   "Accountable: data governance board. Responsible: data owners and stewards. Consulted: custodian, data quality lead, data protection officer.",
   ["Use the next empty row: the Decision ID is already there.",
    "Type the date and the decision in one sentence.",
    "Pick or type who decided.",
    "Write the rationale: the options and why this one.",
    "List the asset identifiers affected, separated by commas, or write 'All'. The last column checks the first one is in the register.",
    "Write the review trigger: an event or date.",
    "Turn any follow-up into a row on the Actions sheet, with 'Decision' and this ID as its source."],
   "#T-GOV-3", "DAM-R05, DAM-R08, DAM-R09"),
 "T-GOV-4 Exceptions": ("A register of approved, time-limited deviations from policy, each with an owner, an expiry date and who accepted the risk.",
   "It keeps deviations honest: each one is owned, has an end date and is reviewed. An exception without an expiry date is an undocumented policy change.",
   "Operate step: whenever something cannot meet a requirement for now, including keeping data longer than its retention schedule allows.",
   "Accountable: data governance board. Responsible: data owners and stewards. Consulted: data protection officer.",
   ["Use the next empty row: the Exception ID is already there.",
    "Pick the requirement not being met (DAM-R01 to R16). The last column shows what that requirement says.",
    "List the asset identifiers affected.",
    "Write the rationale and what is being done in the meantime.",
    "Type the owner post and the post that accepted the risk. Above an owner's authority, the board accepts it.",
    "Type the start and expiry dates. The expiry must be after the start.",
    "Watch the Status column: review anything expiring within 30 days and record the outcome."],
   "#T-GOV-4", "Supports DAM-R05 and any requirement deviated from"),
 "T-GOV-5 Risks": ("Things that might happen and would harm the assets or the work.", "To see trouble early and bring the biggest risks to the board.",
   "Operate step: from the start of the work; review at each board meeting.", "Responsible: data owners and stewards. Accountable: governance board.",
   ["Describe the risk, its cause and its effect.", "Pick likelihood and impact (1 to 5). Score and rating are worked out.", "Name the owner post, pick a response and a status, and set a review date.", "If it happens, set the status to 'Became an issue' and add it on the Issues sheet."],
   "#T-GOV-5", "Supports DAM-R03 and DAM-R08 (assurance evidence)"),
 "T-GOV-5 Assumptions": ("Things the work relies on being true.", "Untested assumptions are hidden risks.", "Operate step: when planning, and whenever something is taken on trust.", "Responsible: the post that will test it.",
   ["Write the assumption and why you believe it.", "Write how and when you will test it.", "Update the status after the test. If it is proved wrong, add an issue."], "#T-GOV-5", ""),
 "T-GOV-5 Issues": ("Problems happening now, including data quality issues from the DQAP.", "To fix what is wrong, in priority order.", "Operate step: as soon as a problem is found.", "Responsible: data stewards and owners. Consulted: data quality lead.",
   ["Describe the issue and its impact.", "Pick a priority. For data quality issues, use the issues framework (DAM-R15).", "Name the owner post, the action and the target date.", "Keep the status current; the Overdue column flags late issues."], "#T-GOV-5", "DAM-R06, DAM-R15"),
 "T-GOV-5 Dependencies": ("Things you need from others, by when.", "So you know who to chase before it becomes late.", "Operate step: when the plan relies on another team.", "Responsible: the post chasing it.",
   ["Write who you depend on and for what.", "Type the date you need it by.", "Keep the status current; the Flag column shows late ones and those due within 14 days."], "#T-GOV-5", ""),
 "T-GOV-5 Actions": ("Things to be done, with an owner and a due date.", "So decisions, issues and meetings turn into work that gets done.", "Operate step: after every board meeting, decision or issue.", "Responsible: the post doing it.",
   ["Write the action starting with a verb.", "Pick where it came from and give the reference (for example DEC-001). The last column checks the reference exists.", "Name the owner post and the due date.", "Keep the status current; the Overdue column flags late ones."], "#T-GOV-5", ""),
}
HOW.update({k: v for k, v in getattr(S, "HOW", {}).items()})
HOW = {k: v for k, v in HOW.items() if k in SHEETNAMES}
r = 5
for name, (what, why, when, who, steps, anchor, req, *pg) in HOW.items():
    link(HT.cell(row=r, column=1), f"#'{name}'!A1", name)
    for j, v in enumerate([what, why, when, who, "\n".join(f"{k}. {s}" for k, s in enumerate(steps, 1))], 2):
        c = HT.cell(row=r, column=j, value=v); c.font = font(size=10)
    link(HT.cell(row=r, column=7), S.PB + (pg[0] if pg else "governance.html") + anchor, "Open")
    HT.cell(row=r, column=8, value=req).font = font(size=10)
    if HAS_PR: HT.cell(row=r, column=9, value=principles_for(_tid(name))).font = font(size=10)
    for j in range(1, 9 + HAS_PR):
        HT.cell(row=r, column=j).alignment = WRAP; HT.cell(row=r, column=j).border = BOX
    HT.row_dimensions[r].height = max(90, 15 * (len(steps) * 2 + 1))
    r += 1
for col, w in zip("ABCDEFGHI", [20, 30, 34, 26, 26, 64, 9, 16, 34], strict=True): HT.column_dimensions[col].width = w
HT.freeze_panes = "B5"

# ------------------------------------------------------------------ Data dictionary
DD = wb.create_sheet("Data dictionary")
banner(DD, "Data dictionary", "Every column in every sheet: what it means, its type and format, whether it must be filled in, the allowed values, an example, and where it links to the glossary and DCAT-AP UK.", 15)
cols = ["Sheet", "Column", "Origin", "Definition", "Data type", "Format", "Obligation", "Allowed values (list)", "Example", "How to fill it in",
        "Glossary term", "Glossary definition (looked up)", "DCAT-AP UK property", "DCAT-AP UK link", "Template in playbook"]
for j, h in enumerate(cols, 1):
    c = DD.cell(row=4, column=j, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(TEAL); c.border = BOX; c.alignment = WRAP
OB = {"M": "Must", "R": "Recommended", "O": "Optional", "CALC": "Calculated"}
ORIG = dict(PB="Playbook", SPLIT="Split from playbook field", ADD="Added (proposal)", CALC="Calculated")
FMT = {"Date": "DD/MM/YYYY (ISO 8601 in exports)", "Text": "Plain English", "List": "One value from the list", "Number": "Whole number"}
r = 5
for sh in S.SHEETS:
    for f in sh["fields"]:
        vals = [sh["name"], f["h"], ORIG[f["o"]], f["d"], "Date" if f["t"] == "Date" else ("Number" if f["t"] == "Number" else "Text"),
                FMT.get(f["t"], ""), OB[f["ob"]], f.get("lst", ""), f.get("ex", ""), f.get("tip", "") if f["ob"] != "CALC" else "Worked out; do not type.",
                f.get("g", "")]
        for j, v in enumerate(vals, 1):
            DD.cell(row=r, column=j, value=v)
        DD.cell(row=r, column=12, value=f'=IF(K{r}="","",IFERROR(INDEX(Glossary!$D$5:$D$60,MATCH(K{r},Glossary!$A$5:$A$60,0)),"Not in glossary yet"))')
        if f.get("dc"):
            DD.cell(row=r, column=13, value=f["dc"][0]); link(DD.cell(row=r, column=14), f["dc"][1], "Open")
        link(DD.cell(row=r, column=15), S.PB + sh.get("page", "governance.html") + sh["anchor"], sh["key"])
        for j in range(1, 16):
            c = DD.cell(row=r, column=j); c.border = BOX; c.alignment = WRAP
            if j not in (14, 15): c.font = font(size=9)
        r += 1
for col, w in zip("ABCDEFGHIJKLMNO", [18, 24, 14, 36, 9, 16, 11, 16, 22, 40, 18, 40, 24, 8, 10], strict=True): DD.column_dimensions[col].width = w
DD.freeze_panes = "C5"
DD.auto_filter.ref = f"A4:O{r - 1}"

# ------------------------------------------------------------------ Glossary
GL = wb.create_sheet("Glossary")
banner(GL, "Glossary and thesaurus", "Terms used in this workbook, with other names they go by (thesaurus) and their broader term (taxonomy). Definitions are the DAM playbooks' own; the unified glossary is in the Hub.", 6)
cols = ["Term", "Also called", "Broader term", "Definition", "Provenance", "Where to read more"]
for j, h in enumerate(cols, 1):
    c = GL.cell(row=4, column=j, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(TEAL); c.border = BOX
used_terms = {f.get("g") for sh in S.SHEETS for f in sh["fields"] if f.get("g")}
rows = []
for tid in S.GLOSSARY_TERMS:
    g = gloss[tid]; rows.append((g["term"], g["alt_labels"], gloss[g["broader"]]["term"] if g["broader"] in gloss else g["broader"], g["definition"], g["provenance"]))
missing = used_terms - {x[0] for x in rows}
assert not missing, f"glossary terms used by fields but not defined: {missing}"
rows.sort(key=lambda x: x[0].lower())
for i, row in enumerate(rows):
    rr = 5 + i
    for j, v in enumerate(row, 1):
        c = GL.cell(row=rr, column=j, value=v); c.font = font(size=10); c.alignment = WRAP; c.border = BOX
    link(GL.cell(row=rr, column=6), S.GLOSSARY, "Hub glossary"); GL.cell(row=rr, column=6).border = BOX
for col, w in zip("ABCDEF", [26, 26, 20, 70, 11, 14], strict=True): GL.column_dimensions[col].width = w
gr = 6 + len(rows)
GL.cell(row=gr, column=1, value="Provenance: V verified against the primary source · P practitioner material from cross-government playbooks not yet published · O the playbook's own synthesis · K general knowledge, not checked in this release.").font = font(size=9, italic=True)
link(GL.cell(row=gr + 1, column=1), S.PB_GLOSSARY_CSV, "Download the playbooks' full glossary (CSV)")
GL.freeze_panes = "B5"

# ------------------------------------------------------------------ Version history
VH = wb.create_sheet("Version history")
banner(VH, "Version history", "Two parts: your own copy (fill in), and the template itself (do not change).", 6)
VH["A4"] = "Your copy"; VH["A4"].font = font(bold=True, size=12)
for i, (k, v) in enumerate([("Document name", ""), ("Owner (role)", ""), ("Current version", '=IF(COUNTA(A11:A60)=0,"",INDEX(A11:A60,COUNTA(A11:A60)))'), ("Last changed", '=IF(COUNT(B11:B60)=0,"",MAX(B11:B60))')]):
    VH.cell(row=5 + i, column=1, value=k).font = font(bold=True, size=10)
    c = VH.cell(row=5 + i, column=2, value=v); c.border = BOX; c.font = font(size=10)
    if k == "Last changed": c.number_format = "DD/MM/YYYY"
    if v.startswith("="): c.fill = fill(PALE)
hdr = ["Version", "Date", "Changed by (role)", "What changed", "Approved by (role)"]
for j, h in enumerate(hdr, 1):
    c = VH.cell(row=10, column=j, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(TEAL); c.border = BOX
for rr in range(11, 61):
    for j in range(1, 6):
        c = VH.cell(row=rr, column=j); c.border = BOX; c.font = font(size=10)
    VH.cell(row=rr, column=2).number_format = "DD/MM/YYYY"
dvv = DataValidation(type="date", operator="between", formula1="DATE(2000,1,1)", formula2="DATE(2100,12,31)", allow_blank=True)
dvv.error = "Type a date as DD/MM/YYYY."; dvv.showErrorMessage = True; VH.add_data_validation(dvv); dvv.add("B11:B60")
dvp = DataValidation(type=None, allow_blank=True); dvp.showInputMessage = True; dvp.promptTitle = "Version"; dvp.prompt = "Use 0.1, 0.2 for drafts and 1.0 for the first approved version. Add a new row for every change; the current version is shown above."
VH.add_data_validation(dvp); dvp.add("A11:A60")
VH["A63"] = "The template"; VH["A63"].font = font(bold=True, size=12)
tpl = [("Template", TITLE), ("Template version", VERSION), ("Built", ASAT),
       ("Built from", "DAM capability playbooks 1.16.0 (" + ", ".join(sorted({s["key"] for s in S.SHEETS})) + "), as published in the Data Asset Management Hub"),
       ("Review input", "Project Compass pilot team review of the templates, 30 November 2026"),
       ("Status", "Draft for review. Proposed additions are marked 'Added (proposal)' in the Data dictionary until they are folded into the playbooks.")]
for i, (k, v) in enumerate(tpl):
    VH.cell(row=64 + i, column=1, value=k).font = font(bold=True, size=10)
    VH.cell(row=64 + i, column=2, value=v).font = font(size=10)
for col, w in zip("ABCDE", [20, 22, 22, 60, 22], strict=True): VH.column_dimensions[col].width = w

# ------------------------------------------------------------------ Start here
ST = start
banner(ST, TITLE, None, 8)
ST["A1"] = '=IF($C$6="","",$C$6&" · ")&"' + TITLE + '"'
ST["A2"] = "Templates from the DAM capability playbooks, with drop-downs, checks and a summary that works itself out."
ST["A2"].font = font(size=11, color="333333"); ST.merge_cells("A2:H2")  # defect V2: subtitle wrapped in column A
ST["A4"] = "Fill in first"; ST["A4"].font = font(bold=True, size=12)
ST["A6"] = "Your organisation"; ST["A6"].font = font(bold=True)
ST["C6"].border = BOX; ST["C6"].fill = fill("FFFFFF")
dvo = DataValidation(type=None, allow_blank=True); dvo.showInputMessage = True; dvo.promptTitle = "Your organisation"; dvo.prompt = "Type your organisation's name. It appears at the top of every sheet."
ST.add_data_validation(dvo); dvo.add("C6")
ST["A7"] = "Current version of your copy"; ST["A7"].font = font(bold=True); ST["C7"] = "='Version history'!B7"; ST["C7"].fill = fill(PALE)
ST["A9"] = "How to use this workbook"; ST["A9"].font = font(bold=True, size=12)
steps = ["Type your organisation's name above, and your document name on the Version history sheet.",
         ("Start with the Charter sheet (T-GOV-1), then the Ownership register (T-GOV-2). The governance playbook's five steps say when each sheet is needed." if "T-GOV-1 Charter" in SHEETNAMES else "Open How to fill in: it says when each sheet is needed, in the order of the playbook's steps, and who fills it in."),
         ("Use the logs (Decisions, Exceptions, Risks, Assumptions, Issues, Dependencies, Actions) day to day. IDs are filled in for you; use the next empty row." if "T-GOV-3 Decisions" in SHEETNAMES else "Use the next empty row on each sheet. Where an ID column exists, IDs are filled in for you."),
         "Select any cell to see what to put in it. Pick from the drop-downs. Grey columns are worked out for you.",
         "Open the Summary for the measures, and use it in board papers and as evidence for the annual return.",
         "Before sharing outside your organisation, delete the 'name, working copy only' column and check no names or email addresses remain: published copies name roles only."]
for i, s in enumerate(steps):
    ST.cell(row=10 + i, column=1, value=i + 1).font = font(bold=True, color=TEAL)
    c = ST.cell(row=10 + i, column=2, value=s); c.font = font(size=10); c.alignment = WRAP
    ST.merge_cells(start_row=10 + i, start_column=2, end_row=10 + i, end_column=8); ST.row_dimensions[10 + i].height = 30
r = 17
# Your route: the sheets in the order the playbook's steps use them (the person's mental model: what do I do first?)
ST.cell(row=r, column=1, value="Your route: fill the sheets in this order").font = font(bold=True, size=12); ST.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8); r += 1  # defect V7
for j, h in ((1, "Step"), (2, "Sheet"), (4, "When"), (7, "Who")):
    c = ST.cell(row=r, column=j, value=h); c.font = font(bold=True, color="FFFFFF", size=10); c.fill = fill(TEAL)
for j in (3, 5, 6, 8): ST.cell(row=r, column=j).fill = fill(TEAL)
ST.cell(row=r, column=3).value = None; r += 1
for n, sh in enumerate(S.SHEETS, 1):
    hw = HOW.get(sh["name"]) or ()
    ST.cell(row=r, column=1, value=n).font = font(bold=True, color=TEAL); ST.cell(row=r, column=1).alignment = Alignment(horizontal="left", vertical="top")
    link(ST.cell(row=r, column=2), f"#'{sh['name']}'!A1", sh["name"])
    ST.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
    c = ST.cell(row=r, column=4, value=(hw[2] if len(hw) > 2 else "")); c.font = font(size=9); ST.merge_cells(start_row=r, start_column=4, end_row=r, end_column=6)
    c = ST.cell(row=r, column=7, value=(hw[3] if len(hw) > 3 else "")); c.font = font(size=9); ST.merge_cells(start_row=r, start_column=7, end_row=r, end_column=8)
    ST.row_dimensions[r].height = 44; r += 1
r += 1
ST.cell(row=r, column=1, value="Also in this workbook").font = font(bold=True, size=12); r += 1
index = [("Summary", "Measures worked out from your entries"), ("How to fill in", "What, why, when, who and step-by-step for each sheet")] + \
        [(x, "Your entries laid out for import into the tool you use") for x in EXPORT_SHEETS if x != "Tool crosswalk"] + \
        [("Data dictionary", "Every column defined, with glossary and DCAT-AP UK links"), ("Glossary", "Terms, other names and broader terms"),
         ("Requirements", "DAM Policy requirements DAM-R01 to R16, linked to GOV.UK"), ("Version history", "Your copy's versions, and the template's"), ("Lists", "The values behind every drop-down")]
for nm, desc in index:
    link(ST.cell(row=r, column=1), f"#'{nm}'!A1", nm)
    c = ST.cell(row=r, column=3, value=desc); c.font = font(size=10); c.alignment = WRAP
    ST.merge_cells(start_row=r, start_column=3, end_row=r, end_column=8); ST.row_dimensions[r].height = 22; r += 1
r += 1
ST.cell(row=r, column=1, value="Colours and marks").font = font(bold=True, size=12); r += 1
for colr, txt in [("FFFFFF", "White: type here"), (PALE, "Grey: worked out, do not type"), (EXBLUE, "Blue italic: example row, not counted"),
                  ("F8D7DA", "Red: needs action (the text says which)"), ("FFF3CD", "Amber: coming up soon"), ("D4EDDA", "Green: in date or met")]:
    c = ST.cell(row=r, column=1); c.fill = fill(colr); c.border = BOX
    ST.cell(row=r, column=2, value=txt).font = font(size=10); ST.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8); r += 1  # defect V3
r += 1
ST.cell(row=r, column=1, value="Find out more").font = font(bold=True, size=12); r += 1
for txt, url in [("All 32 templates in the playbooks library", S.PB + "library.html#templates"), ("Data governance playbook: templates", S.GOV + "#templates"),
                 ("Data Asset Management Hub", S.HUB), ("Glossary and thesaurus (Hub)", S.GLOSSARY), ("Data dictionary (Hub)", S.HUB + "index.html#knowledge--dictionary"),
                 ("DCAT-AP UK: properties", S.DCAT + "properties.html"), ("DCAT-AP UK: code lists", S.DCAT + "codelists.html"),
                 ("Tell us what you think (Have your say form)", S.HUB + "index.html#say")]:
    link(ST.cell(row=r, column=1), url, txt); ST.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4); r += 1  # defect V4: links cut off
r += 1
for txt in ["Prototype. This is not official guidance. Where the playbooks repeat GDS guidance, the GOV.UK page is the authority.",
            "Content is not legal advice. It does not replace your organisation's own risk, records or information governance policies.",
            "Names and email addresses: your working copy may name the people holding each role, under your organisation's data protection rules. Do not publish them."]:
    c = ST.cell(row=r, column=1, value=txt); c.font = font(size=9, italic=True, color="444444")
    ST.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8); r += 1
for col, w in zip("ABCDEFGH", [30, 14, 18, 14, 14, 14, 14, 14], strict=True): ST.column_dimensions[col].width = w

# defect V1 (visual check, 1 Dec 2026): numbers and links sat at the bottom of tall rows, out of line with their text.
for ws in wb.worksheets:
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True  # defect V6
for ws in (ST, SM, HT):
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None and not isinstance(c, type(None)):
                c.alignment = Alignment(wrap_text=True, vertical="top", horizontal=c.alignment.horizontal)
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
for c in (ST["A1"], SM["A1"], HT["A1"]):
    c.alignment = Alignment(vertical="center")

# ------------------------------------------------------------------ order, properties
order = ["Start here", "Summary", "How to fill in"] + [s["name"] for s in S.SHEETS] + [x for x in EXPORT_SHEETS if x != "Tool crosswalk"] + \
        ["Data dictionary", "Glossary", "Requirements", "Version history", "Lists"] + [x for x in EXPORT_SHEETS if x == "Tool crosswalk"]
wb._sheets = [wb[n] for n in order]
# Logo (owner decision, 1 Dec 2026): the dual GDS and DCMS lockup from the GDS deck template, on Start here, Summary and every template sheet.
if LOGO:
    from openpyxl.drawing.image import Image as XLImage
    def put_logo(ws, anchor, h):
        im = XLImage(LOGO); ratio = im.width / im.height; im.height = h; im.width = int(h * ratio); ws.add_image(im, anchor)
    put_logo(ST, "E3", 52); put_logo(SM, "F3", 40)
    for sh in S.SHEETS:
        ws = wb[sh["name"]]; n = len(sh["fields"])
        put_logo(ws, f"{get_column_letter(max(n - 1, 14))}3", 40)
for ws in wb.worksheets:
    ws.sheet_properties.tabColor = {"Start here": NAVY, "Summary": NAVY}.get(ws.title, TEAL if ws.title.startswith("T-GOV") else "8A939E")
wb.properties.title = TITLE
wb.properties.subject = "DAM capability playbooks templates"
wb.properties.creator = "DAM capability playbooks"
wb.properties.keywords = "data governance; DAM Policy; decision log; exception register; ownership register; RAID"
wb.save(OUT)
print("saved", OUT)
