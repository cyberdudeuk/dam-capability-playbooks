# DAM templates kit (moved)

> **Moved to the Data Asset Management Hub on 1 December 2026.** The kit is maintained and published in the Hub
> repository (`templates-kit/`), at https://gds-dtx.github.io/data-asset-management-hub/playbooks/templates-kit/.
> This copy is frozen at 0.1.0 for sandbox experiments and is not published: this site's old kit address forwards
> to the Hub (D-081). Make changes in the Hub, or try them here and bring them over in a managed release.


Fill-in workbooks for every template in the DAM capability playbooks, and a front door that routes people to the
right workbook and fills sheets from what they already hold.

Status: draft 0.1.0 for review (1 December 2026). Prototype, not official guidance.

## What is here

| Path | What it is |
| --- | --- |
| `index.html` | The front door: pick what you are doing and get the workbooks in order; turn a file you already hold (a catalogue export, an earlier sheet saved as CSV) into rows for the next sheet; download any workbook. Files are read in the browser and never uploaded. |
| `catalog.json` | Every workbook, sheet and column the front door uses, generated from the specifications. |
| `01-governance.xlsx` … `19-taxonomy-and-reference-data.xlsx` | One workbook per capability, with an OpenDocument copy of each. |
| `build/` | The generator, the specifications it writes, the workbook builder, the export sheets and the tests. |
| `vendor/dcat-ap-uk/` | The DCAT-AP UK files the build reads: code lists, data dictionary and property anchors, copied from the DCAT-AP UK downloads on 1 December 2026. |

Workbooks 01 to 18 cover the 32 templates in `content/playbooks.yaml` and `content/capability-playbooks.yaml`.
Workbook 19 (taxonomy and reference data) is **proposed**: it comes from Taxonomy Oversight Group material that is
not yet published, and is not in the playbooks.

## How each workbook helps people

- **Start here** gives the route: the sheets in the order the playbook's steps use them, with when and who.
- **Every sheet** has a prompt on every cell, drop-downs for closed lists, an example row, header colours for
  must, should and optional (optional columns fold away), worked-out columns for checks, and a link to the next
  sheet or, on the last sheet, the next workbook and what to carry over.
- **Exports**: the cataloguing workbook lays catalogue records out as DCAT-AP UK's import template, with headings
  for the catalogue tool chosen (17 tools, from DCAT-AP UK's crosswalks). The governance and quality workbooks lay
  actions and issues out for Jira, Azure Boards or a generic task list.
- **Reference sheets**: How to fill in, Data dictionary (with glossary and DCAT-AP UK links), Glossary,
  Requirements (DAM-R01 to R16, linked to GOV.UK), Version history and Lists. Each list is recorded as a registry
  entry: scope, status, custodian, change policy and version.

## Rebuild

Needs Python 3.11+, `openpyxl` and `pyyaml`, and LibreOffice for recalculation and the OpenDocument copies.

```bash
python3 tools/build.py                         # builds site/, including site/data
cd templates-kit/build
PB_DATA=../../site/data python3 gen_all.py ../.. specs
for f in specs/spec_*.py; do g=$(basename $f .py); n=${g#spec_}; \
  PYTHONPATH=specs SPEC=$g python3 build_tgov.py ../${n//_/-}.xlsx ../../site/data; done
python3 gen_catalog.py ../catalog.json
```

Then recalculate each workbook (so cached values are present) and convert to OpenDocument with LibreOffice.

Before you push, run the repository's linters from its root, as CI does: `ruff check . && npx eslint .` (D-077).

## Checks

| Test | What it proves |
| --- | --- |
| `test_tgov.py` | 51 behaviour checks on the governance logs, 9 checks that the pilot review's adopted comments stay adopted, plus links and no formula pointing at a missing sheet |
| `test_all.py` | Calculations and cross-sheet lookups in the generated workbooks; every drop-down names a defined list; every template sheet has prompts and a next-step link; the best-practice principle mapping (`build/principles.py`) names only real templates and principles and shows on How to fill in |
| `test_exports.py` | 26 checks on the catalogue and task exports: tool headings, code conversion, dates, periods, packing rows to the top |
| `test_front_door.py` | 19 checks on the front door, including CSV quoting, code decoding, banner rows, and that file content is never treated as markup. Serves the kit itself on `PORT` if nothing is listening |

Each test has been shown to fail when its fault is put back. The tests read `RECALC` (a LibreOffice
recalculation helper) and, for the front door, `KIT_DIR` and `PORT`.

## Upkeep

About an hour after each playbooks release: regenerate, rebuild, run the tests and look over one workbook of each
kind. Refresh `vendor/dcat-ap-uk/` when DCAT-AP UK changes its code lists or properties. Nothing runs on a
schedule, and nothing needs a paid service.

## Contact

Use the Hub's [contact form](https://gds-dtx.github.io/data-asset-management-hub/index.html#say--contact).
