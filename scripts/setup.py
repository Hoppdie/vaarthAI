"""VaarthAI setup: one readable script, standard library only.

Started by Setup.cmd. Every step looks at what is already on disk, so running
it again repairs or resumes instead of starting over:

  1. check this PC      Windows version, folder, disk space, Smart App Control
  2. look at the GPU    picks a PyTorch build and a speech model that fit
  3. install packages   into sidecar\\.venv, nothing system-wide
  4. download the model resumes after an interruption, then checks its SHA-256
  5. test               imports, GPU, microphone
  6. start VaarthAI

Network use: download.pytorch.org, pypi.org and huggingface.co. Nothing is
uploaded. No administrator rights, no Windows setting is changed.

Options:  --check          only report what would happen, change nothing
          --model NAME     large-v3 or medium, instead of the automatic choice
          --skip-mic       skip the microphone test
          --no-start       do not start the app at the end
"""

import argparse
import ctypes
import errno
import hashlib
import http.client
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import winreg
from pathlib import Path
from typing import NamedTuple

ROOT = Path(os.path.abspath(__file__)).parent.parent
SIDECAR = ROOT / "sidecar"
VENV = SIDECAR / ".venv"
VENV_PY = VENV / "Scripts" / "python.exe"
DOWNLOADS = Path(os.environ["LOCALAPPDATA"]) / "VaarthAI" / "downloads"
SETTINGS = Path(os.environ["APPDATA"]) / "VaarthAI" / "settings.json"
GB = 1024 ** 3

# One PyTorch release everywhere, so every user runs the same engine code.
#   cu128  RTX 20 series and newer   cu126  GTX 900 / GTX 10 series   cpu  no NVIDIA GPU
# SHA-256 values are the ones PyTorch publishes in its own package index.
TORCH = "2.9.0"
TORCH_SHA256 = {
    ("cu128", "cp312"): "c97dc47a1f64745d439dd9471a96d216b728d528011029b4f9ae780e985529e0",
    ("cu128", "cp313"): "9cba9f0fa2e1b70fffdcec1235a1bb727cbff7e7b118ba111b2b7f984b7087e2",
    ("cu128", "cp314"): "758978c4f0895fd76dd6a434c9157f7d70e8c2fea0bab452322f8b2252fe2e85",
    ("cu126", "cp312"): "321de9e00dfb066fac4e182c62b6f0a10eb7943924daecb261a7490f98ce3641",
    ("cu126", "cp313"): "651b1fad5f3eacd2c2fbae76b526cd75758e9839a04ab4fb48e78ebc51fb5e1a",
    ("cu126", "cp314"): "5e894cb3a401ae1f883da19313629cb8510825b3ec1a9cf0c532708f57627f1b",
    ("cpu", "cp312"): "e438061b87ec7dd6018fca9f975219889aa0a3f6cdc3ea10dd0ae2bc7f1c47ce",
    ("cpu", "cp313"): "728372e3f58c5826445f677746e5311c1935c1a7c59599f73a49ded850e038e8",
    ("cpu", "cp314"): "c2698999361d73c2d25d7cc8a787130188d49b183abb18b554228daa102e1594",
}
TORCH_SIZE = {  # exact wheel sizes in bytes
    ("cu128", "cp312"): 2860231824, ("cu128", "cp313"): 2860234115, ("cu128", "cp314"): 2879032394,
    ("cu126", "cp312"): 2582716822, ("cu126", "cp313"): 2582716000, ("cu126", "cp314"): 2603102900,
    ("cpu", "cp312"): 109196696, ("cpu", "cp313"): 109200319, ("cpu", "cp314"): 111143936,
}


class Model(NamedTuple):
    repo: str
    revision: str
    size: int
    sha256: str


MODELS = {
    "large-v3": Model("openai/whisper-large-v3", "06f233fe06e710322aca913c1bc4249a0d71fce1", 3087130976,
                      "a8e94b85976e5864ba3e9525c7e6c83b2a1eca42d4b797a0c7c24d778e40fd95"),
    "medium": Model("openai/whisper-medium", "abdf7c39ab9d0397620ccaea8974cc764cd0953e", 3055544304,
                    "62f73550fa6db24b0c6f6c5962bd0dae80fa644e93cde9cd9c3792971b47fd28"),
}
MODEL_FILES = ["config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json",
               "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json", "merges.txt",
               "vocab.json", "normalizer.json"]


class SetupError(Exception):
    """A problem the user can act on; the message is shown as is."""


# ---------- talking to the user ----------

def say(text: str = "") -> None:
    print(text, flush=True)


def step(n: int, text: str) -> None:
    say(f"\n[{n}/6] {text}")


def ask(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


# ---------- 2. hardware ----------

class Gpu(NamedTuple):
    name: str
    cap: float      # CUDA compute capability, e.g. 8.9
    driver: int     # major driver version
    mb: int         # total video memory


class Plan(NamedTuple):
    build: str              # cu128, cu126 or cpu
    model: str
    live: bool              # fast enough to dictate with
    lines: tuple[str, ...]  # said to the user


def find_gpus() -> list[Gpu]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    query = [exe, "--query-gpu=name,compute_cap,driver_version,memory.total", "--format=csv,noheader,nounits"]
    try:
        answer = subprocess.run(query, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = answer.stdout
    if answer.returncode and "no devices" not in (out + answer.stderr).lower():
        say("  NVIDIA software is installed, but it can't describe the graphics card. The driver is\n"
            "  probably too old or damaged. Best: update it from https://www.nvidia.com/drivers and\n"
            "  run Setup again.")
        if not ask("Install for the processor only instead? That is too slow for daily use."):
            raise SetupError("Stopped. Nothing was installed.")
        return []
    gpus = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        try:
            gpus.append(Gpu(parts[0], float(parts[1]), int(parts[2].split(".")[0]), int(parts[3])))
        except (IndexError, ValueError):
            continue
    return gpus


def choose(gpus: list[Gpu]) -> Plan:
    """The automatic choice. Wording is deliberately plain about quality."""
    slow = "On the processor alone a sentence can take many seconds, so this is for trying it out, not for daily use."
    if not gpus:
        return Plan("cpu", "medium", False, (
            "No NVIDIA graphics card was found. VaarthAI's engine only speeds up on NVIDIA today.", slow))
    g = max(gpus, key=lambda gpu: gpu.mb)
    found = f"Found {g.name}, {g.mb / 1024:.0f} GB, driver {g.driver}."
    if g.cap < 5.0 or g.mb < 3500:
        return Plan("cpu", "medium", False, (found, "This card is too small or too old for the Tamil models.", slow))
    if g.driver < 528:
        raise SetupError(f"{found}\nIts driver is too old. Update it from https://www.nvidia.com/drivers "
                         "and run Setup again.")
    build = "cu128" if g.cap >= 7.5 else "cu126"
    lines = [found]
    if re.search(r"GTX 16\d\d", g.name):
        lines.append("Heads-up: some GTX 16-series cards return empty or garbled text in the half-precision "
                     "mode VaarthAI uses. If that happens to you, please report it.")
    if g.mb >= 5500:
        lines.append("Best model fits: Whisper large-v3.")
        if g.mb < 7500:
            lines.append("It will be a tight fit. Close games and other GPU apps while dictating.")
        return Plan(build, "large-v3", True, tuple(lines))
    lines.append("Using Whisper medium, because large-v3 needs about 5 GB. English is good; Tamil and "
                 "Tanglish are noticeably weaker than with large-v3.")
    return Plan(build, "medium", True, tuple(lines))


# ---------- 1. this PC ----------

def reg_dword(path: str, name: str) -> int:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return int(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return 0


def check_pc() -> None:
    if platform.machine() != "AMD64":
        raise SetupError("VaarthAI needs a 64-bit Intel or AMD PC. Windows on ARM is not supported yet.")
    if sys.getwindowsversion().build < 19041:
        raise SetupError("VaarthAI needs Windows 10 version 2004 or newer.")
    if ctypes.WinDLL("kernel32").OpenMutexW(0x00100000, False, "VaarthAI-single-instance"):
        raise SetupError("VaarthAI is running. Quit it from the tray icon, then run Setup again.")

    long_paths = reg_dword(r"SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled")
    if len(str(ROOT)) > 70 and not long_paths:
        raise SetupError(f"This folder's path is too long for Windows ({len(str(ROOT))} characters, limit 70):\n"
                         f"  {ROOT}\nMove the VaarthAI folder somewhere shorter, such as your user folder.")
    synced = {os.environ[k].lower() for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial") if os.environ.get(k)}
    if any(str(ROOT).lower().startswith(p + os.sep) for p in synced):
        raise SetupError("This folder is inside OneDrive, which would try to upload several GB of program files.\n"
                         "Move the VaarthAI folder out of OneDrive, for example into your user folder.")

    sac = reg_dword(r"SYSTEM\CurrentControlSet\Control\CI\Policy", "VerifiedAndReputablePolicyState")
    if sac == 1:
        say("Smart App Control is on. It only lets known or signed programs load, and it may refuse\n"
            "PyTorch, the unsigned library that runs the speech model. Please leave Smart App Control\n"
            "on: it protects this PC. VaarthAI may simply not work here until we ship a signed version.")
        if not ask("Download about 6 GB and try anyway?"):
            raise SetupError("Stopped. Nothing was installed.")
    elif sac == 2:
        say("Note: Smart App Control is evaluating this PC. If Windows turns it on later, it may stop VaarthAI.")


def check_space(needs: dict[Path, int]) -> None:
    """needs: folder -> bytes. Added up per drive, since they often share one."""
    per_drive: dict[str, int] = {}
    for folder, size in needs.items():
        drive = os.path.splitdrive(folder)[0] + os.sep
        per_drive[drive] = per_drive.get(drive, 0) + size
    for drive, size in per_drive.items():
        free = shutil.disk_usage(drive).free
        if free < size + GB:
            raise SetupError(f"Drive {drive} needs about {math.ceil((size + GB) / GB)} GB free and has {free / GB:.1f} GB. "
                             "Free some space and run Setup again.")


# ---------- downloads ----------

def bar(label: str, have: int, size: int, speed: float) -> None:
    filled = int(30 * have / size)
    left = f"{(size - have) / speed / 60:4.0f} min left" if speed > 0 else " " * 13
    print(f"\r  {label} [{'#' * filled}{'.' * (30 - filled)}] {100 * have / size:3.0f}%  "
          f"{have / GB:.2f} of {size / GB:.2f} GB  {speed / 1e6:5.1f} MB/s {left} ", end="", flush=True)


def fetch_once(url: str, part: Path, size: int, label: str) -> None:
    """One connection. Continues `part` where it stopped if the server allows it."""
    have = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "VaarthAI-setup"}
    if have:
        headers["Range"] = f"bytes={have}-"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        if have and r.status != 206:
            have = 0  # server sends the whole file again
        if r.headers.get("Content-Length") != str(size - have):
            # a proxy's or hotel's login page: must not replace what we have
            raise OSError("something other than the file came back, perhaps a network login page")
        began, base, shown = time.monotonic(), have, 0.0
        with open(part, "ab" if have else "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
                have += len(chunk)
                now = time.monotonic()
                if now - shown > 0.5 or have >= size:
                    bar(label, have, size, (have - base) / max(now - began, 0.001))
                    shown = now


def download(url: str, dest: Path, size: int, sha256: str, label: str) -> None:
    """Resumable, checked, and never leaves a half file under the final name."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    failures = 0
    while (have := part.stat().st_size if part.exists() else 0) < size:
        problem = "the connection closed early"
        try:
            fetch_once(url, part, size, label)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise SetupError(f"\nThe server refused the download ({e.code}): {url}") from e
            problem = f"server error {e.code}"
        except (OSError, http.client.HTTPException) as e:  # URLError and timeouts are OSErrors
            if getattr(e, "errno", None) == errno.ENOSPC:
                raise SetupError("\nThe drive is full. Free some space and run Setup again; it continues from here.") from e
            problem = str(e)
        now = part.stat().st_size if part.exists() else 0
        if now >= size:
            break
        failures = 0 if now > have else failures + 1
        if failures >= 8:
            raise SetupError(f"\nThe download keeps failing ({problem}).\nCheck the internet connection and run "
                             f"Setup again. It continues from {100 * now / size:.0f}%.")
        say(f"\n  Interrupted: {problem}. Continuing...")
        time.sleep(min(30, 2 ** failures))
    say(f"\n  Checking {label}...")
    with open(part, "rb") as f:
        good = part.stat().st_size == size and hashlib.file_digest(f, "sha256").hexdigest() == sha256
    if not good:
        part.unlink()
        raise SetupError(f"The {label} download was damaged and has been removed. Run Setup again.")
    os.replace(part, dest)


# ---------- 3. packages ----------

def venv_python(*args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONUTF8": "1"}
    return subprocess.run([str(VENV_PY), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=str(SIDECAR))


def pip(*args: str) -> None:
    cmd = [str(VENV_PY), "-m", "pip", "--disable-pip-version-check", "install", "--prefer-binary", *args]
    if subprocess.run(cmd, cwd=str(SIDECAR)).returncode:
        raise SetupError("Installing packages failed; the lines above say why. Check the internet connection "
                         "and run Setup again.")


def venv_tag() -> str | None:
    """cp314 and so on, or None if the environment is missing or broken."""
    if not VENV_PY.exists():
        return None
    try:
        # pip too: an environment that was interrupted half-way has Python but no pip
        out = venv_python("-c", "import sys, pip; print('cp%d%d' % sys.version_info[:2])")
    except OSError:
        return None
    tag = out.stdout.strip()
    return tag if out.returncode == 0 and ("cpu", tag) in TORCH_SHA256 else None


PROBE = """
import json, os, sys
r = {}
try:
    import torch, sounddevice, PySide6.QtWidgets, vaarthai_app
    from transformers import WhisperForConditionalGeneration, WhisperProcessor  # loads only when named
    r = {"torch": torch.__version__, "cuda": torch.cuda.is_available(),
         "app": os.path.dirname(os.path.dirname(os.path.abspath(vaarthai_app.__file__)))}
except Exception as e:
    r = {"error": f"{type(e).__name__}: {e}"}
print("PROBE" + json.dumps(r))
"""


def probe() -> dict:
    # -P: do not look in the current folder, or a stale install would go unnoticed
    out = venv_python("-P", "-c", PROBE)
    for line in out.stdout.splitlines():
        if line.startswith("PROBE"):
            return json.loads(line[5:])
    return {"error": (out.stderr or out.stdout or "Python did not start").strip()[-400:]}


def installed(result: dict, build: str) -> bool:
    return (result.get("torch") == f"{TORCH}+{build}"
            and os.path.normcase(result.get("app", "")) == os.path.normcase(str(SIDECAR)))


def torch_version() -> str:
    if not VENV_PY.exists():
        return ""
    return venv_python("-c", "from importlib.metadata import version; print(version('torch'))").stdout.strip()


def repair_packages(build: str) -> dict:
    """Install what is missing. pip trusts its own list, so files that are damaged
    stay damaged; if the test still fails, start the environment again."""
    old = venv_tag() is not None
    install_packages(build)
    result = probe()
    if old and "error" in result and not blocked(result):
        say(f"  Still not working ({result['error'][:200]}).\n"
            "  Rebuilding the environment from scratch. PyTorch is downloaded again.")
        install_packages(build, fresh=True)
        result = probe()
    return result


def install_packages(build: str, fresh: bool = False) -> None:
    tag = None if fresh else venv_tag()
    if tag is None:
        if VENV.exists() and not fresh:
            say("  The existing environment is broken or uses another Python version; rebuilding it.")
        if subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)]).returncode:
            raise SetupError(f"Could not create {VENV}.\nIs this folder writable? Program Files, for example, is not.")
        tag = venv_tag()
        if tag is None:
            raise SetupError("The new Python environment does not start.")

    if torch_version() != f"{TORCH}+{build}":
        wheel = DOWNLOADS / f"torch-{TORCH}+{build}-{tag}-{tag}-win_amd64.whl"
        if not wheel.exists():
            url = f"https://download.pytorch.org/whl/{build}/" + wheel.name.replace("+", "%2B")
            download(url, wheel, TORCH_SIZE[build, tag], TORCH_SHA256[build, tag], "PyTorch")
        say("  Installing PyTorch. This takes a few minutes and is quiet while it works.")
        pip("--no-cache-dir", "--constraint", str(SIDECAR / "constraints.txt"), str(wheel))
        wheel.unlink(missing_ok=True)
    say("  Installing the rest...")
    pip("--constraint", str(SIDECAR / "constraints.txt"), "--editable", str(SIDECAR))


# ---------- 4. model ----------

def hub_cache() -> Path:
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def model_folder(m: Model) -> Path:
    # Hugging Face's documented cache layout, so the app finds the model by itself.
    return hub_cache() / f"models--{m.repo.replace('/', '--')}"


def model_ready(m: Model) -> bool:
    snap = model_folder(m) / "snapshots" / m.revision
    weights = snap / "model.safetensors"
    return all((snap / n).exists() for n in MODEL_FILES) and weights.exists() and weights.stat().st_size == m.size


def download_model(m: Model) -> None:
    # Not done with huggingface_hub: it throws away a partial file when it is
    # stopped, which on a slow line means starting 3 GB again.
    base = f"https://huggingface.co/{m.repo}/resolve/{m.revision}/"
    snap = model_folder(m) / "snapshots" / m.revision
    snap.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        if (snap / name).exists():
            continue
        try:
            with urllib.request.urlopen(base + name, timeout=60) as r:
                data = r.read()
        except (OSError, http.client.HTTPException) as e:
            raise SetupError(f"Could not reach huggingface.co ({e}). Check the connection and run Setup again.") from e
        tmp = snap / (name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, snap / name)
    weights = snap / "model.safetensors"
    if not (weights.exists() and weights.stat().st_size == m.size):
        download(base + "model.safetensors", weights, m.size, m.sha256, "speech model")
    ref = model_folder(m) / "refs" / "main"
    if not ref.exists():
        ref.parent.mkdir(exist_ok=True)
        ref.write_text(m.revision, encoding="ascii")


# ---------- settings ----------

def read_settings() -> dict:
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_model_choice(name: str) -> None:
    data = read_settings()
    if data.get("model") == name:
        return
    data["model"] = name
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS.with_name("settings.json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, SETTINGS)


# ---------- 5. tests ----------

MIC = """
import json
try:
    import sounddevice as sd
    name = sd.query_devices(kind="input")["name"]
    audio = sd.rec(4 * 16000, samplerate=16000, channels=1, dtype="float32")
    sd.wait()
    r = {"name": name, "peak": float(abs(audio).max())}
except Exception as e:
    r = {"error": str(e)}
print("PROBE" + json.dumps(r))
"""


def test_microphone() -> None:
    say("  Say something for four seconds. The sound is measured, then thrown away.")
    out = venv_python("-c", MIC).stdout
    line = next((ln[5:] for ln in out.splitlines() if ln.startswith("PROBE")), '{"error": "no answer"}')
    r = json.loads(line)
    if "error" in r:
        say(f"  No working microphone ({r['error']}).")
    elif r["peak"] < 0.01:
        say(f"  {r['name']}: heard almost nothing.")
    else:
        say(f"  {r['name']}: working.")
        return
    say("  Plug one in or pick another in Settings, System, Sound. Also check Settings, Privacy &\n"
        "  security, Microphone: 'Let desktop apps access your microphone' must be on.")


def blocked(result: dict) -> bool:
    return any(sign in result.get("error", "") for sign in ("4551", "Application Control"))


def explain(result: dict, build: str) -> None:
    error = result.get("error", "")
    if blocked(result):
        raise SetupError("Windows blocked part of the speech engine because it is not signed (Smart App Control\n"
                         "or a policy on this PC). VaarthAI cannot run here until we ship a signed version.\n"
                         "Please do not turn protection off for it.")
    if error:
        raise SetupError(f"The installation did not pass its test:\n  {error}\nPlease report this message.")
    if build != "cpu" and not result.get("cuda"):
        raise SetupError("PyTorch cannot use the graphics card. Update the NVIDIA driver from\n"
                         "https://www.nvidia.com/drivers, restart, and run Setup again.")


# ---------- main ----------

def main() -> None:
    ap = argparse.ArgumentParser(prog="Setup", description="Install or repair VaarthAI.")
    ap.add_argument("--check", action="store_true", help="only report what would happen")
    ap.add_argument("--model", choices=sorted(MODELS), help="override the automatic model choice")
    ap.add_argument("--skip-mic", action="store_true")
    ap.add_argument("--no-start", action="store_true")
    args = ap.parse_args()

    say("VaarthAI setup. Safe to stop with Ctrl+C and to run again: it continues where it left off.")
    step(1, "Checking this PC")
    check_pc()
    say("  OK")

    step(2, "Looking at the graphics card")
    plan = choose(find_gpus())
    for line in plan.lines:
        say(f"  {line}")
    kept = read_settings().get("model")
    name = args.model or (kept if kept in MODELS else plan.model)
    if name != plan.model:
        say(f"  Using {name}, as set before. The automatic choice is {plan.model}: Setup.cmd --model {plan.model}")
    model = MODELS[name]

    result = probe() if venv_tag() else {}
    need_packages, need_model = not installed(result, plan.build), not model_ready(model)
    have_torch = bool(result) and torch_version() == f"{TORCH}+{plan.build}"
    wheel = 0 if plan.build == "cpu" or have_torch else 2.9 * GB
    env = 1 * GB if have_torch else int((1.8 if plan.build == "cpu" else 6) * GB)
    total = (wheel + 0.4 * GB if need_packages else 0) + (model.size if need_model else 0)
    if args.check:
        say(f"\nWould download about {total / GB:.1f} GB. Nothing was changed.")
        return
    if total:
        # what an interrupted download already holds needs no more space
        half = sum(f.stat().st_size for f in DOWNLOADS.glob("torch-*")) if DOWNLOADS.exists() else 0
        weights = model_folder(model) / "snapshots" / model.revision / "model.safetensors.part"
        half_model = weights.stat().st_size if weights.exists() else 0
        check_space({VENV: env if need_packages else 0,
                     DOWNLOADS: max(0, int(wheel) - half) if need_packages else 0,
                     hub_cache(): model.size - half_model if need_model else 0})
        say(f"\nAbout {total / GB:.1f} GB to download, once. After that VaarthAI works on this PC alone.")
        if not ask("Continue?" if plan.live else "It will be slow on this PC. Continue anyway?"):
            say("Stopped. Nothing was installed.")
            return

    step(3, "Installing packages")
    if need_packages:
        result = repair_packages(plan.build)
    else:
        say("  Already installed.")
    explain(result, plan.build)

    step(4, f"Getting the speech model ({name})")
    if need_model:
        download_model(model)
    else:
        say("  Already downloaded.")
    save_model_choice(name)

    step(5, "Testing the microphone")
    if args.skip_mic:
        say("  Skipped.")
    else:
        test_microphone()

    step(6, "Starting VaarthAI")
    if args.no_start:
        say("  Skipped. Double-click VaarthAI.cmd when you want it.")
        return
    subprocess.Popen([str(VENV / "Scripts" / "pythonw.exe"), "-m", "vaarthai_app"], cwd=str(SIDECAR))
    say("  Look for the small pill at the bottom of the screen. When it says 'Hold Right Ctrl to talk',\n"
        "  click into any text box, hold Right Ctrl, speak, and let go.\n"
        "  Next time, double-click VaarthAI.cmd. You do not need Setup again.")


if __name__ == "__main__":
    try:
        main()
    except SetupError as e:
        say(f"\n{e}")
        sys.exit(1)
    except KeyboardInterrupt:
        say("\n\nStopped. Run Setup again to continue; finished downloads are kept.")
        sys.exit(1)
