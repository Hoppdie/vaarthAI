## What changed

<!-- One or two sentences. Tamil or English is fine. -->

## Why

<!-- The problem this solves. Link the issue: "Fixes #12". -->

## Tests run

<!-- Tick what you ran, from sidecar\. The first eight need no GPU. -->

- [ ] test_slang
- [ ] test_dictation
- [ ] test_ui_units
- [ ] test_motion
- [ ] test_engine
- [ ] test_setup
- [ ] test_prompt
- [ ] test_window
- [ ] test_app_e2e (needed if the engine or controller changed)

**Graphics card and Windows version** (if the engine or controller changed, or you timed anything):

<!-- e.g. RTX 3060 12 GB, Windows 11 24H2. A real Tanglish sentence took ~1.2 s. -->

## Checklist

- [ ] No audio is sent anywhere, and text goes out only in prompt mode, to the writer the user chose
- [ ] Saving recordings still needs the user's opt-in
- [ ] Text is typed only into the window the user was in, never into a password box, never with control characters
- [ ] Output is still English (`task=translate`)
- [ ] No new compiled packages, or I've listed them below and said whether they are signed (Smart App Control)
- [ ] Nothing here tells users to switch off a Windows protection
- [ ] No recordings, model weights, keys or personal data in the diff
- [ ] New slang entries don't match an English word, a name or an abbreviation
- [ ] Docs updated if behaviour changed

<!-- Compiled files added, if any: -->
