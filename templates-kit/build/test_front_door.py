import os, sys, subprocess, socket, time, atexit, pathlib
# defect S1 (1 Dec 2026): the test needed a server started by hand, which the README did not say.
# It now serves KIT_DIR itself on PORT unless something is already listening there.
_PORT = int(os.environ.get("PORT", "8765"))
if socket.socket().connect_ex(("127.0.0.1", _PORT)) != 0:
    _srv = subprocess.Popen([sys.executable, "-m", "http.server", str(_PORT), "--bind", "127.0.0.1"],
                            cwd=os.environ.get("KIT_DIR", ".."), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(_srv.terminate)
    for _ in range(50):
        if socket.socket().connect_ex(("127.0.0.1", _PORT)) == 0: break
        time.sleep(0.1)
import asyncio, csv, io
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        await pg.goto("http://127.0.0.1:" + os.environ.get("PORT","8765") + "/index.html"); await pg.wait_for_selector("#tasks label")
        res = []
        await pg.click("label[for=task-return]"); txt = await pg.inner_text("#route-out")
        res.append(("route lists governance then cataloguing", "Data governance" in txt and txt.index("Data governance") < txt.index("Data cataloguing")))
        res.append(("route has a handoff", "Then:" in txt or "open Data cataloguing" in txt))
        await pg.select_option("#src-kind", "dcat"); await pg.set_input_files("#src-file", "/tmp/fd_data.csv")
        await pg.select_option("#tgt-wb", "02-cataloguing"); await pg.select_option("#tgt-sheet", "T-CAT-2 Catalogue record")
        async with pg.expect_download() as dl:
            await pg.click("#go"); await pg.click("text=Download the rows (CSV)")
        path = await (await dl.value).path(); rows = list(csv.reader(io.StringIO(pathlib.Path(path).read_text(encoding="utf-8-sig"))))
        h = rows[0]; r1 = dict(zip(h, rows[1], strict=True)); r2 = dict(zip(h, rows[2], strict=True))
        exp = {"Title (title)": "Outpatient attendances", "Identifier (identifier)": "A-1", "Access rights (accessRights)": "Internal to the public sector",
               "Security classification (securityClassification)": "OFFICIAL", "Personal data (personalData)": "Pseudonymised",
               "Licence (licence)": "Open Government Licence v3.0", "Update frequency (accrualPeriodicity)": "Monthly", "Created (dateCreated)": "01/04/2024",
               "Time period covered (temporalCoverage)": "2024-04-01/2025-03-31", "Media type (mediaType)": "text/csv", "Contact point (team or form)": "Team inbox form"}
        for k, v in exp.items(): res.append((f"row1 {k}", r1.get(k) == v or (k, r1.get(k))))
        res.append(("row2 quoted comma and newline kept", r2["Title (title)"] == "Prescriptions, England" and r2["Description (description)"] == "Line one\nline two"))
        res.append(("row2 bare codes decoded", (r2["Access rights (accessRights)"], r2["Personal data (personalData)"], r2["Update frequency (accrualPeriodicity)"]) == ("Open", "No personal data", "Quarterly")))
        out = await pg.inner_text("#prefill-out"); res.append(("missing musts reported", "Still to fill in" in out))
        # handoff between workbooks: a Your assets list from the governance ownership sheet saved as CSV (banner rows above the header)
        own = "Data governance templates,,\nOne row per asset,,\n,,\n,,\nExample of a filled-in row,,\nDHSC-CDA-0042,Outpatient attendances,Hybrid model\nAsset identifier,Asset title,Ownership option\nA-1,Outpatients,Hybrid model\nA-2,Prescriptions,IAO model\n"
        pathlib.Path("/tmp/own.csv").write_text(own)
        await pg.set_input_files("#src-file", "/tmp/own.csv"); await pg.select_option("#tgt-wb", "06-risk"); await pg.select_option("#tgt-sheet", "Your assets")
        async with pg.expect_download() as dl2:
            await pg.click("#go"); await pg.click("text=Download the rows (CSV)")
        rows2 = list(csv.reader(io.StringIO(pathlib.Path(await (await dl2.value).path()).read_text(encoding="utf-8-sig"))))
        res.append(("handoff: banner rows skipped, header found", rows2[1][:2] == ["A-1", "Outpatients"] and len(rows2) == 3 or rows2))
        # XSS: a script in a cell must stay text
        pathlib.Path("/tmp/x.csv").write_text("Asset identifier,Asset title\n<img src=x onerror=alert(1)>,t\n")
        await pg.set_input_files("#src-file", "/tmp/x.csv"); await pg.click("#go"); await pg.click("summary")
        res.append(("no element injected from file content", await pg.locator("#prefill-out img").count() == 0))
        await pg.set_viewport_size({"width": 390, "height": 844}); await pg.screenshot(path="/tmp/fd_mobile.png", full_page=False)
        await pg.set_viewport_size({"width": 1280, "height": 900}); await pg.goto("http://127.0.0.1:" + os.environ.get("PORT","8765") + "/index.html#route"); await pg.wait_for_selector("#tasks label")
        await pg.click("label[for=task-setup]"); await pg.screenshot(path="/tmp/fd_desk.png", full_page=True)
        res.append(("no script errors", not errs or errs))
        for n, ok in res: print("PASS" if ok is True else "FAIL", n, "" if ok is True else ok)
        await b.close()
asyncio.run(main())
