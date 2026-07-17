// VaarthAI widget logic. Runs inside the Tauri webview (withGlobalTauri).
const T = window.__TAURI__;
const invoke = T?.core?.invoke ?? (async () => {});
const listen = T?.event?.listen ?? (async () => {});
const getWindow = () => T?.window?.getCurrentWindow?.();

const pill = document.getElementById("pill");
const wave = document.getElementById("wave");
const bars = wave.querySelectorAll("span");
const shimmer = document.getElementById("shimmer");
const preview = document.getElementById("preview");
const ring = document.getElementById("toggle-ring");
const flagBtn = document.getElementById("flag");
const settingsPanel = document.getElementById("settings");
const bindBtn = document.getElementById("bind");
const autopause = document.getElementById("autopause");
const pauseBtn = document.getElementById("pausebtn");
const hint = document.getElementById("hint");

let paused = false;
let doneTimer = null;

function setState(state) {
  pill.className = state + (paused ? " paused" : "");
  wave.classList.toggle("hidden", state !== "recording");
  shimmer.classList.toggle("hidden", state !== "transcribing");
  preview.classList.toggle("hidden", state !== "done");
  if (state !== "done") flagBtn.classList.add("hidden");
}

async function resizeFor(settingsOpen) {
  const win = getWindow();
  if (!win) return;
  const { LogicalSize } = T.window;
  await win.setSize(new LogicalSize(320, settingsOpen ? 260 : 88));
}

// ---------- sidecar events ----------
listen("sidecar", ({ payload }) => {
  switch (payload.event) {
    case "ready":
      setState("idle");
      hint.textContent = `${payload.model} on ${payload.device} · hold = talk, double-tap = hands-free`;
      break;
    case "recording":
      clearTimeout(doneTimer);
      setState("recording");
      break;
    case "level": {
      const v = payload.rms;
      bars.forEach((b, i) => {
        const h = 6 + Math.max(0, v * 22 * (0.6 + 0.6 * Math.sin(i * 1.7 + Date.now() / 130)));
        b.style.height = `${Math.min(24, h)}px`;
      });
      break;
    }
    case "transcribing":
      setState("transcribing");
      break;
    case "result":
      preview.textContent = payload.text || "(silence)";
      setState("done");
      flagBtn.classList.remove("flagged");
      flagBtn.classList.toggle("hidden", !payload.text);
      clearTimeout(doneTimer);
      // Low confidence: hold the preview longer and hint at review.
      const lowConf = payload.confidence != null && payload.confidence < 0.6;
      doneTimer = setTimeout(() => {
        setState("idle");
        flagBtn.classList.add("hidden");
      }, lowConf ? 4000 : 1400);
      break;
    case "error":
      preview.textContent = payload.message;
      setState("error");
      clearTimeout(doneTimer);
      doneTimer = setTimeout(() => setState("idle"), 2600);
      break;
    case "died":
      preview.textContent = "engine died — restart app";
      setState("error");
      break;
  }
});

listen("mode", ({ payload }) => {
  ring.classList.toggle("hidden", !payload.toggle);
  if (payload.cancelled) setState("idle");
});

listen("paused", ({ payload }) => {
  paused = payload.paused;
  pauseBtn.textContent = paused ? "Resume" : "Pause";
  setState("idle");
});

listen("fullscreen-pause", ({ payload }) => {
  paused = payload.active;
  setState("idle");
});

listen("open-settings", () => toggleSettings(true));

// ---------- settings ----------
let settingsOpen = false;
function toggleSettings(force) {
  settingsOpen = force !== undefined ? force : !settingsOpen;
  settingsPanel.classList.toggle("hidden", !settingsOpen);
  resizeFor(settingsOpen);
}
document.getElementById("gear").addEventListener("click", (e) => {
  e.stopPropagation();
  toggleSettings();
});

invoke("get_settings").then((cfg) => {
  if (!cfg) return;
  bindBtn.textContent = prettify(cfg.hotkey);
  autopause.checked = cfg.auto_pause_fullscreen;
});

autopause.addEventListener("change", () => invoke("set_auto_pause", { enabled: autopause.checked }));

pauseBtn.addEventListener("click", async () => {
  const now = !(await invoke("is_paused"));
  await invoke("set_paused", { paused: now });
});

// ---------- Discord-style key capture ----------
function prettify(code) {
  return code
    .replace("ControlRight", "Right Ctrl").replace("ControlLeft", "Left Ctrl")
    .replace("AltRight", "Right Alt").replace("ShiftRight", "Right Shift")
    .replace(/^Key/, "").replace(/^Digit/, "");
}

let listening = false;
bindBtn.addEventListener("click", () => {
  if (listening) return;
  listening = true;
  bindBtn.classList.add("listening");
  bindBtn.textContent = "press a key…";
});

window.addEventListener("keydown", async (e) => {
  if (!listening) return;
  e.preventDefault();
  if (e.key === "Escape") {
    listening = false;
    bindBtn.classList.remove("listening");
    const cfg = await invoke("get_settings");
    bindBtn.textContent = prettify(cfg.hotkey);
    return;
  }
  // Ignore lone modifier presses UNLESS the key is itself a usable solo key (e.g. Right Ctrl).
  const soloModifiers = ["ControlRight", "ControlLeft", "AltRight", "ShiftRight"];
  const isModifier = ["Control", "Alt", "Shift", "Meta"].includes(e.key);
  let binding;
  if (isModifier && soloModifiers.includes(e.code)) {
    binding = e.code;
  } else if (isModifier) {
    return; // wait for the full combo
  } else {
    const mods = [];
    if (e.ctrlKey) mods.push("Ctrl");
    if (e.altKey) mods.push("Alt");
    if (e.shiftKey) mods.push("Shift");
    binding = [...mods, e.code].join("+");
  }
  try {
    await invoke("set_hotkey", { key: binding });
    bindBtn.textContent = prettify(binding);
  } catch (err) {
    bindBtn.textContent = "unsupported key";
    setTimeout(async () => {
      const cfg = await invoke("get_settings");
      bindBtn.textContent = prettify(cfg.hotkey);
    }, 1200);
  }
  listening = false;
  bindBtn.classList.remove("listening");
});

// ---------- flag as wrong ----------
flagBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  clearTimeout(doneTimer);
  invoke("flag_last", { corrected: null });
  flagBtn.classList.add("flagged");
  doneTimer = setTimeout(() => {
    setState("idle");
    flagBtn.classList.add("hidden");
  }, 800);
});

setState("idle");
