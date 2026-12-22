"""The only web addresses the window can open. Nothing is ever sent by VaarthAI itself."""

# Report a problem: the form's public responder link and its two entry numbers.
# While REPLACE is in the link, the action stays hidden everywhere.
FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLSfTUHrvn5YmWldh0CSXsHkBukn7rC5_SRIr0cZhy6AWbKqTPg/viewform"
FORM_ENTRIES = {"kind": "entry.313431469", "details": "entry.1963549554"}

REPO = "Hoppdie/vaarthAI"
SOURCE_URL = f"https://github.com/{REPO}"
LICENCE_URL = f"https://github.com/{REPO}/blob/main/LICENSE"


def can_report() -> bool:
    return "REPLACE" not in FORM_URL
