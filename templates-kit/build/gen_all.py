"""Generate field specifications for every DAM playbook template (32), in the same shape as tgov_spec.SHEETS.

Source of truth: the playbooks repository (content/playbooks.yaml, content/capability-playbooks.yaml,
content/areas.yaml) and the published data (metadata-dictionary.csv, glossary.csv). T-GOV-1 to T-GOV-5 keep their
hand-written specification in tgov_spec.py; everything else is derived here by rules, and every rule is listed in
RULES so the Data dictionary can say why a column became a drop-down, a date or two columns.

Usage: python3 gen_all.py PLAYBOOKS_REPO OUT_DIR   (writes spec_<group>.py modules, one per workbook)
"""
import csv, io, json, re, sys, os
DCAT_DIR = os.environ.get("DCAT_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "dcat-ap-uk"))
import yaml, copy
import tgov_spec as G
def _rd(path, enc="utf-8"):
    """Read a whole text file and close it (CodeQL: file not always closed)."""
    with open(path, encoding=enc) as fh:
        return fh.read()


def _wr(path, text, enc="utf-8"):
    with open(path, "w", encoding=enc) as fh:
        fh.write(text)


def _py(obj, ind=0):
    """Python source for specs. Unlike pprint, never splits a long string into adjacent literals,
    which read as a missing comma (CodeQL: implicit string concatenation in a list)."""
    nxt = " " * (ind + 1)
    if isinstance(obj, dict):
        if not obj: return "{}"
        items = sorted(obj.items()) if all(isinstance(k, str) for k in obj) else obj.items()   # keys sorted, as pprint did
        return "{\n" + ",\n".join(f"{nxt}{k!r}: {_py(v, ind + 1)}" for k, v in items) + "}"
    if isinstance(obj, (list, tuple)):
        if not obj: return "[]" if isinstance(obj, list) else "()"
        if all(not isinstance(x, (dict, list, tuple)) for x in obj) and len(repr(obj)) < 160: return repr(obj)
        o, c = ("[", "]") if isinstance(obj, list) else ("(", ",)" if len(obj) == 1 else ")")
        return o + "\n" + ",\n".join(nxt + _py(x, ind + 1) for x in obj) + c
    return repr(obj)

REPO, OUTDIR = sys.argv[1], sys.argv[2]
P = yaml.safe_load(_rd(f"{REPO}/content/playbooks.yaml"))
CP = yaml.safe_load(_rd(f"{REPO}/content/capability-playbooks.yaml"))
MD = {r["property"]: r for r in csv.DictReader(io.StringIO(_rd(os.environ.get("PB_DATA", "") + "/metadata-dictionary.csv")))} \
    if os.path.exists(os.environ.get("PB_DATA", "") + "/metadata-dictionary.csv") else {}

PB = G.PB
PAGE = {"gov": "governance.html", "cat": "cataloguing.html", "dq": "quality.html"}
STAGE_LABEL = {"start": "Start: before your first return", "build": "Build: before your second return", "embed": "Embed: business as usual"}
ROLE_NAMES = {r["id"]: r["name"] for r in P["roles"]} if isinstance(P["roles"][0], dict) and "id" in P["roles"][0] else {}
RACI_ROLE = dict(CDO="Chief data officer", BRD="Data governance board", COO="Lead policy coordinator", OWN="Data owner",
                 IAO="Information asset owner", STW="Data steward", CUS="Data custodian", CAT="Catalogue manager",
                 DQL="Data quality lead or analyst", DPO="Data protection officer", USR="Data users", PUB="People the data describes",
                 SRO="Senior responsible owner", PM="Programme or project manager", SVC="Service or product owner",
                 DA="Design authority or solution architect", MIG="Data migration lead", COM="Commercial lead", PMO="Programme office and assurance")
def raci_text(r):
    if not r: return ""
    out = []
    for letter, word in (("A", "Accountable"), ("R", "Responsible"), ("C", "Consulted"), ("I", "Informed")):
        who = [RACI_ROLE.get(k, k) for k, v in r.items() if v == letter]
        if who: out.append(f"{word}: {', '.join(who)}.")
    return " ".join(out)

# ------------------------------------------------------------------ extra controlled lists (added to tgov LISTS)
SEVEN_PURPOSES = ["Public service delivery", "Legislative, legal or contractual requirement", "Defence, national security and resilience",
                  "Policy development and evaluation", "Official statistics", "Public interest", "Fraud and error"]
EXTRA_LISTS = {
    "YesNo2": (["Yes", "No"], "O", "Yes or no.", PB + "library.html#templates"),
    "PassFail": (["Pass", "Fail"], "O", "Pass or fail.", PB + "library.html#templates"),
    "MoSCoW": (["Must", "Should", "Could", "Won't"], "O", "MoSCoW: Must have, Should have, Could have, Won't have this time.", PB + "knowledge.html"),
    "Scale4": ([1, 2, 3, 4], "V", "1 to 4, as the data quality issues framework scores importance and impact.", "https://www.gov.uk/government/publications/implement-a-data-quality-action-plan/data-quality-issues-framework"),
    "Scale04": ([0, 1, 2, 3, 4], "O", "0 (no evidence) to 4 (fully met, with evidence).", PB + "tooling.html"),
    "Purposes": (SEVEN_PURPOSES, "V", "The seven purposes a critical data asset supports (DAM-R11). Type several separated by semicolons if needed.",
                 "https://www.gov.uk/government/publications/identify-and-record-critical-data-assets/identifying-and-recording-critical-data-assets#purposes-that-critical-data-assets-support"),
    "Dimensions": (["Completeness", "Uniqueness", "Consistency", "Timeliness", "Validity", "Accuracy"], "V",
                   "The six data quality dimensions in the government framework.", PB + "quality.html"),
    "GenericStatus": (["Not started", "In progress", "Done", "Blocked", "Cancelled"], "O", "Status of an item.", PB + "library.html#templates"),
    "MeetsReq": (["Meets now", "Partly", "On roadmap", "No"], "O", "How far a supplier's product meets a requirement today.", PB + "tooling.html"),
    "AccessRights": (["Open", "Commercial", "Internal to the public sector"], "V", "DCAT-AP UK access-rights code list.", G.dcat_cl("access-rights")),
    "MaturityLevel": (["1 Beginning", "2 Emerging", "3 Learning", "4 Developing", "5 Mastering"], "V", "Levels of the Data Maturity Assessment for Government, as the playbooks' capability model uses them.",
                      "https://www.gov.uk/government/publications/data-maturity-assessment-for-government-framework/data-maturity-assessment-for-government-framework-html#level-1-beginning"),
    "Strand": (["Ownership and governance", "Cataloguing and reporting", "Quality management", "Change and investment"], "O", "The four DAM strands on the playbooks' capability model page.", PB + "capability-model.html"),
    "Checkpoint": (["30 days", "60 days", "90 days", "6 months", "12 months"], "O", "Checkpoints in the first-year plan for leading data asset management.", PB + "leading.html"),
    "OptMand": (["Optional", "Mandatory"], "O", "Whether the relationship must exist.", PB + "cataloguing.html#T-CAT-4"),
    "ProgRel": (["Created", "Changed", "Depends on"], "O", "How the programme touches the asset.", PB + "capabilities.html#INV-1"),
    "Licences": (['Open Government Licence v3.0', 'Non-Commercial Government Licence v2.0', 'Open Parliament Licence v3.0', 'Creative Commons Attribution 4.0', 'Creative Commons Zero 1.0', 'Data sharing agreement required'], "V", "DCAT-AP UK licences code list.", G.dcat_cl("licences")),
    "SecurityClass": (["OFFICIAL", "OFFICIAL-SENSITIVE", "SECRET", "TOP SECRET"], "V", "DCAT-AP UK security-classification code list.", G.dcat_cl("security-classification")),
}

# ------------------------------------------------------------------ field rules
DATE_HINT = re.compile(r"(\bdate\b|dateCreated|\bexpires\b|\bdue\b|Last reviewed|Next review|Last full export test|Last test return|Needed by)", re.I)
NUMBER_FIELDS = {"Hours", "Weight", "Records affected", "Total score", "Target (%)"}
NOT_ENUM = re.compile(r"^(for example|role|location|date|form|test copy|team or form|records or legal|with date|data specification|playbook activity IDs|module or source|role in published copies|role or forum|cause, event, effect|%)", re.I)
SPLITS = {
    "Risk (cause, event, effect)": [dict(h="Risk: cause", d="What could make it happen."), dict(h="Risk: event", d="What might happen."), dict(h="Risk: effect", d="What it would do to the asset or the work.")],
    "Action and owner (role)": [dict(h="Action", d="What is being done."), dict(h="Action owner (role)", role=True, d="The post doing it.")],
    "Review date and review triggers (for example, a complaint or breach)": [dict(h="Review date", t="Date", d="When the agreement is next reviewed."), dict(h="Review triggers", d="Events that bring the review forward, for example a complaint or breach.")],
    "Asset and version": [dict(h="Asset identifier", asset=True, d="The asset's identifier in your catalogue."), dict(h="Version", d="Version or date of the data described.")],
    "Meets now or partly or roadmap (with date) or no": [dict(h="Meets the requirement", lst="MeetsReq", strict=True, d="Meets now, partly, on roadmap or no."), dict(h="Roadmap date", t="Date", ob="O", d="If on the roadmap: when.")],
    "Performance and target": [dict(h="Performance (%)", t="Number", d="Share of records passing the rule."), dict(h="Target (%)", t="Number", d="The target agreed for the rule.")],
}
SPECIAL_ENUM = {
    "Checkpoint (30, 60, 90 days, 6 or 12 months)": "Checkpoint", "Checkpoint": "Checkpoint",
    "Optional or mandatory": "OptMand", "Created or changed or depends on": "ProgRel",
    "Strand": "Strand", "Maturity strand": "Strand",
    "Baseline level": "MaturityLevel", "Target level": "MaturityLevel", "Checkpoint level at 6 months": "MaturityLevel", "Checkpoint level at 12 months": "MaturityLevel",
    "Target at 90 days": "MaturityLevel", "Target at 6 months": "MaturityLevel", "Target at 12 months": "MaturityLevel",
    "Level at last checkpoint": "MaturityLevel", "Level now": "MaturityLevel",
    "Evaluator 1 score": "Scale04", "Evaluator 2 score": "Scale04", "Moderated score": "Scale04",
    "Purpose": "Purposes", "licence": "Licences",
    "Purpose (one or more of seven)": "Purposes",
    "Dimension": "Dimensions",
    "Priority": "Priority",
    "Status": "GenericStatus",
    "Disposal action": "DisposalAction",
    "accessRights": "AccessRights",
    "securityClassification": "SecurityClass",
    "Pass or fail": "PassFail",
    "Owner and successor confirmed": "YesNo2",
    "Metadata checked against the guidance": "YesNo2",
    "Likelihood": "Scale5", "Impact": "Scale5",
    "Data role": "Roles",
}
CALC = {  # (template id, header) -> formula template using {c:Header} and {r}
    ("T-DQ-1", "Combined score"): '=IF(OR({c:Importance (1-4)}{r}="",{c:Impact (1-4)}{r}=""),"",{c:Importance (1-4)}{r}*{c:Impact (1-4)}{r})',
    ("T-RSK-1", "Score"): '=IF(OR({c:Likelihood}{r}="",{c:Impact}{r}=""),"",{c:Likelihood}{r}*{c:Impact}{r})',
    ("T-PRC-3", "Weighted score"): '=IF(OR({c:Moderated score}{r}="",{c:Weight}{r}=""),"",{c:Moderated score}{r}*{c:Weight}{r})',
    ("T-STR-1", "Rank"): '=IF({c:Total score}{r}="","",RANK({c:Total score}{r},{c:Total score}$8:{c:Total score}$207))',
}
ID_PREFIX = {("T-DQ-1", "Rule ID"): "RULE-", ("T-DQ-2", "Issue ID"): "DQI-", ("T-PRC-4", "Test ID"): "TEST-", ("T-RSK-1", "Risk ID"): "DRSK-",
             ("T-BEN-1", "Benefit ID"): "BEN-", ("T-LDR-1:Outcomes and targets", "Outcome ID"): "OUT-",
             ("T-PRC-1:Functional requirements", "Requirement ID"): "FR-", ("T-PRC-1:Non-functional requirements", "Requirement ID"): "NFR-",
             ("T-PRC-1:Contract clauses", "Clause ID"): "CL-", ("T-GOV-6", "Agreement reference"): "DSA-"}
GLOSS_FOR = {"Owner (role)": "Data owner", "Purpose (one or more of seven)": "Purpose", "Dimension": "Data quality dimension",
             "Priority (MoSCoW)": "MoSCoW", "Scope tests passed": "Scope tests", "Candidate": "Critical data asset", "identifier": "Critical data asset",
             "Data element": "Critical data element", "Band": "Issues framework", "Priority": "Issues framework"}

DCAT_LABEL = {}
DCAT_PROPS = set(re.findall(r'id="p-([A-Za-z]+)"', _rd(os.path.join(DCAT_DIR, "properties-anchors.txt"))))
for _r in csv.DictReader(io.StringIO(_rd(os.path.join(DCAT_DIR, "data-dictionary.csv")))):
    DCAT_LABEL.setdefault(_r["property"], _r["label"])
_ex = list(csv.reader(io.StringIO(_rd(os.environ.get("PB_DATA", "") + "/templates/T-CAT-4-example.csv")))) if os.path.exists(os.environ.get("PB_DATA", "") + "/templates/T-CAT-4-example.csv") else []
CAT4_EX = {}
if len(_ex) > 2:   # the second worked row (Case) shows a relationship
    _row = dict(zip(_ex[0], _ex[2], strict=True))
    CAT4_EX = {"Entity": _row["Entity"], "Description": _row["Description"], "Related entity": _row["Related entity"].title(),
               "Relationship (for example, places)": _row["Relationship"]}

def enum_values(inner):
    s = inner.replace(", ", " or ")
    return [v.strip()[:1].upper() + v.strip()[1:] for v in s.split(" or ") if v.strip()]

def derive(tid, field):
    """Return a list of field specs (a split returns several)."""
    if field in SPLITS:
        out = []
        for x in SPLITS[field]:
            f = dict(h=x["h"], t=x.get("t", "Text"), ob=x.get("ob", "R"), w=20, o="SPLIT", d=x["d"] + f" Split from the playbook field '{field}'.",
                     tip=x["d"])
            if x.get("lst"): f.update(lst=x["lst"], strict=x.get("strict", True), t="List")
            if x.get("role"): f.update(lst="Roles", strict=False)
            if x.get("asset"): f.update(dc=("dct:identifier", G.dcat_p("identifier")))
            if f["t"] == "Date": f["tip"] += " DD/MM/YYYY."
            out.append(f)
        return out
    f = dict(h=field, t="Text", ob="R", w=20, o="PB", d="", tip="")
    m = re.search(r"\(([^()]*)\)\s*$", field)
    inner = m.group(1) if m else ""
    if field in SPECIAL_ENUM:
        v = SPECIAL_ENUM[field]
        if isinstance(v, list):
            name = re.sub(r"[^A-Za-z]", "", field)[:20] + "List"; EXTRA_LISTS[name] = (v, "O", f"Values for '{field}'.", PB + "library.html#templates"); v = name
        f.update(t="List", lst=v, strict=(v not in ("Roles", "Purposes")), tip="Pick from the list.")
        if v == "Purposes": f["tip"] = "Pick the main purpose; type several separated by semicolons if it supports more than one."
    elif re.search(r"\byes or no\b", inner, re.I) or field.lower().endswith("(yes or no)"):
        f.update(t="List", lst="YesNo2", strict=True, tip="Yes or No.")
    elif re.fullmatch(r"\s*(1|0) ?(to|-) ?(4|5)\s*", inner):
        lo, hi = re.findall(r"\d", inner)[0], re.findall(r"\d", inner)[-1]
        f.update(t="List", lst={"15": "Scale5", "14": "Scale4", "04": "Scale04"}[lo + hi], strict=True, tip=f"A whole number from {lo} to {hi}.")
    elif inner == "MoSCoW":
        f.update(t="List", lst="MoSCoW", strict=True, g="MoSCoW", tip="Must, Should, Could or Won't.")
    elif inner and not NOT_ENUM.match(inner) and (" or " in inner or ", " in inner):
        vals = enum_values(inner)
        name = re.sub(r"[^A-Za-z]", "", field.split("(")[0])[:18] + "List"
        if name in EXTRA_LISTS and EXTRA_LISTS[name][0] != vals: name = name + tid.replace("-", "")
        EXTRA_LISTS[name] = (vals, "PB", f"Values named in the playbook field '{field}' ({tid}).", PB + "library.html#templates")
        f.update(t="List", lst=name, strict=True, tip="Pick from the list: " + ", ".join(vals) + ".")
    elif inner in ("role", "role or forum") or field.endswith("(role)"):
        f.update(lst="Roles", strict=False, tip="The post (job title) responsible. Pick from the list or type your own. Name roles, not people, in anything you publish.")
    elif field in NUMBER_FIELDS or inner == "%":
        f.update(t="Number", tip="A number.")
    elif DATE_HINT.search(field) or inner == "date":
        f.update(t="Date", tip="A date, DD/MM/YYYY.")
    if field in ("Asset identifier", "identifier", "Asset") or field.startswith("Asset identifier"):
        if field == "Asset": f["h"] = "Asset identifier"; f["d"] = "The asset reviewed. Renamed from the playbook field 'Asset' so it can be checked against the ownership register."
        f.update(dc=("dct:identifier", G.dcat_p("identifier")), ob="M", tip="The asset's identifier exactly as in your data catalogue.")
    if "(location)" in field or field in ("Evidence location", "Catalogue record", "Data dictionary link"):
        f["tip"] = (f["tip"] + " " if f["tip"] else "") + "A link (URL) or the place where it is kept."
    if "person" in field.lower() and "published" in field.lower():
        f["tip"] = "Your working copy may name the person. Published copies show the role only: delete names before sharing."
    if (tid, field) in CALC:
        f.update(ob="CALC", o="CALC", f=CALC[(tid, field)], t="Number" if field != "Rank" else "Number", d=f"Calculated. {field}.")
    if field in GLOSS_FOR: f["g"] = GLOSS_FOR[field]
    # metadata dictionary (T-CAT-2): the playbooks' own type, format, cardinality, allowed values and example
    if tid == "T-CAT-2":
        key = {"dateCreated": "created", "temporalCoverage": "temporal", "supersededBy": "isReplacedBy", "alternativeTitle": "alternative"}.get(field, field)
        md = MD.get(field)
        if md:
            f.update(d=md["rule"], ex=md["example"], ob={"must": "M", "should": "R", "optional": "O"}.get(md["obligation"], "R"),
                     tip=(md["rule"] + ". Format: " + md["format"])[:255])
            if md["type"].lower().startswith("date"): f["t"] = "Date"
        key = {"Owner (role)": "qualifiedAttribution", "Contact point (team or form)": "contactPoint"}.get(field, key)
        if key in DCAT_PROPS:   # defect L2 (1 Dec 2026): playbook-only fields were linked to DCAT-AP UK anchors that do not exist
            f["dc"] = (f"DCAT-AP UK {key}", G.dcat_p(key))
        else:
            f["d"] = (f.get("d") or f"Playbook field '{field}'.") + " No DCAT-AP UK property: see requirement R-07 for retention and disposal."
        label = DCAT_LABEL.get(key) or field
        if label != field and " " not in field: f["h"] = f"{label} ({field})"   # only raw property names get a plain label   # defect U1 (1 Dec 2026): raw property names are not plain English
    # example: the playbooks' worked example where one exists, else a format hint by type (never invented content)
    if not f.get("ex"):
        if tid == "T-CAT-4" and field in CAT4_EX: f["ex"] = CAT4_EX[field]
        elif f["t"] == "Date": f["ex"] = "01/04/2027"
        elif f.get("lst") == "Roles": f["ex"] = "Data owner"
        elif f.get("lst") and f["lst"] in EXTRA_LISTS and EXTRA_LISTS[f["lst"]][0]: f["ex"] = str(EXTRA_LISTS[f["lst"]][0][0])
        elif f.get("lst") and f["lst"] in G.LISTS: f["ex"] = str(G.LISTS[f["lst"]][0][0])
        elif f.get("dc") and "identifier" in f["dc"][0]: f["ex"] = "DEPT-CDA-0001"
        elif f["t"] == "Number": f["ex"] = "3"
        else: f["ex"] = "(plain English)"
    # an example must be a value the cell accepts (defect U2: codes such as 'internal' where the list holds labels)
    if f.get("lst") and f.get("ex"):
        vals = [str(v) for v in (EXTRA_LISTS.get(f["lst"]) or G.LISTS.get(f["lst"]) or ([],))[0]]
        if vals and f["ex"] not in vals:
            hit = [v for v in vals if v.lower().startswith(str(f["ex"]).lower()[:4])]
            f["ex"] = hit[0] if hit else vals[0]
    if not f["tip"]:
        f["tip"] = "Write in plain English." if f["t"] == "Text" else f["tip"]
    if not f["d"]:
        f["d"] = f"Playbook field '{field}'."
    f["w"] = 13 if f["t"] in ("Date", "Number") else (16 if f["t"] == "List" else min(32, max(16, len(field) // 2 + 8)))
    return [f]

# ------------------------------------------------------------------ collect templates with context
def ctx_cap(cap, tid):
    """Purpose/why/when/who/steps for a template in governance, cataloguing or quality."""
    stage_for = {"T-GOV-6": None, "T-CAT-1": "designate", "T-CAT-2": "describe", "T-CAT-3": "maintain", "T-CAT-4": "describe",
                 "T-DQ-1": "define", "T-DQ-2": "baseline", "T-DQ-3": "report"}
    st = next((s for s in cap["stages"] if s["id"] == stage_for.get(tid)), None)
    return dict(page=PAGE[cap["id"]], why=cap.get("why", cap["purpose"]),
                when=(f"{cap['name']} step '{st['name']}': {st['trigger']}" if st else "When personal data or critical assets are shared with another organisation."),
                who=raci_text(st["raci"]) if st else raci_text({"OWN": "A", "STW": "R", "DPO": "C"}),
                steps=(st["steps"] if st else ["Agree the purpose and legal gateway with the other parties and your DPO.",
                       "Answer every question in the template; mark any that do not apply as 'not applicable' with a reason.",
                       "Link the agreement to the catalogue record of the shared asset, and set a review date."]),
                reqs=", ".join(st["reqs"]) if st else "DAM-R02 (legal gateway in the catalogue record)")

def ctx_act(pb, tid):
    acts = [a for a in pb.get("activities", []) if tid in a.get("templates", [])]
    a = acts[0] if acts else None
    return dict(page="capabilities.html", anchor_act=a["id"] if a else pb["id"],
                why=pb.get("why", ""), when=(STAGE_LABEL[a["stage"]] + f" ({a['id']}: {a['title']})") if a else "",
                who=raci_text(a["raci"]) if a else pb.get("owner", ""), steps=a["steps"] if a else [],
                reqs=", ".join(a.get("reqs", [])) if a else "", goal=a["goal"] if a else "", evidence=a.get("evidence", "") if a else "",
                measure=a.get("measure", "") if a else "")

TEMPLATES = []
for cap in P["capabilities"]:
    for t in cap["templates"]:
        TEMPLATES.append((cap["id"], t, ctx_cap(cap, t["id"]) if t["id"] not in ("T-GOV-1", "T-GOV-2", "T-GOV-3", "T-GOV-4", "T-GOV-5") else None))
for pb in CP["playbooks"]:
    for t in pb.get("templates", []):
        TEMPLATES.append(("cpb", t, ctx_act(pb, t["id"])))
for grp, page in (("leader", "leading.html"), ("learning", "learning.html")):
    for t in CP[grp]["templates"]:
        TEMPLATES.append(({"leader": "ldr", "learning": "lrn"}[grp], t,
                          dict(page=page, why=CP[grp]["intro"], when=("Your first year leading data asset management: plan at the start, review at 30, 60 and 90 days, 6 and 12 months."
                                if grp == "leader" else "Whenever you finish a module, course or piece of practice."),
                               who="The person leading the capability, with their sponsor." if grp == "leader" else "You, with your line manager.",
                               steps=[], reqs="")))

SHORT = {"T-GOV-6": "Sharing agreement", "T-CAT-1": "Designation log", "T-CAT-2": "Catalogue record", "T-CAT-3": "Annual review",
         "T-CAT-4": "Entities", "T-DQ-1": "DQ rules", "T-DQ-2": "DQ issues", "T-DQ-3": "DQ statement", "T-STR-1": "Prioritisation",
         "T-PRC-1": "", "T-PRC-2": "RFI responses", "T-PRC-3": "Evaluation", "T-PRC-4": "PoC tests", "T-RSK-1": "Data risks",
         "T-SUP-1": "Third-party data", "T-SKL-1": "Skills plan", "T-ENG-1": "User feedback", "T-MAT-1": "Maturity plan",
         "T-INV-1": "Business case", "T-ASR-1": "Checkpoints", "T-LEG-1": "", "T-HND-1": "Handover", "T-BEN-1": "Benefits",
         "T-EXT-1": "Exit plan", "T-LDR-1": "", "T-LDR-2": "Checkpoint review", "T-LRN-1": "CPD log"}
SUBSHORT = {"Functional requirements": "Functional", "Non-functional requirements": "Non-functional", "Contract clauses": "Clauses",
            "Assets in the system": "Assets", "Reconciliation": "Reconciliation", "Switch-off checklist": "Switch-off",
            "Aims": "Aims", "Outcomes and targets": "Outcomes", "Plan": "Plan", "Maturity": "Maturity", "Risks": "Risks"}

CAT2_ADD = ["publisher", "accrualPeriodicity", "personalData"]
EXTRA_LISTS["Frequency"] = ([r["label"] for r in csv.DictReader(io.StringIO(_rd(os.path.join(DCAT_DIR, "codelists.csv")))) if r["codelist"] == "frequency"], "V", "DCAT-AP UK frequency code list.", G.dcat_cl("frequency"))
EXTRA_LISTS["PersonalData"] = ([r["label"] for r in csv.DictReader(io.StringIO(_rd(os.path.join(DCAT_DIR, "codelists.csv")))) if r["codelist"] == "personal-data"], "V", "DCAT-AP UK personal-data code list.", G.dcat_cl("personal-data"))
def cat2_added():
    out = []
    for key, lst, ex, d in (("publisher", None, "Department for Digital, Culture, Media and Sport", "The organisation responsible for making the asset available. Mandatory in DCAT-AP UK."),
                            ("accrualPeriodicity", "Frequency", "Monthly", "How often the asset is updated. Mandatory in DCAT-AP UK."),
                            ("personalData", "PersonalData", "Personal data", "Whether the data is about identifiable living people, and in what form. Mandatory for critical data assets in DCAT-AP UK.")):
        f = dict(h=f"{DCAT_LABEL.get(key, key)} ({key})", t="List" if lst else "Text", ob="M", w=18, o="ADD", ex=ex,
                 d=d + " Added: the playbook template lacks it, and a catalogue import fails without it.", tip=d[:255], dc=(f"DCAT-AP UK {key}", G.dcat_p(key)))
        if lst: f.update(lst=lst, strict=True)
        out.append(f)
    return out

def make_sheet(tid, tname, sub, fields, ctx, mode, note):
    key = tid + (":" + sub if sub else "")
    nm = f"{tid} {SUBSHORT.get(sub, sub) if sub else SHORT.get(tid, tname)}".strip()[:31]
    specs = []
    for fld in fields:
        specs += derive(tid, fld)
        if tid == "T-CAT-2" and fld == "identifier": specs += cat2_added()
    # IDs
    idp = None
    first = specs[0]["h"]
    if (key, first) in ID_PREFIX or (tid, first) in ID_PREFIX:
        idp = ID_PREFIX.get((key, first)) or ID_PREFIX[(tid, first)]
        specs[0].update(ob="M", tip="Filled in for you. Do not change it: other sheets point to it.")
    # make headers unique within a sheet
    seen = {}
    for s in specs:
        if s["h"] in seen: seen[s["h"]] += 1; s["h"] = f"{s['h']} ({seen[s['h']]})"
        else: seen[s["h"]] = 1
    anchor = f"#{tid}"
    page = (ctx or {}).get("page", "governance.html")
    title = f"{tname} ({tid})" + (f": {sub}" if sub else "")
    return dict(key=tid, name=nm, title=title, idp=idp, rows=200, anchor=anchor, page=page, stage=(ctx or {}).get("when", "")[:60],
                stage_anchor=anchor, purpose=(note or tname) if not sub else f"{sub}: part of {tname}.", fields=specs, ctx=ctx, mode=mode)

CPB_OF = {t["id"]: (pb["id"], pb["short"]) for pb in CP["playbooks"] for t in pb.get("templates", [])}
GROUPS = {}
def group_of(cid, tid):
    if cid in ("gov", "cat", "dq"): return {"gov": "01-governance", "cat": "02-cataloguing", "dq": "03-quality"}[cid]
    if cid == "ldr": return "17-leading"
    if cid == "lrn": return "18-learning"
    order = [pb["id"] for pb in CP["playbooks"]]
    pid, short = CPB_OF[tid]
    return f"{4 + order.index(pid):02d}-{short.lower()}"
HOW = {}
for cid, t, ctx in TEMPLATES:
    tid = t["id"]
    if ctx is None:  # T-GOV-1..5: the hand-written specification
        continue
    subs = [(s["name"], s.get("fields")) for s in t["sheets"]] if "sheets" in t else [(None, t["fields"])]
    for sub, flds in subs:
        sh = make_sheet(tid, t["name"], sub, flds, ctx, t["mode"], t.get("note"))
        GROUPS.setdefault(group_of(cid, tid), []).append(sh)
        steps = list(ctx.get("steps") or [])
        steps += ["Use the next empty row. Fill the white cells; select a cell to see what to put in it.",
                  "Pick from the drop-downs where there is one. Grey columns are worked out for you.",
                  "Record roles (post titles), not names, in anything you share or publish."]
        HOW[sh["name"]] = ((t.get("note") or t["name"]) + (f" Goal: {ctx['goal']}" if ctx.get("goal") else ""),
                           ctx.get("why", ""), ctx.get("when", ""), ctx.get("who", ""), steps,
                           "#" + (ctx.get("anchor_act") or tid), ctx.get("reqs", ""), ctx.get("page"))

# cross-template lookups when the referenced sheet is in the same workbook
def add_lookups(sheets):
    by_key = {}
    for s in sheets: by_key.setdefault(s["key"], s)
    def col_of(sheet, header):
        hs = [f["h"] for f in sheet["fields"]]
        from openpyxl.utils import get_column_letter
        return get_column_letter(hs.index(header) + 1)
    for s in sheets:
        hs = [f["h"] for f in s["fields"]]
        rules = []
        if s["key"] == "T-DQ-2" and "T-DQ-1" in by_key: rules.append(("Rule ID", by_key["T-DQ-1"], "Rule ID", "Rule found in DQ rules"))
        if s["key"] in ("T-PRC-3", "T-PRC-4"):
            fr = [x for x in sheets if x["key"] == "T-PRC-1" and "Requirement ID" in [f["h"] for f in x["fields"]]]
            for x in fr: rules.append(("Requirement ID", x, "Requirement ID", f"Found in {x['name'][8:]}"))
        if s["key"] == "T-RSK-1" and "T-GOV-4" in by_key: rules.append(("Exception reference", by_key["T-GOV-4"], "Exception ID", "Exception found"))
        reg = by_key.get("T-GOV-2") or by_key.get("ASSETS")
        if s["key"] not in ("T-GOV-2", "ASSETS") and reg and "Asset identifier" in hs:
            rules.append(("Asset identifier", reg, "Asset identifier", "Asset in ownership register" if reg["key"] == "T-GOV-2" else "Asset in your list"))
        for (h, tgt, th, label) in rules:
            if h not in hs: continue
            tl = col_of(tgt, th)
            s["fields"].append(dict(h=label, t="Text", ob="CALC", o="CALC", w=14,
                                    f=f"=IF({{c:{h}}}{{r}}=\"\",\"\",IF(COUNTIF('{tgt['name']}'!${tl}$8:${tl}$207,{{c:{h}}}{{r}})>0,\"Yes\",\"Not found\"))",
                                    d=f"Checks the {h.lower()} exists on the {tgt['name']} sheet."))

def emit(group, sheets, title, include_tgov):
    allsheets = (copy.deepcopy(G.SHEETS) if include_tgov else []) + sheets
    add_lookups(allsheets)
    lists = dict(G.LISTS); lists.update(EXTRA_LISTS)
    used = {f.get("lst") for s in allsheets for f in s["fields"] if f.get("lst")}
    lists = {k: v for k, v in lists.items() if k in used or k in ("CadenceMonths", "AgentRole", "Cadence")}
    terms = sorted({*G.GLOSSARY_TERMS, "purpose", "scope-tests", "cde", "dimension", "moscow", "issues-framework", "dq-statement", "dqv", "data-contract", "rfi", "tender", "poc", "exit-plan", "cpd", "maturity"})
    how = {s["name"]: HOW[s["name"]] for s in sheets if s["name"] in HOW}
    mod = f"# generated by gen_all.py from the playbooks repository; do not edit\nfrom tgov_spec import DCAT, GLOSSARY, GOV, HUB, PB, PB_GLOSSARY_CSV  # noqa: F401 -- read by the builder as S.<name>\nimport tgov_spec as _G\nTITLE = {title!r}\nSHEETS = {_py(allsheets)}\nLISTS = {_py(lists)}\nGLOSSARY_TERMS = {terms!r}\nHOW = {_py(how)}\n"
    _wr(os.path.join(OUTDIR, f"spec_{group.replace('-', '_')}.py"), mod)
    return len(allsheets), sum(len(s["fields"]) for s in allsheets)

os.makedirs(OUTDIR, exist_ok=True)
# ------------------------------------------------------------------ proposed: taxonomy and reference data (Taxonomy Oversight Group material, unpublished)
BPF = [("Purpose", "There must be clarity about the role of the taxonomy and the problem it solves; built for its users and understandable with little or no training."),
       ("Simplicity", "Challenge any extra level of detail that has no compelling purpose: an unnecessarily complex taxonomy puts users off."),
       ("Balance", "Groupings should be broadly balanced, with no empty categories (long unambiguous lists such as countries are an exception)."),
       ("Ownership and governance", "A clear owner and governance policies: who does what, how changes are made, and how users suggest improvements."),
       ("Accessibility", "Hosted where users can reach it, clearly signposted, and downloadable in accessible formats."),
       ("Supported", "Backed by a thesaurus so synonyms are not added as new terms; no new term without formal review."),
       ("Well defined terms", "Terms are unambiguous and mutually exclusive, with room for 'not elsewhere classified' entries."),
       ("Revision and maintenance", "A regular, resourced revision process; every change goes through a defined review."),
       ("Metadata", "Appropriate metadata about the taxonomy, for example title, subject, description, coverage, date, creator and format."),
       ("Communication strategy", "Changes (new, deleted, merged and split terms) are communicated regularly, with a chance for users to contribute."),
       ("Future proof", "Able to evolve and take in new terms without losing its structure.")]
EXTRA_LISTS["RAG"] = (["Green: fully meets", "Amber: partly meets", "Red: does not meet"], "P", "RAG status used by the Taxonomy Oversight Group's evaluation template.", PB + "knowledge.html")
EXTRA_LISTS["Recommend"] = (["Endorse", "Endorse with conditions", "Do not endorse yet"], "P", "Outcome of a taxonomy or reference data evaluation.", PB + "knowledge.html")
EXTRA_LISTS["RegStatus"] = (["Candidate", "Under review", "Endorsed", "Deprecated", "Retired"], "P", "Lifecycle status of a registry entry.", PB + "knowledge.html")
EXTRA_LISTS["KindTaxRef"] = (["Taxonomy", "Code list or controlled vocabulary", "Reference data set", "Classification"], "P", "What is being registered or evaluated.", PB + "knowledge.html")
def _f(h, d, t="Text", ob="R", lst=None, strict=True, w=24, ex="(plain English)", o="ADD"):
    f = dict(h=h, t=t, ob=ob, w=w, o=o, d=d + " Proposed: from Taxonomy Oversight Group material, not yet in the playbooks.", tip=d[:255], ex=ex)
    if lst: f.update(lst=lst, strict=strict, t="List")
    return f
TAX_EVAL = dict(key="T-TAX-1", name="T-TAX-1 Evaluation", title="Taxonomy or reference data evaluation (T-TAX-1, proposed)", idp=None, rows=50,
    anchor="", page="knowledge.html", stage="", stage_anchor="", purpose="Score a taxonomy, code list or reference data set against the 11 principles of the Taxonomy Best Practice Framework before it is endorsed for use across government.",
    mode="Both", ctx={"page": "knowledge.html"}, prefill={"Principle": [p for p, _ in BPF], "What the principle asks": [d for _, d in BPF]}, fields=[
      _f("Principle", "One of the 11 principles of the Taxonomy Best Practice Framework. Filled in for you.", ob="M", w=22, ex="Purpose"),
      _f("What the principle asks", "The principle in brief. Filled in for you.", ob="O", w=48, ex="There must be clarity about the role of the taxonomy."),
      _f("RAG", "Green if the taxonomy fully meets the principle, amber if partly, red if not.", ob="M", lst="RAG", w=16, ex="Green: fully meets"),
      _f("Explanation and evidence", "Brief evidence, with links. If amber or red but you still recommend endorsement, say why.", ob="M", w=44),
      _f("Next steps", "What would move the rating to green, and who does it.", w=32),
      _f("Assessed by (role)", "The post or task and finish group that assessed it.", lst="Roles", strict=False, w=20, ex="Data steward"),
      _f("Date", "Date of the assessment, DD/MM/YYYY.", t="Date", w=12, ex="01/04/2027"),
    ])
TAX_REG = dict(key="T-TAX-2", name="T-TAX-2 Registry entry", title="Taxonomy and reference data registry entry (T-TAX-2, proposed)", idp="REG-", rows=100,
    anchor="", page="knowledge.html", stage="", stage_anchor="", purpose="One row per taxonomy, code list or reference data set: what it is for, how its values are constrained and changed, who looks after it and where to get it.",
    mode="Both", ctx={"page": "knowledge.html"}, fields=[
      _f("Registry ID", "Filled in for you.", ob="M", w=10, ex="REG-001"),
      _f("Name", "The taxonomy or reference data set's name.", ob="M", w=26, ex="Country and territory codes"),
      _f("Kind", "Taxonomy, code list or controlled vocabulary, reference data set, or classification.", ob="M", lst="KindTaxRef", w=18, ex="Reference data set"),
      _f("Scope and purpose", "What it covers and the problem it solves.", ob="M", w=36),
      _f("Fields and constraints", "The fields of each entry and their rules, for example unique codes or values drawn from a set.", ob="M", w=36),
      _f("Change policy", "Whether entries can be changed or deleted, or only deprecated, and whether retired identifiers may be reused.", ob="M", w=36, ex="Deprecate, never delete; codes are never reused."),
      _f("How to propose a change", "The route for proposing changes and what a proposal must include.", ob="M", w=30, ex="Issue form on the publisher's repository"),
      _f("Custodian (role or organisation)", "Who receives change requests and decides on them.", ob="M", w=24, ex="Office for National Statistics"),
      _f("Owner (role)", "The post accountable for the taxonomy or data set.", lst="Roles", strict=False, w=20, ex="Data owner"),
      _f("Human-readable location", "Link to where people can read it.", w=28, ex="https://www.example.gov.uk/codes"),
      _f("Machine-readable location", "Link to the machine-readable file or API, and its format.", w=28, ex="CSV and JSON at https://www.example.gov.uk/codes.csv"),
      _f("How users hear about changes", "How changes (new, deleted, merged, split terms) are announced.", w=28),
      _f("Licence", "The licence it is published under.", lst="Licences", w=22, ex="Open Government Licence v3.0"),
      _f("Version", "Current version or date of the data.", w=12, ex="2026-11"),
      _f("Status", "Candidate, under review, endorsed, deprecated or retired.", ob="M", lst="RegStatus", w=14, ex="Candidate"),
      _f("Evaluation reference", "Link or reference to the T-TAX-1 evaluation.", w=18),
      _f("Thesaurus or synonyms", "Where synonyms are recorded, so they are not added as new terms.", ob="O", w=24),
    ])
HOW["T-TAX-1 Evaluation"] = ("An evaluation of a taxonomy, code list or reference data set against the Taxonomy Best Practice Framework (11 principles), as the Taxonomy Oversight Group's task and finish groups assess them.",
    "So that only well-made taxonomies and reference data are endorsed for use across government, and so the evidence for each endorsement is recorded.",
    "Before proposing a taxonomy or reference data set for cross-government endorsement, or when reviewing one already in use.", "A task and finish group, with the custodian.",
    ["Write the taxonomy's name in the sheet title row of your copy, or keep one copy per taxonomy.", "For each principle, pick a RAG status and give brief evidence with links.",
     "If a principle is amber or red but you still recommend endorsement, explain why.", "Add next steps, then record the outcome on the registry entry (T-TAX-2)."], "", "", "knowledge.html")
HOW["T-TAX-2 Registry entry"] = ("A registry of taxonomies and reference data: one row per set, with the registry definition a custodian must publish.",
    "Avoids two sets using the same value with different meanings, or different values with the same meaning; gives one place to find what a value means and how to change it.",
    "When a taxonomy or reference data set is proposed for endorsement, and whenever its custodian, change policy or location changes.", "The custodian, with the governance group that endorses it.",
    ["Use the next empty row: the Registry ID is filled in.", "Describe the scope and purpose, the fields and their constraints, and the change policy.",
     "Name the custodian and the route for proposing changes.", "Link the human-readable and machine-readable versions, and set the status."], "", "", "knowledge.html")
GROUPS_EXTRA = {"19-taxonomy-and-reference-data": [TAX_EVAL, TAX_REG]}

ASSETS_SHEET = dict(key="ASSETS", name="Your assets", title="Your critical data assets", idp=None, rows=200, anchor="#T-CAT-1", page="cataloguing.html",
    stage="", stage_anchor="#T-CAT-1", purpose="List your critical data assets once. The other sheets check every asset identifier against this list.", mode="Both",
    ctx={"page": "cataloguing.html"}, fields=[
      dict(h="Asset identifier", t="Text", ob="M", w=20, o="ADD", ex="DEPT-CDA-0001", dc=("dct:identifier", G.dcat_p("identifier")), tip="The asset's identifier exactly as in your data catalogue. Paste the list from your ownership register or catalogue.", d="The asset's identifier in your own catalogue (DCAT-AP UK dct:identifier)."),
      dict(h="Asset title", t="Text", ob="M", w=34, o="ADD", ex="Outpatient attendances, England", dc=("dct:title", G.dcat_p("title")), tip="The asset's plain English name, as in the catalogue.", d="The asset's name."),
      dict(h="Data owner (role)", t="Text", ob="R", w=24, o="ADD", lst="Roles", strict=False, ex="Data owner", tip="The post accountable for the asset.", d="Post accountable for the asset (DAM-R05).")])
HOW["Your assets"] = ("Your list of critical data assets, typed or pasted once.", "So every sheet can check that the assets it names are real, without retyping them.",
                      "First, before any other sheet: copy the list from your ownership register (T-GOV-2) or your catalogue.", "The person filling in the workbook.",
                      ["Paste the asset identifiers and titles from your ownership register or catalogue.", "Keep it current: add an asset here before you mention it on another sheet."], "#T-CAT-1", "DAM-R01, DAM-R02", "cataloguing.html")
ORDER = ["T-GOV-1 Charter", "T-GOV-2 Ownership", "T-GOV-6", "T-GOV-3 Decisions", "T-GOV-4 Exceptions", "T-GOV-5 Risks", "T-GOV-5 Issues", "T-GOV-5 Actions",
         "T-GOV-5 Assumptions", "T-GOV-5 Dependencies", "T-CAT-1", "T-CAT-2", "T-CAT-4", "T-CAT-3", "T-DQ-1", "T-DQ-2", "T-DQ-3"]
def order_key(s):
    for i, k in enumerate(ORDER):
        if s["name"].startswith(k): return i
    return 100
TITLE = {"19-taxonomy-and-reference-data": "Taxonomy and reference data (proposed)", "01-governance": "Data governance templates", "02-cataloguing": "Data cataloguing templates", "03-quality": "Data quality templates",
         "17-leading": "Leading data asset management: your first year", "18-learning": "Learning and CPD log"}
EXPORTS = {"01-governance": [("tasks", ["T-GOV-5 Actions", "T-GOV-5 Issues"])], "02-cataloguing": [("catalogue", "T-CAT-2 Catalogue record")],
           "03-quality": [("tasks", ["T-DQ-2 DQ issues"])]}
# Handoff between workbooks, in the order the playbooks use them (governance sets up owners, cataloguing describes, quality measures;
# capability playbooks follow in their published order; leading and learning sit alongside).
WB_ORDER = sorted(GROUPS)
CARRY = {"01-governance": "Copy the Asset identifier and Asset title columns from T-GOV-2 Ownership into the next workbook's Your assets sheet.",
         "02-cataloguing": "Copy the asset identifiers and titles from T-CAT-2 into the next workbook's Your assets sheet.",
         "03-quality": "Keep the same Your assets list; carry open quality issues into governance's Issues sheet if the board must see them."}
NEXT_WB = {g: dict(file=f"{WB_ORDER[i + 1]}.xlsx", title=WB_ORDER[i + 1], carry=CARRY.get(g, "Copy your Your assets list into the next workbook."))
           for i, g in enumerate(WB_ORDER[:-1])}
def emit2(group, sheets):
    inc = group == "01-governance"
    allsheets = (copy.deepcopy(G.SHEETS) if inc else []) + sheets
    has_asset = any("Asset identifier" in [f["h"] for f in s["fields"]] for s in allsheets)
    if has_asset and not inc: allsheets = [copy.deepcopy(ASSETS_SHEET)] + allsheets
    allsheets.sort(key=lambda s: (s["key"] != "ASSETS", order_key(s)))
    add_lookups(allsheets)
    lists = dict(G.LISTS); lists.update(EXTRA_LISTS)
    used = {f.get("lst") for s in allsheets for f in s["fields"] if f.get("lst")}
    lists = {k: v for k, v in lists.items() if k in used or k in ("CadenceMonths", "AgentRole", "Cadence")}
    terms = sorted({*G.GLOSSARY_TERMS, "purpose", "scope-tests", "cde", "dimension", "moscow", "issues-framework", "dq-statement", "dqv", "data-contract", "rfi", "tender", "poc", "exit-plan", "cpd", "maturity"})
    how = {s["name"]: HOW[s["name"]] for s in allsheets if s["name"] in HOW}
    if group in TITLE: title = TITLE[group]
    else:
        pid, short = next(v for t, v in CPB_OF.items() if any(s["key"] == t for s in sheets))
        title = f"{short}: capability playbook templates"
    title += " (" + ", ".join(sorted({s["key"] for s in allsheets if s["key"] != "ASSETS"})) + ")"
    mod = (f"# generated by gen_all.py from the playbooks repository; do not edit\nfrom tgov_spec import DCAT, GLOSSARY, GOV, HUB, PB, PB_GLOSSARY_CSV  # noqa: F401 -- read by the builder as S.<name>\nTITLE = {title!r}\nGROUP = {group!r}\n"
           f"SHEETS = {_py(allsheets)}\nLISTS = {_py(lists)}\nGLOSSARY_TERMS = {terms!r}\nHOW = {_py(how)}\n"
           f"EXPORTS = {EXPORTS.get(group, [])!r}\nNEXT_WORKBOOK = {NEXT_WB.get(group)!r}\n")
    _wr(os.path.join(OUTDIR, f"spec_{group.replace('-', '_')}.py"), mod)
    return title, len(allsheets), sum(len(s["fields"]) for s in allsheets)
for f_ in os.listdir(OUTDIR):
    if f_.startswith("spec_"): os.remove(os.path.join(OUTDIR, f_))
GROUPS.update(GROUPS_EXTRA)
WB_ORDER[:] = sorted(GROUPS)
NEXT_WB.clear(); NEXT_WB.update({g: dict(file=f"{WB_ORDER[i + 1]}.xlsx", title=WB_ORDER[i + 1], carry=CARRY.get(g, "Copy your Your assets list into the next workbook.")) for i, g in enumerate(WB_ORDER[:-1])})
report = {g: emit2(g, copy.deepcopy(GROUPS[g])) for g in sorted(GROUPS)}
_wr(os.path.join(OUTDIR, "gen_report.json"), json.dumps({"report": report, "rules": {"splits": list(SPLITS), "special": list(SPECIAL_ENUM), "calc": [list(k) for k in CALC]}}, indent=1))
for g, v in report.items(): print(g, v)
