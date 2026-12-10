# VaarthAI

> வார்த்தை · *vaarthai* — "word"

**Free, local voice dictation for Windows.** Hold a key anywhere, speak in **English**, **Tamil**, or **Tanglish** (code-switched Tamil-English), and clean **English text** is typed into whatever app you're in. No subscription, no cloud: speech is transcribed on your own GPU.

An open-source alternative to paid, cloud-based dictation tools, built on OpenAI's Whisper and tuned for how Tamil speakers actually talk.

## Features

- **Local & private.** Whisper large-v3 runs on your GPU. Audio is never uploaded.
- **Tanglish-native.** Always outputs English, whether you speak English, Tamil, or mix them.
- **Works everywhere.** Types into the focused app: browsers, editors, chat apps.
- **Hold or hands-free.** Hold the hotkey to talk; double-tap to keep recording until you tap again.
- **Learns your slang.** A built-in Tanglish glossary (machan, semma, mokka, gethu…), plus a *Teach* button: fix a word once and VaarthAI remembers it.
- **Liquid Glass widget.** A small frosted pill at the bottom of the screen that never steals focus.
- **Gets better with use (optional).** Opt in to save recordings locally, then fine-tune Whisper on your own voice ([docs/FINETUNING.md](docs/FINETUNING.md)).

## Requirements

| | |
|---|---|
| OS | Windows 10 (2004+) or Windows 11 |
| GPU | NVIDIA with CUDA and ~4 GB free VRAM (tested: RTX 5070 8 GB). CPU works but is far too slow for dictation |
| Python | 3.12+ (tested on 3.14) |
| Disk | ~3.5 GB for the model, downloaded on first run |

## Install

```bat
git clone https://github.com/Hoppdie/vaarthAI.git
cd vaarthAI\sidecar
python -m venv .venv
.venv\Scripts\pip install torch --index-url https://download.pytorch.org/whl/cu129
.venv\Scripts\pip install -e .
```

Then double-click **`VaarthAI.cmd`** in the repo root. The first launch downloads Whisper large-v3 (~3 GB) from Hugging Face. That is the only time VaarthAI uses the network. Each launch then loads the model onto the GPU; the pill says *Hold Right Ctrl to talk* when it's ready.

Check the engine on its own (no UI):

```bat
sidecar\run.cmd --smoke
```

## Using it

| Action | Do this |
|---|---|
| Dictate | Hold **Right Ctrl**, speak, release. Text is typed into the focused app |
| Hands-free | Double-tap Right Ctrl, speak as long as you like, tap once to finish |
| Fix a word / teach slang | Click the **pen** on the pill after a result, correct the wrong word, press Enter |
| Mark a bad result | Click the **flag** (kept for training if saving is on) |
| Settings | Click **⋯**: change the hotkey, auto-pause in fullscreen games/video, save recordings, pause, quit |

### Slang glossary

VaarthAI ships a list of common Tanglish slang and applies it before typing. Your own words live in `%APPDATA%\VaarthAI\glossary.json` and override the built-ins:

```json
{
  "gaana": "folk song",
  "thala": "Ajith",
  "seri": ""
}
```

Map a word to `""` to switch a built-in off. The *Teach* button writes here for you; edits take effect on the next utterance.

## Privacy

- **Speech** is transcribed locally. Nothing is uploaded.
- **Recordings** are saved only if you turn on *Save recordings for training* (off by default). They stay in the repo's `data/` folder, which git ignores, and you can delete them anytime.
- **Keyboard**: VaarthAI watches key presses (Windows Raw Input) only to detect the hotkey. Keys are never stored, and it can't block or change your typing.
- **Screen capture**: the pill is hidden from screenshots and screen sharing. That is how it draws the frosted glass from the screen behind it.

## Known limitations

- **Smart App Control** (Windows 11) can block PyTorch: its DLLs are unsigned, so SAC trusts them only by reputation, and that can change with a Windows update (`WinError 4551 … Application Control policy has blocked this file`). If you hit this, VaarthAI can't load the model on that PC. PCs without Smart App Control are unaffected. A signed ONNX Runtime engine is being evaluated.
- **Admin windows**: Windows won't let a normal app type into an app running as administrator.
- **Games** that read raw keyboard input won't receive dictated text.
- **Long hands-free dictation** (30 s+) is split into chunks; Whisper occasionally repeats a phrase on long, multi-sentence chunks.
- **Windows only.**

## Development

```bat
cd sidecar
.venv\Scripts\python.exe tests\test_slang.py      :: glossary + teach flow, CPU only
.venv\Scripts\python.exe tests\test_ui_units.py   :: hotkey capture, settings, widget states, CPU only
.venv\Scripts\python.exe tests\test_app_e2e.py    :: whole app offscreen; needs the GPU + a mic
```

Docs: [Architecture](docs/ARCHITECTURE.md) · [UI design](docs/UI-DESIGN.md) · [Fine-tuning](docs/FINETUNING.md) · [Roadmap](docs/ROADMAP.md)

## License

[MIT](LICENSE). Whisper is © OpenAI, MIT-licensed. VaarthAI is an independent project, not affiliated with OpenAI, Apple, or any dictation product.
