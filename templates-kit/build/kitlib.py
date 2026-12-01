"""Small helpers shared by the builder and its tests."""
from urllib.parse import urlparse


def custodian(src):
    # defect C1 (1 Dec 2026, CodeQL): a substring test let any URL that merely contained "gov.uk" pass as GOV.UK
    u = urlparse(src or ""); host = (u.hostname or "").lower()
    if host == "cyberdudeuk.github.io" and u.path.startswith("/dcat-ap-uk/"): return "DCAT-AP UK maintainer"
    if host == "gov.uk" or host.endswith(".gov.uk"): return "GOV.UK guidance owner (see source)"
    return "DAM capability playbooks maintainer"
