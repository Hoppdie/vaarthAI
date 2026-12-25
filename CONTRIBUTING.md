# Contributing

Vanakkam, and thank you for looking. VaarthAI is looked after by one person in their spare time, so small, focused changes get merged fastest. First contributions are very welcome, including ones that touch no code at all.

For anything bigger than a bug fix, please open an issue first so you don't build something that can't be accepted. Tamil, English and Tanglish are all fine in issues and pull requests.

## The most useful things you can send

- **Tamil and Tanglish sentences it gets wrong.** Write what you said (Tamil script or Roman letters), what VaarthAI typed, and what it should have typed. Use the *Wrong translation or slang* issue form. Please don't attach recordings of private conversations; the text is enough.
- **Slang** for the built-in glossary (`sidecar/vaarthai_app/glossary.py`): the word, its usual spellings, and what it means in plain English. A built-in entry must not match an English word, a name or an abbreviation, so "aama" is fine and "pin" is not.
- **What happens on your PC.** Graphics card, Windows version, and how long a sentence takes. Only an RTX 5070 laptop has been tested so far, so any other NVIDIA card helps.
- **AMD and Intel support.** The plan is an engine on Microsoft-signed ONNX Runtime (see [the roadmap](docs/ROADMAP.md)). Experiments, measurements and advice are welcome; open an issue before writing a lot of code.
- **Translations of the app's text**, starting with Tamil. The app has no translation system yet, so the first step is marking strings for translation.
- **Docs.** Unclear steps, wrong claims, missing screenshots. If something in the README confused you, it will confuse others.

## Picking something to work on

1. Look for issues labelled **good first issue** or **help wanted**.
2. Comment that you'd like to take it, so two people don't do the same work. If you go quiet for two weeks, someone else may pick it up; that's fine, it's not a judgement.
3. Not sure where to start? Open an issue, say what you know (Python, Qt, Tamil, Windows internals, docs) and ask.

## Set up for development

You need Windows 10 (2004) or 11, 64-bit, and Python 3.12, 3.13 or 3.14 from python.org (not the Microsoft Store one, and not a uv-managed one). An NVIDIA card is needed only to use the app properly and for the end-to-end test.

The easy way: fork the repository, clone your fork to a short path outside OneDrive, and run `Setup.cmd`. It creates `sidecar\.venv`, installs the right PyTorch build for your card, downloads the model and starts the app. `python scripts\setup.py --check` shows what it would do without changing anything; `--skip-mic` and `--no-start` are useful when you run it again.

By hand, if you prefer:

```bat
cd sidecar
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu128
.venv\Scripts\python.exe -m pip install --constraint constraints.txt --editable .
```

Use `cu126` for GTX 900 and 10 series cards, or `cpu` without an NVIDIA card. `constraints.txt` pins versions that are known to work together; change them only on purpose, all together, and run the tests.

Run the app with a console, so you see errors:

```bat
sidecar\.venv\Scripts\python.exe -m vaarthai_app
```

Before changing code, read [CLAUDE.md](CLAUDE.md) (short repo conventions, written for people and AI tools alike) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), which lists every module.

## Run the tests

The tests are plain scripts: they pass silently or stop at the first failing `assert`. From `sidecar`:

```bat
.venv\Scripts\python.exe tests\test_slang.py      :: slang and corrections, no GPU
.venv\Scripts\python.exe tests\test_dictation.py  :: recording, hotkey, typing, consent, no GPU
.venv\Scripts\python.exe tests\test_ui_units.py   :: shortcut capture, settings, pill, no GPU
.venv\Scripts\python.exe tests\test_motion.py     :: animation, no GPU
.venv\Scripts\python.exe tests\test_engine.py     :: loops, silence, offline start
.venv\Scripts\python.exe tests\test_setup.py      :: downloads, repair, graphics cards
.venv\Scripts\python.exe tests\test_prompt.py     :: prompt mode, its writers and keys, no GPU
.venv\Scripts\python.exe tests\test_window.py     :: full window, no GPU
.venv\Scripts\python.exe tests\test_app_e2e.py    :: whole app; needs the model and an NVIDIA GPU
```

The first eight run on every pull request (CI, Python 3.12 and 3.14), and none of them needs a GPU, a microphone or the model. They use a throwaway settings folder, so your own glossary and history are never touched. Run all eight after any change to the app.

If you changed the engine or the controller, run `test_app_e2e.py` yourself and say so in the pull request, with your graphics card. For engine changes, also speak a real Tanglish sentence and check the English and the time it took (under 3 seconds on a supported card).

## Rules that don't bend

1. **Speech stays on the PC.** No audio is ever sent anywhere. Text goes out only in prompt mode, to the online writer the user chose. Saving recordings stays off until the user turns it on, and a recording keeps the consent it was started under.
2. **Output is always English.** Whisper is called with `task=translate`.
3. **Be careful with new packages that contain compiled code.** Windows Smart App Control can block unsigned DLLs. Say in the pull request which files are compiled and whether they are signed. Don't add locally compiled binaries, faster-whisper / ctranslate2 or numba; prefer signed binaries such as ONNX Runtime.
4. **Never tell users to switch off a Windows protection** to make VaarthAI work, in code, docs or replies to issues.
5. **No recordings, model weights or keys in the repository.** `data/` is gitignored for a reason.
6. **Typing is careful.** Text goes only into the window the user was in when they finished speaking, never into a password box, and never with control characters.

## Making a pull request

1. Create a branch on your fork with a short name: `fix-hotkey-latch`, `slang-kalakkal`, `docs-install-typo`.
2. Keep one change per pull request. A bug fix and a refactor are two pull requests.
3. Read a file before editing it, prefer editing existing files to adding new ones, and keep files under about 500 lines.
4. Add or update a test when you change behaviour. Slang changes go with a line in `tests/test_slang.py`.
5. Run the eight CPU suites, then open the pull request against `main` and fill in the template.
6. CI must pass. Expect a review within a week or two; it may be slower around exams and festivals.

### Commit messages

Look at `git log --oneline` for the style. One line, in the imperative, saying what the change does for the user, not which file moved:

```
Fix the correction button and seventeen release-check findings
Setup repairs itself, resumes safely, and the app opens its window on first start
Add prompt mode: dictation becomes a prompt for AI coding tools
```

Add a body after a blank line when the *why* isn't obvious. No ticket numbers needed in the title; mention the issue in the body (`Fixes #12`).

### Using AI tools

Fine, and the maintainer uses them too. You are still responsible for every line: read it, run the tests, and don't submit claims (speeds, accuracy, card support) you haven't checked yourself.

## Reporting a security problem

Please don't open a public issue. See [SECURITY.md](SECURITY.md): use **Security, Report a vulnerability** on the GitHub page.

## Conduct

Be kind and assume good intent. Nobody's accent, dialect or spelling is wrong here. The full [Code of Conduct](CODE_OF_CONDUCT.md) applies everywhere the project lives.

## Contact

For anything that doesn't fit an issue: message [Hoppdie](https://github.com/Hoppdie) on GitHub, or use the contact details on the [website](https://hoppdie.github.io/vaarthAI/#contact). Questions in Tamil or English are both welcome. Bug reports still work best as an issue or through the [short form](https://docs.google.com/forms/d/e/1FAIpQLSfTUHrvn5YmWldh0CSXsHkBukn7rC5_SRIr0cZhy6AWbKqTPg/viewform), so others can find the answer.

## Licence

By contributing you agree that your work is released under the project's [MIT licence](LICENSE).
