"""Setup's decisions: resuming, repairing, graphics cards. Installs nothing.

Run:  .venv\\Scripts\\python.exe tests\\test_setup.py
"""

import hashlib
import http.server
import importlib.util
import os
import re
import sys
import tempfile
import threading
import types
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("setup_script", Path(__file__).parents[2] / "scripts" / "setup.py")
S = importlib.util.module_from_spec(spec)
sys.modules["setup_script"] = S
spec.loader.exec_module(S)
said = []
S.say = lambda text="": said.append(text)
S.bar = lambda *a: None
S.time = types.SimpleNamespace(monotonic=S.time.monotonic, sleep=lambda s: None)
BODY = os.urandom(3_000_000)
SHA = hashlib.sha256(BODY).hexdigest()


class Server(http.server.BaseHTTPRequestHandler):
    mode, ranges = "good", []

    def log_message(self, *a):
        pass

    def do_GET(self):
        m = re.match(r"bytes=(\d+)-", self.headers.get("Range", ""))
        start = int(m[1]) if m else 0
        Server.ranges.append(start)
        if Server.mode == "login page":
            data, status = b"<html>Log in</html>", 200
        elif Server.mode == "no ranges":
            data, status = BODY, 200
        else:
            data, status = BODY[start:], 206 if start else 200
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data[: len(data) // 2] if Server.mode == "cut once" else data)
        if Server.mode == "cut once":
            Server.mode = "good"
            self.close_connection = True


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=web.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{web.server_port}/file"


def get(mode, already=0):
    Server.mode, Server.ranges = mode, []
    dest = Path(tempfile.mkdtemp()) / "file"
    part = dest.with_name("file.part")
    if already:
        part.write_bytes(BODY[:already])
    try:
        S.download(URL, dest, len(BODY), SHA, "test")
    except S.SetupError as e:
        return str(e), part
    assert dest.read_bytes() == BODY and not part.exists()
    return "ok", part


assert get("good")[0] == "ok"
assert get("cut once")[0] == "ok" and Server.ranges == [0, 1_500_000], Server.ranges
assert get("good", already=2_000_000)[0] == "ok" and Server.ranges == [2_000_000]
assert get("no ranges", already=2_000_000)[0] == "ok"
message, part = get("login page", already=2_000_000)
assert "keeps failing" in message and part.stat().st_size == 2_000_000, "a login page must not eat the download"
print("PASS downloads")

# ---------- repair: once from scratch if pip's own view was wrong ----------
steps = []
S.venv_tag = lambda: "cp314"
S.install_packages = lambda build, fresh=False: steps.append(fresh)


def repair(*answers):
    steps.clear()
    left = list(answers)
    S.probe = lambda: left.pop(0)
    return S.repair_packages("cu128")


assert repair({"torch": "x"}) == {"torch": "x"} and steps == [False]
assert repair({"error": "DLL load failed"}, {"torch": "x"}) == {"torch": "x"} and steps == [False, True]
assert "error" in repair({"error": "[WinError 4551] blocked"}) and steps == [False], "a rebuild can't unblock it"
S.venv_tag = lambda: None
assert "error" in repair({"error": "broken"}) and steps == [False], "it was new already"
print("PASS repair")

# ---------- graphics cards ----------
S.shutil = types.SimpleNamespace(which=lambda _: "nvidia-smi", disk_usage=S.shutil.disk_usage)


def cards(out, code=0, answer=False):
    S.subprocess = types.SimpleNamespace(
        run=lambda *a, **k: types.SimpleNamespace(stdout=out, stderr="", returncode=code),
        TimeoutExpired=TimeoutError)
    S.ask = lambda q: answer
    return S.find_gpus()


assert S.choose(cards("NVIDIA GeForce RTX 5070 Laptop GPU, 12.0, 580.88, 8151\n")).model == "large-v3"
assert S.choose(cards("NVIDIA GeForce GTX 1650, 7.5, 560.1, 4096\n"))[:2] == ("cu128", "medium")
assert S.choose(cards("NVIDIA GeForce GT 710, 3.5, 475.1, 2048\n")).build == "cpu"
assert cards("No devices were found", code=6) == []
try:
    cards('Field "compute_cap" is not a valid field to query.', code=2)
    raise SystemExit("an unreadable card must not be called no card")
except S.SetupError:
    assert "driver" in said[-1]
assert cards("not a valid field", code=2, answer=True) == []
print("PASS graphics cards")
print("\nALL PASS")
