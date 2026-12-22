"""Turns the controller's error strings into what happened and what to do next."""

import re

# (pattern in the raw message, what happened, what to do)
_KNOWN = (
    (r"4551|application control", "Windows blocked a file VaarthAI needs",
     "Smart App Control doesn’t recognise PyTorch, which runs the speech model, so dictation can’t start on this PC. "
     "Nothing you did caused this."),
    (r"out of memory", "The graphics card is out of memory",
     "Close a game or another app that uses the graphics card, then dictate again."),
    (r"connect|offline|resolve|huggingface|localentrynotfound", "The speech model didn’t finish downloading",
     "Check the internet connection, then restart VaarthAI. The download needs about 3.5 GB of free space."),
    (r"^engine failed", "The speech model couldn’t start",
     "Restart VaarthAI. If it happens again, report the problem and include the technical details."),
    (r"^word list problem", "Your word list has a mistake in it",
     "Open Dictionary to see where. Until it is fixed, only the included words are used."),
    (r"stopped sending", "The microphone stopped working",
     "Check that it is connected, then dictate again. What it heard is in Last result."),
    (r"^stopped after", "Stopped after 10 minutes", "What you said is in Last result."),
    (r"^couldn't save settings", "Settings weren’t saved",
     "Another program has the settings file open. The change works now, and VaarthAI keeps trying to save it."),
    (r"^mic error", "VaarthAI couldn’t use the microphone",
     "Choose another one in Settings, or allow microphone access for desktop apps in Windows privacy settings."),
    (r"^typing failed", "VaarthAI couldn’t type the text",
     "Copy it from Last result and paste it. Windows won’t let VaarthAI type in apps running as administrator."),
    (r"^part of the recording", "Part of that recording is missing",
     "VaarthAI couldn’t turn all of it into text. Check Last result and say the missing part again."),
    (r"^couldn't save that recording", "That recording wasn’t saved",
     "The text is fine, but its recording couldn’t be written to the data folder."),
    (r"^transcribe failed", "VaarthAI couldn’t turn that recording into text",
     "Say it again. If it keeps happening, report the problem."),
    (r"^couldn't save glossary", "The word wasn’t saved",
     "The dictionary file has a formatting mistake, so VaarthAI left it unchanged."),
    (r"^couldn't open data store", "Recordings can’t be saved",
     "VaarthAI can’t write to its data folder. Dictation still works, and nothing is being saved."),
    (r"^couldn't delete", "Some recordings weren’t deleted",
     "Another program has them open. Close it, then delete them again."),
)


def explain(raw: str) -> tuple[str, str]:
    for pattern, title, advice in _KNOWN:
        if re.search(pattern, raw, re.IGNORECASE):
            return title, advice
    return "Something went wrong", "Try again. If it keeps happening, report the problem."


_NOT_TYPED = {  # inject.NotTyped reasons
    "moved": ("Not typed, because you switched windows", "Copy the text from Last result and paste it where it should go."),
    "password": ("Not typed into a password box", "VaarthAI never types there. The text is in Last result."),
    "admin": ("Windows won’t let VaarthAI type in that app",
              "It is running as administrator. Copy the text from Last result and paste it there."),
    "nowhere": ("There was nowhere to type the text", "Click where the text should go, then copy it from Last result and paste it."),
    "stopped": ("Not typed, because dictation was paused", "The text is in Last result."),
    "key": ("Not typed, because you pressed another key", "The text is in Last result."),
    "partly": ("Only part of the text was typed", "The whole text is in Last result."),
}


# the pill has room for a few words; the advice goes in its tooltip
_PILL = {
    "moved": "You switched windows",
    "password": "Not typed: password box",
    "admin": "Can’t type in this app",
    "nowhere": "Nowhere to type",
    "stopped": "Paused, so not typed",
    "key": "Another key was pressed",
    "partly": "Only partly typed",
}


def not_typed_short(reason: str) -> tuple[str, str]:
    return _PILL.get(reason, _PILL["nowhere"]), not_typed(reason)[1]


def not_typed(reason: str) -> tuple[str, str]:
    return _NOT_TYPED.get(reason, _NOT_TYPED["nowhere"])
