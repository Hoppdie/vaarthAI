# Contributing

VaarthAI is looked after by one person in their spare time. Small, focused changes get merged fastest. For anything bigger than a bug fix, please open an issue first so you don't build something that can't be accepted.

## The most useful things you can send

- **Tamil and Tanglish sentences it gets wrong.** Write what you said (Tamil script or Roman letters), what VaarthAI typed, and what it should have typed. Please don't attach recordings of private conversations; the text is enough.
- **Slang** for the built-in glossary (`sidecar/vaarthai_app/glossary.py`): the word, its usual spellings, and what it means in plain English.
- **What happens on your PC.** Graphics card, model, Windows version, and how long a sentence takes. We have only been able to test an RTX 5070.

## Set up for development

Run `Setup.cmd`, then:

```bat
cd sidecar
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

All but the last run on every pull request. If you changed the engine or the controller, run the last one yourself and say so in the pull request, with your graphics card.

## Rules that don't bend

1. **Speech stays on the PC.** No audio is ever sent anywhere. Text goes out only in prompt mode, to the online writer the user chose. Saving recordings stays off until the user turns it on.
2. **Output is always English.** Whisper is called with `task=translate`.
3. **Be careful with new packages that contain compiled code.** Windows Smart App Control can block unsigned DLLs. Say in the pull request which files are compiled and whether they are signed.
4. **Never tell users to switch off a Windows protection** to make VaarthAI work, in code, docs or replies to issues.
5. **No recordings, model weights or keys in the repository.**

## Reporting a security problem

Please don't open a public issue. Use **Security, Report a vulnerability** on the GitHub page.

## Conduct

Be kind and assume good intent. Tamil, English and Tanglish are all welcome, and nobody's accent, dialect or spelling is wrong here. Insults and harassment get removed.

## Licence

By contributing you agree that your work is released under the project's [MIT licence](LICENSE).
