"""Exports: catalogue (tool headers, codes, dates, periods) and tasks (compaction, tool headers, Azure priority)."""
import sys, json, subprocess, shutil, datetime as dt
from openpyxl import load_workbook
RECALC = __import__("os").environ["RECALC"]  # path to a LibreOffice recalculation helper (see README)
CAT, GOV = sys.argv[1], sys.argv[2]
def hdr(ws): return {ws.cell(row=7, column=c).value: c for c in range(1, ws.max_column + 1)}
def run(src, fill, tool, sheet):
    T = "/tmp/exp_" + src.split("/")[-1]; shutil.copy(src, T); wb = load_workbook(T)
    fill(wb); wb[sheet]["C3"] = tool; wb.save(T)
    out = json.loads(subprocess.run([sys.executable, RECALC, T, "400"], capture_output=True, text=True).stdout); assert out["status"] == "success", out
    return load_workbook(T, data_only=True)[sheet]
def fill_cat(wb):
    ws = wb["T-CAT-2 Catalogue record"]; h = hdr(ws)
    for k, v in {"Title (title)": "Outpatient attendances", "Identifier (identifier)": "X-1", "Access rights (accessRights)": "Internal to the public sector",
                 "Licence (licence)": "Open Government Licence v3.0", "Created (dateCreated)": dt.datetime(2024, 4, 1),
                 "Time period covered (temporalCoverage)": "2024-04-01/2025-03-31", "Media type (mediaType)": "text/csv",
                 "Update frequency (accrualPeriodicity)": "Monthly"}.items():
        ws.cell(row=8, column=h[k], value=v)
    ws.cell(row=10, column=h["Title (title)"], value="Second asset")
E = run(CAT, fill_cat, "Microsoft Purview (Data Map and Unified Catalog)", "Export to catalogue tool")
H = [E.cell(row=7, column=c).value for c in range(1, 18)]
row8 = {H[c - 1]: E.cell(row=8, column=c).value for c in range(1, 18)}
checks = [(H[0], "name"), ("businessAttributes.dcat_ap_uk.accessRights" in H, True),
          (row8["name"], "Outpatient attendances"), (row8["businessAttributes.dcat_ap_uk.accessRights"], "https://w3id.org/dcat-ap-uk/codelist/access-rights/internal"),
          (row8["businessAttributes.dcat_ap_uk.created"], "2024-04-01"), (row8["businessAttributes.dcat_ap_uk.temporal.startDate"], "2024-04-01"),
          (row8["businessAttributes.dcat_ap_uk.temporal.endDate"], "2025-03-31"), (row8["businessAttributes.dcat_ap_uk.criticalDataAsset"], "true"),
          (row8["businessAttributes.dcat_ap_uk.distribution.mediaType"], "https://www.iana.org/assignments/media-types/text/csv"),
          (E.cell(row=9, column=1).value, None), (E.cell(row=10, column=1).value, "Second asset")]
E2 = run(CAT, fill_cat, "DCAT-AP UK CSV (any catalogue)", "Export to catalogue tool")
checks += [(E2.cell(row=7, column=1).value, "title"), (E2.cell(row=7, column=6).value, "accessRights")]
def fill_gov(wb):
    a = wb["T-GOV-5 Actions"]; ha = hdr(a)
    a.cell(row=9, column=ha["Action"], value="Brief the successor"); a.cell(row=9, column=ha["Due date"], value=dt.datetime(2027, 2, 15)); a.cell(row=9, column=ha["Owner (role)"], value="Data owner")
    a.cell(row=12, column=ha["Action"], value="Update the catalogue")
    i = wb["T-GOV-5 Issues"]; hi = hdr(i)
    i.cell(row=8, column=hi["Issue description"], value="Missing codes"); i.cell(row=8, column=hi["Priority"], value="High")
T = run(GOV, fill_gov, "Azure Boards", "Export to task tool")
checks += [(T.cell(row=7, column=1).value, "Title"), (T.cell(row=7, column=3).value, "Work Item Type"),
           (T.cell(row=8, column=1).value, "Brief the successor"), (T.cell(row=8, column=5).value, "2027-02-15"), (T.cell(row=8, column=8).value, "ACT-002"),
           (T.cell(row=9, column=1).value, "Update the catalogue"), (T.cell(row=10, column=1).value, None),
           (T.cell(row=208, column=1).value, "Missing codes"), (T.cell(row=208, column=7).value, 2), (T.cell(row=208, column=3).value, "Issue")]
T2 = run(GOV, fill_gov, "Jira", "Export to task tool")
checks += [(T2.cell(row=7, column=1).value, "Summary"), (T2.cell(row=208, column=7).value, "High"), (T2.cell(row=208, column=3).value, "Bug")]
fails = [(i, g, w) for i, (g, w) in enumerate(checks) if g != w and not (w is None and g in ("", None))]
print(f"{len(checks) - len(fails)}/{len(checks)} export checks passed"); [print("FAIL", f) for f in fails]; sys.exit(1 if fails else 0)
