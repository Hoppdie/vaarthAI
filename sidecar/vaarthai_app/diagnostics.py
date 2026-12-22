"""Safe diagnostics for "Report a problem", and the links that carry them.

Pure functions only: nothing here reads the machine, opens a browser or uses the
network. The app collects a few facts, shows `Report.details` to the user word
for word, and opens `Report.url` only when they press the button.

Two rules keep private data out:
  * every fact must match a strict pattern, otherwise it becomes "unknown";
  * an error is sent as class + code. Its message is added only for engine
    start-up errors (no dictated text exists yet) and only after scrub(), which
    prefers losing words to leaking them.

Self-test: python diagnostics.py
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from urllib.parse import quote, urlsplit

# Windows can cut a link at 2,083 characters while handing it to the browser;
# Google itself answered up to 8,190 and refused 8,309 when measured.
MAX_URL = 1900
MAX_MESSAGE = 200
MAX_RAW_MESSAGE = 2000  # longer first lines are withheld, not scrubbed

# Must match the options of the form's first question exactly, or Google
# ignores the prefilled choice.
KIND_ENGINE = "VaarthAI won't start, or the engine fails"
KIND_MIC = "It doesn't hear me"
KIND_WORDS = "Wrong English, or it missed a Tamil or slang word"
KIND_TYPING = "The text doesn't appear in my app"
KIND_SLOW = "It's too slow"
KIND_OTHER = "Something else, or an idea"
KINDS = (KIND_ENGINE, KIND_MIC, KIND_WORDS, KIND_TYPING, KIND_SLOW, KIND_OTHER)

# where an error happened -> the answer to preselect (None = let them choose)
STAGES = {
    "engine": KIND_ENGINE,
    "microphone": KIND_MIC,
    "transcribe": KIND_ENGINE,
    "typing": KIND_TYPING,
    "hotkey": None,
    "glossary": None,
}
# The only stage whose message may be sent: later ones can quote dictated text,
# a glossary word, or a microphone called "Priya's AirPods".
MESSAGE_STAGES = {"engine"}

KNOWN_MODELS = {"large-v3", "large-v3-turbo", "medium", "small"}
ENGINE_STATES = {"loading", "ready", "failed", "paused"}
APP_CONTROL = {0: "off", 1: "on", 2: "evaluating"}  # VerifiedAndReputablePolicyState


# ---------- scrubbing ----------

_MODEL_ID = re.compile(r"openai/whisper-[a-z0-9.-]+")
_URL = re.compile(r"\b(?!file:)[a-z][a-z0-9+.-]+://[^\s\"'<>]+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*")
_PATH_START = re.compile(r"(?:file:/+)?(?:[A-Za-z]:[\\/]|[^\s\"'<>|(\[=,;]*[\\/])", re.I)
# file names worth keeping: they say what was blocked or broken, not whose PC it is
_KEEP_FILE = re.compile(
    r"[\\/]([\w.+-]+\.(?:dll|pyd|py|safetensors)"
    r"|(?:config|tokenizer|tokenizer_config|preprocessor_config|generation_config"
    r"|settings|glossary)\.json)(?=$|[\s\"'),.:;])",
    re.A | re.I,
)
_QUOTED = re.compile(r"\"([^\"]*)\"|(?<!\w)'([^']*)'(?!\w)")
_KEEP_QUOTED = re.compile(
    r"(?:[A-Za-z_]\w{0,59}|(?:torch|transformers|numpy|vaarthai_\w+)(?:\.\w+){1,6}"
    r"|cuda:\d|openai/whisper-[a-z0-9.-]+|\[file [\w.+-]+\]|\[\w+\])",
    re.A,
)
_IDS = (
    (re.compile(r"\bS-1-\d+(?:-\d+)+\b"), "[id]"),
    (re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I), "[id]"),
    (re.compile(r"\b(?:hf|gh[a-z]|github_pat|sk)[_-]\w{8,}\b", re.A), "[id]"),
    (re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I), "[id]"),
    (re.compile(r"\b(?:[0-9a-f]{1,4}:){2,}[0-9a-f:]*", re.I), "[address]"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "[address]"),
    (re.compile(r"\b(?:[a-z0-9-]+\.)+(?:com|net|org|co|in|io|ai|dev|app|edu|gov|local|lan|corp|"
                r"internal|home|arpa)\b(?::\d+)?", re.I), "[host]"),
    (re.compile(r"\b[A-Z0-9_]{1,6}~\d\b", re.I), "[name]"),  # 8.3 short name: ADHIYA~1
    (re.compile(r"\b(?=\w*\d)(?=\w*[a-z])\w{24,}\b", re.I | re.A), "[id]"),
    (re.compile(r"\b[0-9a-f]{12,}\b", re.I), "[id]"),
    (re.compile(r"\d{9,}"), "[number]"),
)
_ASCII_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "\t": " "})


def private_words(env: Mapping[str, str]) -> tuple[str, ...]:
    """Names that identify this user or PC, from os.environ. Longest first, so
    "Adhi Kumar" goes before "Adhi"."""
    found = set()
    for key in ("USERNAME", "COMPUTERNAME", "USERDOMAIN", "USERPROFILE", "HOMEPATH"):
        name = re.split(r"[\\/]", env.get(key, "").rstrip("\\/"))[-1].strip()
        if len(name) >= 2:
            found.add(name)
            found.update(p for p in re.split(r"[\s._-]+", name) if len(p) >= 3)
    return tuple(sorted(found, key=lambda w: (-len(w), w)))


def _word_pattern(words: Iterable[str]) -> re.Pattern | None:
    # short names only as whole words: a user called "Art" must not eat "start"
    parts = [re.escape(w) if len(w) >= 4 else rf"(?<!\w){re.escape(w)}(?!\w)"
             for w in words if w]
    return re.compile("|".join(parts), re.I) if parts else None


def _path_end(text: str, start: int, body: int) -> int:
    """Where the path starting at `start` ends. Folder names may contain spaces,
    so an unquoted path runs to a character no file name can hold, even if that
    swallows the rest of the sentence."""
    opener = text[start - 1] if start else ""
    if opener in ("'", '"'):
        close = re.compile(re.escape(opener) + r"(?!\w)").search(text, body)
        if close:
            return close.start()
    stop = re.compile(r"[\"<>|*?:]").search(text, body)
    return stop.start() if stop else len(text)


def _scrub_paths(text: str) -> str:
    out, pos = [], 0
    while m := _PATH_START.search(text, pos):
        start = m.start()
        model = _MODEL_ID.match(text, start)
        if model:
            out.append(text[pos:model.end()])
            pos = model.end()
            continue
        # 'Priya Kumar\\x.dll': a quoted path starts at its quote, not its last space
        for quote_mark in re.finditer(r"(?<!\w)[\"']", text[pos:start]):
            opened = pos + quote_mark.end()
            if quote_mark[0] not in text[opened:start]:
                start = opened
                break
        end = _path_end(text, start, m.end())
        kept = _KEEP_FILE.findall(text[start:end])
        out.append(text[pos:start] + (f"[file {kept[-1]}]" if kept else "[path]"))
        pos = end
    out.append(text[pos:])
    return "".join(out)


def scrub(message: str, words: Iterable[str] = ()) -> str:
    """One line of an error message with everything personal taken out.

    Returns "" if there is nothing left, or if the result still looks unsafe.
    """
    line = next((s for s in str(message).splitlines() if s.strip()), "").strip()
    if len(line) > MAX_RAW_MESSAGE:
        return ""
    names = _word_pattern(tuple(words))
    text = line.translate(_ASCII_QUOTES)
    text = re.sub(r"\\+", r"\\", text)  # repr() doubles them
    if names:
        text = names.sub("[name]", text)
    text = _URL.sub("[link]", text)
    text = _EMAIL.sub("[email]", text)
    text = _scrub_paths(text)
    for pattern, label in _IDS:
        text = pattern.sub(label, text)
    text = _QUOTED.sub(
        lambda m: m[0] if _KEEP_QUOTED.fullmatch(m[1] if m[1] is not None else m[2])
        else "[quoted]", text)
    # Tamil or any other script here is a folder name or a localised Windows
    # message; the error code says the same thing in fewer characters
    text = re.sub(r"[^\x20-\x7e]+", "[text]", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > MAX_MESSAGE:
        text = text[: MAX_MESSAGE - 3].rstrip() + "..."
    return text if _is_clean(text, names) else ""


def _is_clean(text: str, names: re.Pattern | None) -> bool:
    """Last gate: if a rule above missed something obvious, send no message."""
    bare = _MODEL_ID.sub("", text)
    if re.search(r"[\\/@]|[^\x20-\x7e]", bare):
        return False
    return not (names and names.search(re.sub(r"\[[a-z]+\]", "", bare)))


# ---------- errors ----------

@dataclass(frozen=True)
class ErrorInfo:
    stage: str
    kind: str       # exception class, plus the root cause's if it differs
    code: str = ""  # "WinError 4551", "errno 13", "PortAudio -9996"
    message: str = ""


def _code(exc: BaseException) -> str:
    if getattr(exc, "winerror", None):
        return f"WinError {int(exc.winerror)}"
    if isinstance(exc, OSError) and isinstance(exc.errno, int):
        return f"errno {exc.errno}"
    if type(exc).__name__ == "PortAudioError" and len(exc.args) > 1 and isinstance(exc.args[1], int):
        return f"PortAudio {exc.args[1]}"
    m = re.search(r"\[WinError (-?\d{1,10})\]", str(exc))  # wrapped as plain text
    return f"WinError {m[1]}" if m else ""


def error_info(stage: str, exc: BaseException, words: Iterable[str] = ()) -> ErrorInfo:
    """Call this in the `except` block, so the raw message is never stored."""
    if stage not in STAGES:
        raise ValueError(f"unknown stage: {stage}")
    chain, cur = [], exc
    while cur is not None and cur not in chain and len(chain) < 10:
        chain.append(cur)
        cur = cur.__cause__ or (None if cur.__suppress_context__ else cur.__context__)
    # only an explicit "raise ... from" is a cause; context may be unrelated
    cause = exc
    while cause.__cause__ in chain[chain.index(cause) + 1:]:
        cause = cause.__cause__
    kind, root = type(exc).__name__, type(cause).__name__
    return ErrorInfo(
        stage=stage,
        kind=kind if root == kind else f"{kind} from {root}",
        # transformers wraps torch's blocked-DLL error, so look down the chain
        code=next((c for c in map(_code, chain) if c), ""),
        message=scrub(str(cause), words) if stage in MESSAGE_STAGES else "",
    )


# ---------- the report ----------

@dataclass(frozen=True)
class Facts:
    app_version: str = ""
    commit: str = ""              # from .git/HEAD; empty for a packaged build
    windows_build: int = 0
    python: str = ""
    gpu: str = ""
    vram_bytes: int = 0
    engine_state: str = ""
    device: str = ""
    model: str = ""
    torch: str = ""
    transformers: str = ""
    app_control: int | None = None
    last_error: ErrorInfo | None = None


@dataclass(frozen=True)
class Report:
    details: str  # show exactly this; it is exactly what the link carries
    url: str
    kind: str | None


def _ok(value: str, pattern: str, fallback: str = "unknown") -> str:
    value = str(value or "")
    return value if re.fullmatch(pattern, value, re.A) else fallback


_VERSION = r"\d+(?:\.\d+){1,3}(?:[.+-]?[a-z0-9]+){0,3}"


def build_details(f: Facts) -> str:
    """The text the user is shown. Anything unexpected becomes "unknown"."""
    commit = _ok(f.commit, r"[0-9a-f]{7,40}", "")[:7]
    build = f.windows_build if isinstance(f.windows_build, int) and 0 < f.windows_build < 10**6 else 0
    gpu = _ok(f.gpu, r"(?:NVIDIA|AMD|Intel|Radeon|GeForce|Qualcomm|Microsoft)[\w ()/.+-]{0,60}", "other")
    vram = f", {round(f.vram_bytes / 2**30)} GB" if f.vram_bytes and f.vram_bytes > 0 else ""
    # a custom model setting can be a folder on this PC: say so, never which
    model = f.model if f.model in KNOWN_MODELS else "custom"
    state = f.engine_state if f.engine_state in ENGINE_STATES else "unknown"
    device = f" on {f.device}" if f.device in ("cuda", "cpu") else ""
    lines = [
        f"VaarthAI {_ok(f.app_version, _VERSION)}" + (f" ({commit})" if commit else ""),
        f"Windows {'unknown' if not build else ('11' if build >= 22000 else '10') + f' build {build}'}",
        f"GPU: {gpu}{vram}",
        f"Engine: {state}{device}, model {model}",
        f"Python {_ok(f.python, _VERSION)}, torch {_ok(f.torch, _VERSION, 'none')}, "
        f"transformers {_ok(f.transformers, _VERSION, 'none')}",
        f"Smart App Control: {APP_CONTROL.get(f.app_control, 'unknown')}",
    ]
    e = f.last_error
    if e and e.stage in STAGES:
        kind = _ok(e.kind, r"\w{1,60}(?: from \w{1,60})?", "error")
        code = _ok(e.code, r"(?:WinError|errno|PortAudio) -?\d{1,10}", "")
        lines.append(f"Last error: {e.stage}, {kind}" + (f", {code}" if code else ""))
        if e.message and e.stage in MESSAGE_STAGES:
            lines.append(f"Message: {e.message}")
    else:
        lines.append("Last error: none")
    return "\n".join(lines)


def check_form_url(base_url: str) -> str:
    """Accept only the public responder link. The /edit link would show the
    owner's account, and a short link drops the prefilled answers' safety check."""
    u = urlsplit(base_url)
    if (u.scheme, u.netloc) != ("https", "docs.google.com") \
            or not re.fullmatch(r"/forms/d/e/[\w-]{20,}/viewform", u.path) or "REPLACE" in u.path:
        raise ValueError("form link must look like https://docs.google.com/forms/d/e/.../viewform")
    return f"https://docs.google.com{u.path}"


def build_form_url(base_url: str, entries: Mapping[str, str], answers: Mapping[str, str]) -> str:
    """Prefilled link. entries maps "kind"/"details" to "entry.123456789"."""
    url = check_form_url(base_url)
    parts = ["usp=pp_url"]
    for name, answer in answers.items():
        entry = entries.get(name)
        if not answer or not entry:
            continue
        if not re.fullmatch(r"entry\.\d{1,12}", entry):
            raise ValueError(f"bad entry id for {name}")
        parts.append(f"{entry}={quote(answer, safe='')}")
    return f"{url}?{'&'.join(parts)}" if len(parts) > 1 else url


def build_issue_url(repo: str, details: str) -> str:
    """GitHub alternative: fills the bug form's `details` box. Issues are public."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError("repo must be owner/name")
    return f"https://github.com/{repo}/issues/new?template=bug.yml&details={quote(details, safe='')}"


def make_report(facts: Facts, base_url: str, entries: Mapping[str, str]) -> Report:
    """Details + link that agree with each other and fit the length budget."""
    err = facts.last_error
    kind = STAGES.get(err.stage) if err else None
    for limit in (MAX_MESSAGE, 120, 60, 0):
        if err and len(err.message) > limit:
            short = err.message[: limit - 3].rstrip() + "..." if limit else ""
            facts = replace(facts, last_error=replace(err, message=short))
        details = build_details(facts)
        url = build_form_url(base_url, entries, {"kind": kind or "", "details": details})
        if len(url) <= MAX_URL:
            return Report(details, url, kind)
    raise ValueError("report does not fit in a link")


# ---------- self-test ----------

def _self_test() -> None:
    import random
    from urllib.parse import parse_qs

    words = private_words({"USERNAME": "Adhi Kumar", "COMPUTERNAME": "ADHI-LAPTOP",
                           "USERPROFILE": r"C:\Users\adhik"})
    assert words[0] == "ADHI-LAPTOP" and {"Adhi Kumar", "adhik", "Kumar"} <= set(words)
    base = "https://docs.google.com/forms/d/e/1FAIpQLSabcdefghijklmnop/viewform"
    entries = {"kind": "entry.111111111", "details": "entry.2222222222"}

    # what must survive, and what must not
    cases = [
        (r'[WinError 4551] An Application Control policy has blocked this file. Error loading '
         r'"C:\Users\Adhi Kumar\vaarthAI\sidecar\.venv\Lib\site-packages\torch\lib\c10.dll" or one of its dependencies.',
         ["WinError 4551", "[file c10.dll]", "or one of its dependencies"]),
        ("[Errno 2] No such file or directory: 'C:\\\\Users\\\\Adhi Kumar\\\\secret plans.txt'", ["No such file", "[path]"]),
        (r"cannot open C:\Users\Adhi Kumar\Diary of Priya\config.json", ["[file config.json]"]),
        (r"\\NAS-HOME\Priya\models missing", ["[path]"]),
        ("Can't load tokenizer for 'openai/whisper-large-v3'.", ["openai/whisper-large-v3"]),
        ("Can't load tokenizer for 'priya/my-tamil-whisper'.", ["Can't load tokenizer"]),
        ("Max retries: https://priya:hunter2@proxy.acme.local:8080/x?key=1", ["Max retries", "[link]"]),
        ("HTTPSConnectionPool(host='proxy.acme.local', port=443)", ["port=443"]),
        ("proxy.acme.local refused 192.168.1.7 for priya@example.com", ["[host]", "[address]", "[email]"]),
        ("token hf_AbCdEfGhIjKlMnOpQr rejected", ["[id] rejected"]),
        ("CUDA out of memory. Tried to allocate 20.00 MiB. GPU 0 has a total capacity of 7.96 GiB",
         ["Tried to allocate 20.00 MiB", "7.96 GiB"]),
        ("cannot import name 'WhisperProcessor' from 'transformers.models.whisper'",
         ["'WhisperProcessor'", "'transformers.models.whisper'"]),
        ("file:///C:/Users/Adhi Kumar/Priya/x.bin broke", ["[path]"]),
        ("ADHIKU~1 not found", ["not found"]),
        (r"'Secret Kumar2\x.dll' is not a valid Win32 application", ["'[file x.dll]' is not"]),
        ("access denied for Adhi Kumar on ADHI-LAPTOP", ["access denied for [name] on [name]"]),
        ("unknown option 'Secret Sharma'", ["unknown option [quoted]"]),
        ("கோப்பு கிடைக்கவில்லை: Priya's file", ["[text]"]),
        ("first line\nC:\\Users\\Priya\\second", ["first line"]),
        ("CUDA requested but not available", ["CUDA requested but not available"]),
    ]
    banned = ["adhi", "kumar", "secret", "diary", "hunter2", "acme", "192.168", "example.com",
              "hf_ab", "nas-home", "\\", "my-tamil"]
    for raw, keep in cases:
        got = scrub(raw, words)
        for k in keep:
            assert k in got, f"lost {k!r}: {got!r}"
        for b in banned:
            assert b not in got.lower(), f"leaked {b!r}: {got!r}"
    assert scrub("x" * (MAX_RAW_MESSAGE + 1)) == "" and scrub("") == ""
    names = _word_pattern(words)
    assert _is_clean("fine [name] openai/whisper-small", names)
    for bad in (r"a\b", "a/b", "a@b", "மச்சான்", "by adhi kumar"):
        assert not _is_clean(bad, names), bad

    # fuzz: an unknown name inside a rooted path never survives, with no word list
    rng = random.Random(7)
    for _ in range(20000):
        name = rng.choice(["Zebulon", "Zebulon Quark", "O'Zebulon Quark", "Zebulon (old)", "Zebulon, Quark"])
        sep = rng.choice(["\\", "/", "\\\\"])
        q = rng.choice(["", '"', "'"]) if "'" not in name else rng.choice(["", '"'])
        root = rng.choice(["C:", "d:", "file:///C:", "~", "", "%APPDATA%"])
        tail = rng.choice(["", sep + "a.dll", sep + "my file.txt", sep + "lib" + sep + "torch_cpu.dll"])
        if rng.random() < 0.2 and q:  # relative, but quoted
            raw = f"cannot load {q}{name}{sep}a.dll{q} now"
            assert "zebulon" not in scrub(raw).lower() and "quark" not in scrub(raw).lower(), raw
        raw = f"{rng.choice(['Error loading ', 'open(', 'x='])}{q}{root}{sep}Users{sep}{name}{tail}{q}{rng.choice(['', ' failed', ': denied', '.'])}"
        got = scrub(raw).lower()
        assert "zebulon" not in got and "quark" not in got, (raw, got)

    # errors: root cause found, message only from the engine stage
    try:
        try:
            raise OSError(22, "Application Control blocked this file", r"C:\Users\Adhi Kumar\torch\lib\c10.dll", 4551)
        except OSError as inner:
            raise ImportError("Could not import module 'WhisperProcessor'") from inner
    except ImportError as exc:
        e = error_info("engine", exc, words)
    assert (e.kind, e.code) == ("ImportError from OSError", "WinError 4551"), e
    assert "[file c10.dll]" in e.message, e  # the root cause's message, not the wrapper's
    try:
        "மச்சான்".encode("ascii")
    except UnicodeEncodeError as exc:
        t = error_info("typing", exc, words)
    assert t.message == "" and t.kind == "UnicodeEncodeError"
    pa = type("PortAudioError", (Exception,), {})("No device 'Priya's AirPods'", -9996)
    assert error_info("microphone", pa) == ErrorInfo("microphone", "PortAudioError", "PortAudio -9996")

    # the preview is exactly what the link carries
    facts = Facts("0.2.0", "9d25bd8", 26300, "3.14.5", "NVIDIA GeForce RTX 5070 Laptop GPU",
                  8546942976, "failed", "", "large-v3", "2.9.0+cu129", "5.14.1", 0, e)
    r = make_report(facts, base + "?usp=sharing", entries)
    sent = parse_qs(urlsplit(r.url).query, strict_parsing=True)
    assert sent["entry.2222222222"] == [r.details] and sent["entry.111111111"] == [KIND_ENGINE]
    assert r.kind in KINDS and set(filter(None, STAGES.values())) <= set(KINDS)
    print(r.details, f"\n\nlink length: {len(r.url)}")

    # hostile or odd facts cannot get through
    odd = Facts("0.2.0; Priya", "zz", -5, "3", "Priya's monitor", 0, "Priya", "tpu",
                r"C:\Users\Priya\my-model", "x y", "", 9, ErrorInfo("typing", "Pri ya", "code 1", "Priya said"))
    assert "priya" not in build_details(odd).lower() and "custom" in build_details(odd)

    # worst case still fits: longest values, all percent-encoded
    big = replace(facts, gpu="NVIDIA " + "(" * 60, last_error=replace(e, message="[" * MAX_MESSAGE))
    assert len(make_report(big, base, entries).url) <= MAX_URL
    issue = build_issue_url("Hoppdie/vaarthAI", r.details)
    assert parse_qs(urlsplit(issue).query)["details"] == [r.details] and len(issue) <= MAX_URL

    for bad in ("http://docs.google.com/forms/d/e/1FAIpQLSabcdefghijklmnop/viewform",
                "https://docs.google.com/forms/d/1FAIpQLSabcdefghijklmnop/edit",
                "https://docs.google.com.evil.example/forms/d/e/1FAIpQLSabcdefghijklmnop/viewform",
                "https://forms.gle/abc", "https://docs.google.com/forms/d/e/REPLACE_WITH_FORM_ID/viewform"):
        try:
            check_form_url(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
    assert build_form_url(base, {}, {"details": "x"}) == base  # "open without details"
    print("self-test OK")


if __name__ == "__main__":
    _self_test()
