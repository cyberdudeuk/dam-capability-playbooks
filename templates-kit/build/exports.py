"""Export sheets: put what people typed into the shape their tool imports.

catalogue: the catalogue record sheet (T-CAT-2) laid out as DCAT-AP UK's import template (downloads/template.csv),
           with headers renamed for the catalogue tool the person picks, from DCAT-AP UK's published crosswalks.
tasks:     actions and issues laid out for Jira, Azure Boards or a generic task list (Microsoft Lists, Planner via Excel, others).
Every value is a formula over the sheet people fill in, so the export is never retyped and never out of date.
"""
import csv, io, json, os
def _rd(path, enc="utf-8"):
    """Read a whole text file and close it (CodeQL: file not always closed)."""
    with open(path, encoding=enc) as fh:
        return fh.read()


def _wr(path, text, enc="utf-8"):
    with open(path, "w", encoding=enc) as fh:
        fh.write(text)
DCAT_DIR = os.environ.get("DCAT_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "dcat-ap-uk"))
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.utils import column_index_from_string as openpyxl_col

DCAT = DCAT_DIR
ANY = "DCAT-AP UK CSV (any catalogue)"
# DCAT-AP UK template column -> (source header on T-CAT-2, how to transform)
CAT_COLS = [
    ("title", "Title (title)", "text"), ("description", "Description (description)", "text"), ("identifier", "Identifier (identifier)", "text"),
    ("publisher", "Publisher (publisher)", "text"), ("contactPoint.fn", "Contact point (team or form)", "text"),
    ("accessRights", "Access rights (accessRights)", "code"), ("securityClassification", "Security classification (securityClassification)", "code"),
    ("personalData", "Personal data (personalData)", "code"), ("licence", "Licence (licence)", "code"),
    ("accrualPeriodicity", "Update frequency (accrualPeriodicity)", "code"), ("criticalDataAsset", None, "true"),
    ("creator", "Creator (creator)", "text"), ("created", "Created (dateCreated)", "date"),
    ("temporal.startDate", "Time period covered (temporalCoverage)", "start"), ("temporal.endDate", "Time period covered (temporalCoverage)", "end"),
    ("conformsTo", "Conforms to (conformsTo)", "text"), ("distribution.mediaType", "Media type (mediaType)", "media"),
]

def tool_header(tool_map, prop):
    base = prop.split(".")[0]
    native = tool_map.get(base) or tool_map.get(prop)
    if native and native != "(none)":
        return native + (prop[len(base):] if "." in prop and base in tool_map else "")
    other = tool_map.get("(every other property)", "")
    if not other or other == "(none)":
        return f"{prop} (no field in this tool: keep as a note)"
    if "<property>" in other: return other.replace("<property>", prop)
    return f"{other}.{prop}"

def catalogue(wb, src_name, font, fill, BOX, WRAP, link, banner, FIRST=8, LAST=207):
    tools = json.loads(_rd(os.path.join(os.path.dirname(__file__), "crosswalk.json")))
    # Crosswalk sheet: one row per export column, one column per tool, headers pre-resolved from the published crosswalks
    X = wb.create_sheet("Tool crosswalk")
    banner(X, "Catalogue tool crosswalk", "Which field each DCAT-AP UK property becomes in each catalogue tool, from DCAT-AP UK's published crosswalks. Used by the export sheet; do not edit.", 6)
    names = [ANY] + list(tools)
    X.cell(row=4, column=1, value="DCAT-AP UK column").font = font(bold=True)
    for j, t in enumerate(names, 2):
        c = X.cell(row=4, column=j, value=t); c.font = font(bold=True, size=9); c.alignment = WRAP; X.column_dimensions[get_column_letter(j)].width = 22
    for i, (prop, _, _) in enumerate(CAT_COLS):
        X.cell(row=5 + i, column=1, value=prop).font = font(size=9)
        X.cell(row=5 + i, column=2, value=prop).font = font(size=9)
        for j, t in enumerate(list(tools), 3):
            X.cell(row=5 + i, column=j, value=tool_header(tools[t], prop)).font = font(size=9)
    last = 4 + len(CAT_COLS); lastc = get_column_letter(1 + len(names))
    wb.defined_names["CatTools"] = DefinedName("CatTools", attr_text=f"'Tool crosswalk'!$B$4:${lastc}$4")
    X.column_dimensions["A"].width = 24
    link(X.cell(row=last + 2, column=1), "https://cyberdudeuk.github.io/dcat-ap-uk/downloads.html", "Source: DCAT-AP UK downloads, connectors and crosswalks")
    # code values: label -> IRI, for the coded columns
    codes = [r for r in csv.DictReader(io.StringIO(_rd(os.path.join(DCAT_DIR, "codelists.csv"))))
             if r["codelist"] in ("access-rights", "security-classification", "personal-data", "licences", "frequency")]
    X.cell(row=last + 4, column=1, value="Code lists: label to the value written in the export").font = font(bold=True)
    for i, r in enumerate(codes):
        X.cell(row=last + 5 + i, column=1, value=r["label"]).font = font(size=9)
        X.cell(row=last + 5 + i, column=2, value=r["iri"]).font = font(size=9)
    c0, c1 = last + 5, last + 4 + len(codes)
    wb.defined_names["CodeLabel"] = DefinedName("CodeLabel", attr_text=f"'Tool crosswalk'!$A${c0}:$A${c1}")
    wb.defined_names["CodeIRI"] = DefinedName("CodeIRI", attr_text=f"'Tool crosswalk'!$B${c0}:$B${c1}")
    X.sheet_properties.tabColor = "8A939E"

    E = wb.create_sheet("Export to catalogue tool")
    banner(E, "Export to your catalogue tool", "Your catalogue records, laid out as DCAT-AP UK's import template. Pick your tool and the headings change to its field names. Nothing to type here except the tool.", len(CAT_COLS))
    E["A3"] = "Your catalogue tool:"; E["A3"].font = font(bold=True)
    E["C3"] = ANY; E["C3"].border = BOX; E["C3"].fill = fill("FFF8D6")
    E.merge_cells("C3:F3")
    dv = DataValidation(type="list", formula1="=CatTools", allow_blank=False); dv.showInputMessage = True
    dv.promptTitle = "Pick your tool"; dv.prompt = "Pick the catalogue you will import into. Pick 'DCAT-AP UK CSV (any catalogue)' if yours is not listed."
    E.add_data_validation(dv); dv.add("C3")
    E["A4"] = ("Then: File > Save a copy > CSV UTF-8, with this sheet selected (only this sheet is saved), and import it with your tool's importer. "
               "If your tool rejects empty rows, delete the rows below your last record first. Rows appear only for records with a title.")
    E["A4"].font = font(size=9, italic=True)
    E["A5"] = "Columns marked 'no field in this tool' have nowhere native to go: keep them as custom properties or notes."
    E["A5"].font = font(size=9, italic=True)
    src = f"'{src_name}'"
    from openpyxl import load_workbook  # noqa (headers on source are read from the workbook in memory)
    S = wb[src_name]
    hdr = {S.cell(row=7, column=c).value: get_column_letter(c) for c in range(1, S.max_column + 1)}
    for j, (_prop, h, how) in enumerate(CAT_COLS, 1):
        L = get_column_letter(j)
        xr = 5 + (j - 1)
        c = E.cell(row=7, column=j, value=f"=INDEX('Tool crosswalk'!$B${xr}:${lastc}${xr},MATCH($C$3,CatTools,0))")
        c.font = font(bold=True, color="FFFFFF", size=9); c.fill = fill("2A6F7F"); c.alignment = WRAP; c.border = BOX
        E.column_dimensions[L].width = 20
        t = hdr.get("Title (title)")
        for r in range(FIRST, LAST + 1):
            if how == "true":
                f = f'=IF({src}!{t}{r}="","","true")'
            else:
                s = hdr[h]; ref = f"{src}!{s}{r}"
                f = {"text": f'=IF({src}!{t}{r}="","",IF({ref}="","",{ref}&""))',
                     "code": f'=IF(OR({src}!{t}{r}="",{ref}=""),"",IFERROR(INDEX(CodeIRI,MATCH({ref},CodeLabel,0)),{ref}))',
                     "date": f'=IF(OR({src}!{t}{r}="",{ref}=""),"",IF(ISNUMBER({ref}),TEXT({ref},"yyyy-mm-dd"),{ref}&""))',
                     "start": f'=IF(OR({src}!{t}{r}="",{ref}=""),"",IFERROR(LEFT({ref},FIND("/",{ref})-1),{ref}&""))',
                     "end": f'=IF(OR({src}!{t}{r}="",{ref}=""),"",IFERROR(MID({ref},FIND("/",{ref})+1,99),""))',
                     "media": f'=IF(OR({src}!{t}{r}="",{ref}=""),"",IF(LEFT({ref},4)="http",{ref},"https://www.iana.org/assignments/media-types/"&{ref}))'}[how]
            E.cell(row=r, column=j, value=f).font = font(size=9)
    E.freeze_panes = "A8"; E.sheet_properties.tabColor = "1F3A5F"
    return E

TASK_TOOLS = ["Generic task list (Microsoft Lists, Planner, Trello, Asana)", "Jira", "Azure Boards"]
# header per tool for each export column; Azure Boards must not be given Assigned To or State on import (Microsoft Learn)
TASK_HEAD = [("Title", "Summary", "Title"), ("Description", "Description", "Description"), ("Type", "Issue Type", "Work Item Type"),
             ("Owner (role)", "Owner role", "Owner role"), ("Due date", "Due Date", "Due date (note)"), ("Status", "Status", "Status (note)"),
             ("Priority", "Priority", "Priority"), ("Source ID", "Labels", "Tags")]

def tasks(wb, sources, font, fill, BOX, WRAP, link, banner, FIRST=8):
    """sources: list of sheet names (actions/issues). Rows are compacted to the top with AGGREGATE."""
    E = wb.create_sheet("Export to task tool")
    banner(E, "Export to your task tool", "Your actions and issues as one list your task tool can import. Pick the tool; headings and values change to suit it.", 8)
    wb.defined_names["TaskTools"] = DefinedName("TaskTools", attr_text="'Export to task tool'!$K$3:$K$5")
    for i, t in enumerate(TASK_TOOLS): E.cell(row=3 + i, column=11, value=t).font = font(size=8, color="888888")
    E["A3"] = "Your task tool:"; E["A3"].font = font(bold=True)
    E["C3"] = TASK_TOOLS[0]; E["C3"].border = BOX; E["C3"].fill = fill("FFF8D6"); E.merge_cells("C3:F3")
    dv = DataValidation(type="list", formula1="=TaskTools", allow_blank=False); dv.showInputMessage = True
    dv.promptTitle = "Pick your tool"; dv.prompt = "Jira needs a Summary column; Azure Boards needs Work Item Type and Title, and ignores owner and state on import."
    E.add_data_validation(dv); dv.add("C3")
    E["A4"] = ("Then: File > Save a copy > CSV UTF-8 with this sheet selected, and use your tool's CSV import (Jira: the CSV import wizard maps each column; "
               "Azure Boards: Boards > Queries > Import work items; Microsoft Lists: create a list from this sheet's table). Delete the empty rows below your last item if your tool rejects them.")
    E["A4"].font = font(size=9, italic=True); E.merge_cells("A4:H4"); E.row_dimensions[4].height = 40; E["A4"].alignment = WRAP
    link(E["A5"], "https://learn.microsoft.com/azure/devops/boards/queries/import-work-items-from-csv", "Azure Boards CSV import (Microsoft Learn)")
    link(E["D5"], "https://confluence.atlassian.com/adminjiraserver/importing-data-from-csv-938847533.html", "Jira CSV import (Atlassian)")
    for j, heads in enumerate(TASK_HEAD, 1):
        c = E.cell(row=7, column=j, value=f'=CHOOSE(MATCH($C$3,TaskTools,0),"{heads[0]}","{heads[1]}","{heads[2]}")')
        c.font = font(bold=True, color="FFFFFF", size=9); c.fill = fill("2A6F7F"); c.border = BOX
        E.column_dimensions[get_column_letter(j)].width = [36, 40, 14, 20, 12, 12, 10, 12][j - 1]
    # stacked source: each source sheet gives a block; rows compacted per block
    r = FIRST
    for sname in sources:
        S = wb[sname]
        hdr = {S.cell(row=7, column=c).value: get_column_letter(c) for c in range(1, S.max_column + 1)}
        is_issue = "Issue" in sname or "DQ issues" in sname
        if "DQ issues" in sname:   # data quality issues have no description column: the action is the task, the root cause explains it
            title, desc = hdr.get("Action"), hdr.get("Root cause")
        else:
            title = hdr.get("Action") if not is_issue else (hdr.get("Issue description") or hdr.get("Description"))
            # defect X2 (1 Dec 2026): renaming a source column left the export without a title. Fail closed.
            if not title: raise SystemExit(f"export: no title column on {sname}")
            desc = hdr.get("From (reference)") if not is_issue else hdr.get("Impact")
        owner = hdr.get("Owner (role)") or hdr.get("Action owner (role)")
        due = hdr.get("Due date") or hdr.get("Target date") or hdr.get("Target resolution date")
        status = hdr.get("Status"); prio = hdr.get("Priority"); idc = hdr.get("Action ID") or hdr.get("Issue ID")
        q = f"'{sname}'"
        # defect X1 (1 Dec 2026): AGGREGATE over an array did not evaluate everywhere. A running count on the source sheet
        # (hidden column, outside the table) numbers filled rows 1, 2, 3...; the export finds row k with a plain MATCH.
        hc = get_column_letter(S.max_column + 2)
        S.cell(row=7, column=S.max_column + 2, value="Export order")
        for rr in range(FIRST, 208):
            S.cell(row=rr, column=openpyxl_col(hc), value=f'=IF(${title}{rr}="","",COUNTIF(${title}${FIRST}:${title}{rr},"?*"))')
        S.column_dimensions[hc].hidden = True
        for k in range(1, 201):
            nth = f'MATCH({k},{q}!${hc}${FIRST}:${hc}$207,0)'
            def g(col, extra=None, q=q, nth=nth):
                if not col: return '""'
                return f'INDEX({q}!${col}${FIRST}:${col}$207,{nth})'
            typ = "Issue" if is_issue else "Task"
            cells = [
                f'=IFERROR({g(title)}&"","")',
                f'=IFERROR(IF({g(desc)}="","",{g(desc)}&""),"")' if desc else '=""',
                f'=IFERROR(IF(ISNUMBER({nth}),CHOOSE(MATCH($C$3,TaskTools,0),"{typ}","{"Bug" if is_issue else "Task"}","{typ}")),"")',
                f'=IFERROR({g(owner)}&"","")' if owner else '=""',
                f'=IFERROR(IF({g(due)}="","",TEXT({g(due)},"yyyy-mm-dd")),"")' if due else '=""',
                f'=IFERROR({g(status)}&"","")' if status else '=""',
                (f'=IFERROR(IF({g(prio)}="","",IF(MATCH($C$3,TaskTools,0)=3,MATCH({g(prio)},{{"Critical","High","Medium","Low"}},0),{g(prio)}&"")),"")' if prio else '=""'),
                f'=IFERROR({g(idc)}&"","")' if idc else '=""',
            ]
            for j, v in enumerate(cells, 1):
                E.cell(row=r, column=j, value=v).font = font(size=9)
            r += 1
    E.freeze_panes = "A8"; E.sheet_properties.tabColor = "1F3A5F"
    return E
