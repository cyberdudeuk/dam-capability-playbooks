"""Which Data Management Best Practice Guidance principle each template evidences (requirement R-17).

Source: Data Management Best Practice Guidance, baselined draft (26 March 2024), Reference & Master Data
Working Group. Its six principles are summarised here in one line each; the guidance itself is not yet
published, so nothing longer is quoted.

The builder adds a "Best-practice principles it evidences" column to each workbook's How to fill in sheet,
and test_all.py checks that every template ID below exists and every principle key is one of PRINCIPLES.
"""

PRINCIPLES = {
    "owned": "Data is owned: someone accountable is named for it.",
    "trusted": "Data is trusted and comes from a single, authoritative source.",
    "compliant": "Data is handled lawfully and ethically.",
    "interoperable": "Data uses common standards so it can be shared and joined.",
    "described": "Data is described and understood, so people can find and use it.",
    "secure": "Data is secure and protected.",
}

# Template ID -> the principle keys it gives evidence for, strongest first.
# A template may evidence several principles; leave one out rather than guess.
TEMPLATE_PRINCIPLES = {
    # TODO(playbooks maintainer): map the 34 template IDs (T-GOV-1 ... T-TAX-2) to keys of PRINCIPLES.
}


def principles_for(template_id):
    """The principle summaries for a template, as one line each, or "" when it is not mapped."""
    return "\n".join(PRINCIPLES[k] for k in TEMPLATE_PRINCIPLES.get(template_id, []))
