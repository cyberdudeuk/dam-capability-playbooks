"""Behaviour tests: fill a copy with cases (good and deliberately bad), recalc, assert each flag."""
import sys, subprocess, json, datetime as dt, shutil
from openpyxl import load_workbook
SRC, T = sys.argv[1], "/tmp/tgov_test.xlsx"
RECALC = __import__("os").environ["RECALC"]  # path to a LibreOffice recalculation helper (see README)
shutil.copy(SRC, T)
wb = load_workbook(T)
today = dt.datetime.combine(dt.date.today(), dt.time())
d = lambda n: today + dt.timedelta(days=n)
def put(sheet, row, **kv):
    ws = wb[sheet]; hdr = {ws.cell(row=7, column=c).value: c for c in range(1, ws.max_column + 1)}
    for k, v in kv.items(): ws.cell(row=row, column=hdr[k], value=v)
O = "T-GOV-2 Ownership"
put(O, 8, **{"Asset identifier": "A-1", "Asset title": "x", "Data owner (role)": "Director", "Successor (role)": "DD", "Next review": d(100)})
put(O, 9, **{"Asset identifier": "A-2", "Asset title": "y", "Data owner (role)": "Director", "Next review": d(-1), "Longer retention approved by (role)": "Data owner"})
put(O, 10, **{"Asset identifier": "A-2", "Asset title": "dup", "Successor (role)": "DD", "Next review": d(10)})
put(O, 11, **{"Asset identifier": "A-3", "Data owner (role)": "D", "Successor (role)": "S", "Longer retention approved by (role)": "Data owner"})
X = "T-GOV-4 Exceptions"
put(X, 8, **{"Policy deviated from": "DAM-R10", "Assets affected": "A-3", "Rationale": "r", "Start date": d(-10), "Expiry date": d(5)})
put(X, 9, **{"Policy deviated from": "DAM-R05", "Rationale": "r", "Start date": d(-40), "Expiry date": d(-2)})
put(X, 10, **{"Policy deviated from": "Local policy (name it in Rationale)", "Rationale": "r"})
put(X, 11, **{"Policy deviated from": "DAM-R04", "Rationale": "r", "Expiry date": d(-5), "Review outcome": "Closed: now compliant"})
put(X, 12, **{"Policy deviated from": "DAM-R04", "Rationale": "r", "Start date": d(0), "Expiry date": d(200)})
D3 = "T-GOV-3 Decisions"
put(D3, 8, **{"Date": d(-120), "Decision": "x", "Assets affected": "A-1, A-2"})
put(D3, 9, **{"Date": d(-100), "Decision": "y", "Assets affected": "ZZZ"})
R = "T-GOV-5 Risks"
put(R, 8, **{"Description": "r", "Likelihood (1-5)": 5, "Impact (1-5)": 3, "Status": "Open", "Review date": d(-1)})
put(R, 9, **{"Description": "r", "Likelihood (1-5)": 2, "Impact (1-5)": 4, "Status": "Open", "Review date": d(3)})
put(R, 10, **{"Description": "r", "Likelihood (1-5)": 1, "Impact (1-5)": 7 // 7, "Status": "Closed"})
C = "T-GOV-1 Charter"
put(C, 8, **{"Governance body or forum": "Board", "Review cadence": "Quarterly", "Sign-off date": dt.datetime(2026, 1, 15)})
put(C, 9, **{"Governance body or forum": "Board", "Review cadence": "Annually", "Sign-off date": d(-350)})
A = "T-GOV-5 Actions"
put(A, 8, **{"Action": "a", "From (type)": "Decision", "From (reference)": "DEC-001", "Due date": d(-1), "Status": "In progress"})
put(A, 9, **{"Action": "a", "From (type)": "Issue", "From (reference)": "ISS-999", "Due date": d(5), "Status": "Done"})
put(A, 10, **{"Action": "a", "From (type)": "Meeting", "From (reference)": "Board 3 Feb", "Status": "Not started"})
# B1 regression (Bryce Cochrane's pilot review comments, 30 Nov 2026): renamed Dependencies date drives the flag
DP = "T-GOV-5 Dependencies"
put(DP, 8, **{"We depend on": "x", "For what": "y", "Required by (date)": d(-1), "Status": "On track"})
put(DP, 9, **{"We depend on": "x", "For what": "y", "Required by (date)": d(7), "Status": "On track"})
wb.save(T)
out = json.loads(subprocess.run([sys.executable, RECALC, T, "120"], capture_output=True, text=True).stdout)
assert out["status"] == "success", out
v = load_workbook(T, data_only=True)
def get(sheet, row, col):
    ws = v[sheet]; hdr = {ws.cell(row=7, column=c).value: c for c in range(1, ws.max_column + 1)}
    return ws.cell(row=row, column=hdr[col]).value
checks = [
 (get(O, 8, "Owner and successor named"), "Yes"), (get(O, 9, "Owner and successor named"), "No successor"), (get(O, 10, "Owner and successor named"), "No owner"),
 (get(O, 8, "Review status"), "In date"), (get(O, 9, "Review status"), "Overdue"), (get(O, 10, "Review status"), "Due within 30 days"), (get(O, 11, "Review status"), "No review date"),
 (get(O, 9, "Duplicate identifier"), "Duplicate"), (get(O, 8, "Duplicate identifier"), "OK"),
 (get(O, 9, "Longer retention logged as exception"), "Not logged"), (get(O, 11, "Longer retention logged as exception"), "Yes"), (get(O, 8, "Longer retention logged as exception"), None),
 (get(X, 8, "Status"), "Expires within 30 days"), (get(X, 9, "Status"), "Expired: review now"), (get(X, 10, "Status"), "No expiry: add one"),
 (get(X, 11, "Status"), "Closed"), (get(X, 12, "Status"), "Active"), (get(X, 8, "Days to expiry"), 5),
 (get(X, 10, "What the requirement says"), "Local policy: see Rationale"), (str(get(X, 8, "What the requirement says"))[:20], "When a data owner le"),
 (get(D3, 8, "First asset found in register"), "Yes"), (get(D3, 9, "First asset found in register"), "Check identifier"),
 (get(R, 8, "Score"), 15), (get(R, 8, "Rating"), "High"), (get(R, 9, "Rating"), "Medium"), (get(R, 10, "Rating"), "Low"),
 (get(R, 8, "Review overdue"), "Overdue"), (get(R, 10, "Review overdue"), None),
 (get(C, 8, "Next review due"), dt.datetime(2026, 4, 15)), (get(C, 8, "Review status"), "Overdue"), (get(C, 9, "Review status"), "Due within 30 days"),
 (get(A, 8, "Overdue"), "Overdue"), (get(A, 8, "Reference found"), "Yes"), (get(A, 9, "Reference found"), "Not found"), (get(A, 9, "Overdue"), None), (get(A, 10, "Reference found"), "Meeting"),
]
S = v["Summary"]; sm = {S.cell(row=r, column=1).value: (S.cell(row=r, column=2).value, S.cell(row=r, column=4).value) for r in range(5, 30) if S.cell(row=r, column=1).value}
checks += [
 (sm["Critical data assets in the register"][0], 4), (round(sm["Critical data assets with a named owner"][0], 2), 0.75), (sm["Critical data assets with a named owner"][1], "Not met"),
 (round(sm["Owners with a named successor"][0], 2), 0.75), (sm["Duplicate asset identifiers"][0], 2), (sm["Longer retention not logged as an exception"][0], 1),
 (sm["Open exceptions"][0], 4), (sm["Open exceptions past their expiry date"][0], 1), (sm["Exceptions with no expiry date"][0], 1),
 (sm["Open high-rated risks"][0], 1), (sm["Days since the last decision was logged"][0], 100), (sm["Days since the last decision was logged"][1], "Not met"),
 (sm["Charters past their review date"][0], 1), (sm["Actions past their due date"][0], 1), (sm["Open risks past their review date"][1], "Not met"),
]
fails = [(i, got, want) for i, (got, want) in enumerate(checks) if got != want]
print(f"{len(checks) - len(fails)}/{len(checks)} checks passed")
for f in fails: print("FAIL", f)
# example rows must not be counted, and the blank template must show no 'Not met' except where empty is fine

# L1 regression: every in-workbook link uses a location that names a real sheet; no target starts with '#'
wbl = load_workbook(SRC)
bad = []
for ws in wbl.worksheets:
    for row in ws.iter_rows():
        for c in row:
            h = c.hyperlink
            if not h: continue
            if h.target and h.target.startswith("#"): bad.append((ws.title, c.coordinate, "target"))
            if h.location and h.location.split("!")[0].strip("'") not in wbl.sheetnames: bad.append((ws.title, c.coordinate, h.location))
print("internal link faults:", bad[:5])
assert not bad

miss = [(ws.title, c.coordinate) for ws in wbl.worksheets for row in ws.iter_rows() for c in row if isinstance(c.value, str) and "MISSING" in c.value]
print("formulas pointing at missing sheets:", len(miss)); assert not miss
# B1 regression continued: each pilot-review comment adopted stays adopted
def hdrs(name): ws = wbl[name]; return [ws.cell(row=7, column=c).value for c in range(1, ws.max_column + 1)]
def dv_for(name, header):
    ws = wbl[name]; col = hdrs(name).index(header) + 1
    from openpyxl.utils import get_column_letter as L
    return [d.formula1 for d in ws.data_validations.dataValidation if any(L(col) in str(r) for r in d.sqref.ranges)]
lists = wbl["Lists"]; lv = {}
for c in range(10, lists.max_column + 1):   # list values: one column per list from J, name in row 4
    k = lists.cell(row=4, column=c).value
    if k: lv[k] = [lists.cell(row=r, column=c).value for r in range(5, lists.max_row + 1) if lists.cell(row=r, column=c).value]
b1 = [
 ("Issue description" in hdrs("T-GOV-5 Issues"), True), ("Description" in hdrs("T-GOV-5 Issues"), False),
 ("Required by (date)" in hdrs(DP), True), ("Needed by" in hdrs(DP), False),
 ("Review frequency" in hdrs(O), True), (bool(dv_for(O, "Review frequency")), True),
 (lv.get("RiskStatus", [])[-1:], ["On hold"]),  # added at the end, per the change policy
 (get(DP, 8, "Flag"), "Late"), (get(DP, 9, "Flag"), "Due within 14 days"),
]
b1f = [(i, g, w) for i, (g, w) in enumerate(b1) if g != w]
print(f"pilot review (B1): {len(b1) - len(b1f)}/{len(b1)} passed"); [print("FAIL B1", f) for f in b1f]
sys.exit(1 if fails or b1f else 0)
