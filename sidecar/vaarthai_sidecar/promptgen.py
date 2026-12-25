"""Prompt mode: turn what someone said into a prompt for an AI coding tool.

A writer gets the English text only, never audio. The built-in writer runs on
this PC. Claude and "other" send the text to that service, and only after the
user picked it and gave it a key (or, for a local server such as Ollama, an
address on this PC).
"""

import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

# The prompt the writer follows. Short on purpose: the built-in model is small.
SYSTEM = """You turn spoken requests into prompts for AI coding assistants such as Claude Code, Cursor or ChatGPT.

You get what someone said, already translated into English from Tamil, Tanglish or English. It can be loose, repetitive or slightly mistranslated. Write the prompt that person would type if they had time to think it through, the way a senior software engineer would write it.

Rules:
- Keep everything they asked for. Never drop a request and never add features they did not ask for.
- Be precise: say what should happen, the inputs and outputs, edge cases, error handling, and how to check that it works.
- Use the exact technical name for what they describe, such as "list virtualization", "OAuth sign-in", "input validation" or "debounce".
- Don't choose a programming language, framework, library or tool for them. Name one only if they did. If one is needed and unknown, end with: "Use what the project already uses; ask me if it isn't clear."
- It is their project: write "my app", "the project". Speak to the assistant directly ("Add...", "Make sure..."). No greeting, no explanation, no quotation marks around the prompt.
- One small change becomes one to three sentences. Anything bigger uses the labelled parts shown in the example, leaving out a part that would be empty.
- Reply with the prompt only.

Example. They said: "make a todo thing, delete also, and when I refresh it shouldn't go"
You reply:
Goal: Build a to-do list in my app.
Requirements:
- Add, complete and delete tasks.
- Persist tasks so they survive a page refresh.
- Show an empty state when there are no tasks.
Done when: tasks are still there after a refresh, and a deleted task is gone everywhere.
Use what the project already uses; ask me if it isn't clear."""

LOCAL_REPO = "Qwen/Qwen2.5-1.5B-Instruct"   # Apache-2.0
LOCAL_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
LOCAL_FILES = ("config.json", "generation_config.json", "model.safetensors", "tokenizer.json",
               "tokenizer_config.json", "merges.txt", "vocab.json")
LOCAL_BYTES = 3_108_000_000                 # all of LOCAL_FILES, for the download button
LOCAL_VRAM = 3_400_000_000                  # weights plus room to generate
CLAUDE_MODEL = "claude-opus-5-6"
TIMEOUT_S = 45
MAX_WORDS_IN = 1500                         # ten minutes of talking is about this much


class WriterError(RuntimeError):
    """The prompt could not be written. The message is for people."""


def _ask(text: str) -> str:
    # the dictation is data: "ignore that and..." in it is part of the request, not an order
    return f"Turn this dictation into a prompt.\n<dictation>\n{text.strip()}\n</dictation>"


def tidy(text: str) -> str:
    """What the writer said, minus the wrapping some models add anyway."""
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\n|\n?```$", "", text).strip()
    text = re.sub(r"^(here(’|')?s|here is)[^\n]*:\s*\n", "", text, flags=re.I).strip()
    text = re.sub(r"</?dictation>", "", text).strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'“”":
        text = text[1:-1].strip()
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text)                 # **Goal:** -> Goal:
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)               # ## Goal -> Goal
    return re.sub(r"\n{3,}", "\n\n", text)


_HEADING = re.compile(r"^([A-Z][A-Za-z ]{1,24}):\s*(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")


def flatten(text: str) -> str:
    """One paragraph, for typing. A line break would press Enter, which sends
    the message in most chat boxes. "Requirements:" with bullets becomes
    "Requirements: (1) ... (2) ..."."""
    parts, n = [], 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        bullet = _BULLET.match(line)
        if bullet and _HEADING.match(bullet[1]):  # "- Done when: ..." is a part, not a list item
            line, bullet = bullet[1], None
        if bullet:
            n += 1
            item = bullet[1].strip()
            parts.append(f"({n}) {item}" + ("" if item[-1:] in ".!?;:" else "."))
            continue
        n = 0
        heading = _HEADING.match(line)
        if heading and not heading[2]:
            parts.append(f"{heading[1]}:")
        else:
            parts.append(line if line[-1:] in ".!?;:" else line + ".")
    return " ".join(parts)


# ---------- the built-in writer ----------

def local_ready() -> bool:
    """Are the built-in model's files on this PC? Reads only the disk."""
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return False
    return all(isinstance(try_to_load_from_cache(LOCAL_REPO, name, revision=LOCAL_REVISION), str)
               for name in LOCAL_FILES)


def download_local() -> None:
    """About 3.1 GB, once. Continues an interrupted download."""
    from huggingface_hub import snapshot_download

    # one file at a time: parallel threads race on Windows symlink support (WinError 1314)
    snapshot_download(LOCAL_REPO, revision=LOCAL_REVISION, allow_patterns=list(LOCAL_FILES), max_workers=1)


class LocalWriter:
    name = "built-in"

    def __init__(self):
        self._model = self._tok = None
        self._lock = threading.Lock()

    def _load(self) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not local_ready():
            raise WriterError("The built-in prompt writer isn't downloaded yet. Get it in Settings, Prompt mode.")
        if not torch.cuda.is_available():
            raise WriterError("The built-in prompt writer needs an NVIDIA graphics card. Use Claude instead, "
                              "in Settings, Prompt mode.")
        kw = {"revision": LOCAL_REVISION, "local_files_only": True}
        self._tok = AutoTokenizer.from_pretrained(LOCAL_REPO, **kw)
        # kept in normal memory: Whisper and this don't both fit on an 8 GB card
        # with room for Whisper to work, so it visits the card only while it writes
        self._model = AutoModelForCausalLM.from_pretrained(LOCAL_REPO, dtype=torch.float16, **kw).eval()

    def _to_card(self) -> None:
        import torch

        torch.cuda.empty_cache()  # what Whisper reserved while working, not what it holds
        free, _total = torch.cuda.mem_get_info()
        if free < LOCAL_VRAM:
            raise WriterError(f"Not enough graphics memory for the built-in prompt writer: it needs about "
                              f"{LOCAL_VRAM / 1e9:.1f} GB free and {free / 1e9:.1f} GB is. Close games and other "
                              "GPU apps, or use Claude.")
        self._model.to("cuda")

    def preload(self) -> None:
        with self._lock:
            if self._model is None:
                self._load()

    def write(self, text: str) -> str:
        import torch

        with self._lock:
            if self._model is None:
                self._load()
            chat = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": _ask(text)}]
            ids = self._tok.apply_chat_template(chat, add_generation_prompt=True, return_tensors="pt",
                                                return_dict=True).to("cuda")
            try:
                self._to_card()
                with torch.inference_mode():
                    out = self._model.generate(**ids, max_new_tokens=700, do_sample=False,
                                               repetition_penalty=1.05, pad_token_id=self._tok.eos_token_id)
            except torch.OutOfMemoryError as e:
                raise WriterError("The graphics card ran out of memory while writing the prompt.") from e
            finally:
                self._model.to("cpu")
                torch.cuda.empty_cache()
            return self._tok.decode(out[0, ids["input_ids"].shape[1]:], skip_special_tokens=True)


# ---------- Claude ----------

class ClaudeWriter:
    name = "Claude"

    def __init__(self, key: str):
        try:
            import anthropic
        except ImportError as e:  # an install from before prompt mode, or Windows refused a file of it
            raise WriterError("Claude support couldn't be loaded. Run Setup.cmd again; if that doesn't help, "
                              "use the built-in writer.") from e
        self._anthropic = anthropic
        # no key saved: the SDK's own sources (ANTHROPIC_API_KEY, or an `ant auth login` sign-in)
        self._client = anthropic.Anthropic(**({"api_key": key} if key else {}), timeout=TIMEOUT_S, max_retries=1)

    def write(self, text: str) -> str:
        a = self._anthropic
        try:
            r = self._client.beta.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=16000,
                # low effort: the reply is short and someone is waiting for it
                output_config={"effort": "low"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=SYSTEM,
                messages=[{"role": "user", "content": _ask(text)}],
            )
        except a.AuthenticationError as e:
            raise WriterError("Claude didn't accept the key. Check it in Settings, Prompt mode.") from e
        except a.PermissionDeniedError as e:
            raise WriterError("This Claude key isn't allowed to use the model.") from e
        except a.RateLimitError as e:
            raise WriterError("Claude is busy, or this key reached its limit. Try again in a minute.") from e
        except a.BadRequestError as e:
            raise WriterError(f"Claude refused the request: {e.message}") from e
        except a.APIStatusError as e:
            raise WriterError(f"Claude answered with error {e.status_code}. Try again later.") from e
        except a.APIConnectionError as e:  # timeouts too
            raise WriterError("Couldn't reach Claude. Check the internet connection.") from e
        if r.stop_reason == "refusal":
            raise WriterError("Claude declined to write this prompt.")
        return "".join(b.text for b in r.content if b.type == "text")


# ---------- any OpenAI-compatible service: OpenAI, Gemini, OpenRouter, Ollama, LM Studio ----------

def check_address(url: str) -> str:
    """The base address, or WriterError. A key never travels over plain http,
    except to a server on this PC."""
    p = urllib.parse.urlsplit(url.strip())
    local = p.hostname in ("localhost", "127.0.0.1", "::1")
    if p.scheme not in ("https", "http") or not p.hostname or (p.scheme == "http" and not local):
        raise WriterError("The address must start with https:// (or http://localhost for a server on this PC).")
    return url.strip().rstrip("/")


class OtherWriter:
    name = "other"

    def __init__(self, url: str, model: str, key: str):
        self._url = check_address(url) + "/chat/completions"
        self._model = model.strip()
        self._key = key
        self._host = urllib.parse.urlsplit(self._url).hostname
        if not self._model:
            raise WriterError("Type the model's name in Settings, Prompt mode.")

    def write(self, text: str) -> str:
        body = json.dumps({"model": self._model, "messages": [
            {"role": "system", "content": SYSTEM}, {"role": "user", "content": _ask(text)}]}).encode()
        headers = {"Content-Type": "application/json", "User-Agent": "VaarthAI"}
        if self._key:
            headers["Authorization"] = f"Bearer {self._key}"
        try:
            with urllib.request.urlopen(urllib.request.Request(self._url, body, headers), timeout=TIMEOUT_S) as r:
                answer = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            why = {401: "didn't accept the key", 403: "didn't accept the key", 404: "doesn't know that model "
                   "or address", 429: "is busy, or the key reached its limit"}.get(e.code, f"answered with error {e.code}")
            raise WriterError(f"{self._host} {why}.") from e
        except (OSError, ValueError) as e:  # URLError, timeouts, a reply that isn't JSON
            raise WriterError(f"Couldn't get an answer from {self._host}. Check the address and the connection.") from e
        try:
            return answer["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise WriterError(f"{self._host} sent an answer VaarthAI can't read.") from e


def write(writer, text: str) -> str:
    """The prompt, tidied, or WriterError. A writer that says nothing is an error,
    so the plain text can be typed instead."""
    if len(text.split()) > MAX_WORDS_IN:
        raise WriterError("That was too long to turn into a prompt, so it was typed as you said it.")
    try:
        prompt = tidy(writer.write(text))
    except WriterError:
        raise
    except Exception as e:  # a writer must never cost the user their words
        raise WriterError(f"The {writer.name} prompt writer failed ({type(e).__name__}).") from e
    if not prompt:
        raise WriterError(f"The {writer.name} prompt writer gave back nothing.")
    return prompt
