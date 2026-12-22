"""The only web addresses the window can open. Nothing is ever sent by VaarthAI itself."""

# Report a problem: the form's public responder link and its two entry numbers.
# While REPLACE is in the link, the action stays hidden everywhere.
FORM_URL = "https://docs.google.com/forms/d/e/REPLACE_WITH_FORM_ID/viewform"
FORM_ENTRIES = {"kind": "entry.0", "details": "entry.0"}

REPO = "Hoppdie/vaarthAI"
SOURCE_URL = f"https://github.com/{REPO}"
LICENCE_URL = f"https://github.com/{REPO}/blob/main/LICENSE"


def can_report() -> bool:
    return "REPLACE" not in FORM_URL
