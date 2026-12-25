# VaarthAI

[![CI](https://github.com/Hoppdie/vaarthAI/actions/workflows/ci.yml/badge.svg)](https://github.com/Hoppdie/vaarthAI/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6.svg)](docs/INSTALL.md)

> வார்த்தை · *vaarthai*: "word"

**Free, private voice dictation for Windows, made for people who think in Tamil and type in English.**

Hold a key, speak **Tamil**, **English** or **Tanglish**, and let go. English text appears in the app you're using. Your speech is turned into text on your own PC, by [Whisper](https://github.com/openai/whisper). There is no account and no subscription, and nothing goes online unless you choose to.

> **For PCs with an NVIDIA graphics card.** VaarthAI runs without one, but far too slowly for daily use. AMD and Intel support is the next big goal.

## What it does

- **Speak naturally.** Switch between Tamil and English mid-sentence. The text is always English.
- **Works in the app you're in.** Browser, chat, email, editor.
- **Hold or hands-free.** Hold the key to talk, or double-tap to talk without holding.
- **Prompt mode, for vibe coding.** Describe what you want built and VaarthAI writes a clear prompt for Claude Code, Cursor or ChatGPT, with the technical details it needs.
- **Knows some slang, learns yours.** *Semma*, *mokka* and *gethu* are built in. Correct a slang word once and VaarthAI uses it from then on.
- **Stays out of the way.** A small glass pill that never takes the focus from your app, and a full window for history, dictionary and settings when you want them.
- **Careful with your words.** If you switch windows before the text is ready, or the cursor is in a password box it can recognise, nothing is typed and you can copy the text instead.

## Install

You need Windows 10 (version 2004) or 11 on a 64-bit Intel or AMD processor, about 13 GB of free space while installing, and ideally an NVIDIA card.

1. Download the code: **Code, Download ZIP** on this page. Extract it to a folder with a short path that isn't in OneDrive.
2. Double-click **`Setup.cmd`**.

Setup finds Python (or offers to install it), picks the right version for your graphics card, downloads about 6 GB once, tests the microphone and starts VaarthAI. If the download is interrupted, run it again and it continues. Nothing needs administrator rights, and you can [read what it does](scripts/setup.py). After that, start VaarthAI with **`VaarthAI.cmd`**.

| Graphics card | What you get |
|---|---|
| NVIDIA, 6 GB or more | Whisper large-v3, the best quality. Tight at 6 GB |
| NVIDIA, 4 GB | Whisper medium. Good English, clearly weaker Tamil |
| None, AMD, Intel, or under 4 GB | Runs on the processor. Fine for a try, too slow for daily use |

Developed on an RTX 5070 laptop with 8 GB; other cards are untested. Reports from other PCs are very welcome. Step-by-step instructions, updating, uninstalling and troubleshooting are in [INSTALL.md](docs/INSTALL.md); the exact rules per card are in [NVIDIA.md](docs/NVIDIA.md).

## Use it

| To | Do this |
|---|---|
| Dictate | Hold **Right Ctrl**, talk, let go |
| Talk hands-free | Double-tap **Right Ctrl**. Press it once to stop |
| Correct a word | Click the pencil on the pill |
| See everything | Click the arrows on the pill, or double-click the tray icon |
| Change the shortcut, pause or quit | Click **⋯** on the pill |

No Right Ctrl on your keyboard? Pick another key under **⋯, Shortcut**. Shortcuts such as Ctrl+C still work normally: when VaarthAI notices the second key, it stops listening and throws that sound away.

**Read before you send.** Speech recognition makes mistakes, and Tamil to English is hard for today's models. An amber pencil means VaarthAI got stuck on that recording, so check it closely. No amber doesn't mean the text is right.

Chats, email, documents, coding, long dictation, games: [USE-CASES.md](docs/USE-CASES.md) covers each, including where it doesn't work well.

## Prompt mode

You say: *"bro my react app is very slow when the list has like thousand items, scrolling is lagging, fix it but don't break the filter thing"*

The built-in writer typed, in about 5 seconds:

> Goal: Improve the performance of a React app's list component. Requirements: (1) Optimize the list rendering to handle up to 10,000 items without lag. (2) Ensure smooth scrolling performance. (3) Maintain the filtering functionality. Done when: The list remains responsive and filters work correctly after optimization. Use what the project already uses; ask me if it isn't clear.

It added "10,000", which nobody said. That is the kind of slip a small model makes, so read the prompt before you send it.

Prompts are typed as one paragraph, because a new line would send a chat message. **Copy** on the pill gives the version with line breaks. Set it up in **Settings, Prompt mode**:

| Writer | What you need | Where your words go |
|---|---|---|
| Built-in | NVIDIA card, a 3.1 GB download, once | Nowhere. It runs on your PC |
| Claude | Your own [Anthropic API key](https://console.anthropic.com) | The English text goes to Anthropic |
| Another service | An OpenAI-compatible address: OpenAI, Gemini, OpenRouter, or Ollama on your PC | The English text goes to that address |

The built-in writer is small: good for everyday requests, and Claude writes clearly better prompts.

In the apps listed in Settings (VS Code, Cursor, Windsurf, Claude, ChatGPT, and browser tabs whose title says ChatGPT, Claude, Lovable and a few more), prompt mode turns on by itself once a writer is set up. The pill shows **Prompt** while you speak, so you know before it happens.

## Privacy

This app listens to a key, uses the microphone, reads the screen behind its pill and types into other programs. You should know exactly what each of those means.

- **Your voice is never uploaded.** It is turned into text on your PC. The text stays there too, unless you choose Claude or another online service for prompt mode.
- **Internet:** Setup downloads the software and the speech model. After that VaarthAI works offline and doesn't contact anyone, unless you download the built-in prompt writer or choose an online one.
- **Prompt mode:** with Claude or another service, the English text of each dictation that becomes a prompt is sent to that service, never the audio, and nothing else is. Your key is kept in Windows Credential Manager, not in a file.
- **Recordings are off** until you turn on *Save recordings on this PC*. Then the audio, its text, the time, the detected language, a few technical scores and your corrections are kept in `%LOCALAPPDATA%\VaarthAI\data`, and you can delete them in **History**. Until then, history is kept in memory and gone when you quit. Words you teach it stay in your dictionary either way.
- **Microphone:** open only while you hold the key or talk hands-free. It closes when you lock the PC, and after 10 minutes.
- **Keyboard:** Windows tells VaarthAI about every key press, in every app (this is called Raw Input). It uses them only to spot its shortcut. None are stored or sent, and it can't block or change your typing.
- **Screen:** to look like frosted glass, the pill copies the small area behind itself several times a second, blurs it and paints it. The copy stays in memory and is never saved. While the glass effect is on, the pill hides itself from screenshots and screen sharing. To show it there, turn on *Show the pill in screenshots and recordings* in the tray menu; it is then solid instead of glass. The full window is always visible.
- **Error log:** `%LOCALAPPDATA%\VaarthAI\errors.log` notes what kind of error happened and where in the code, never what you said.
- **Reports:** you see the details before anything opens in your browser. The link also pre-selects the kind of problem.

**To remove everything**, follow [Uninstalling](docs/INSTALL.md#uninstalling): the app folder, `%APPDATA%\VaarthAI`, `%LOCALAPPDATA%\VaarthAI`, the downloaded models, and any prompt mode key in Credential Manager.

## Known limits

- **Smart App Control** on some Windows 11 PCs blocks PyTorch, the library that runs the speech model, because its files aren't signed. VaarthAI can't run there yet. Please don't turn protection off for it.
- **Apps running as administrator** don't accept text from VaarthAI. Copy it from the pill instead.
- **Some games** ignore dictated text.
- **Changing tabs or text boxes inside a browser** while text is on its way isn't noticed, because Windows sees one window. Password boxes are still checked.
- **Always English.** VaarthAI doesn't write Tamil script.

## Your own words

Add them in **Dictionary**, or edit `%APPDATA%\VaarthAI\glossary.json`:

```json
{
  "gaana": "folk song",
  "gethu": "stylish",
  "aama": ""
}
```

Your words win over the built-in ones, and `""` switches a built-in off.

## Docs

- [Install and run](docs/INSTALL.md): step by step, updating, uninstalling, troubleshooting
- [NVIDIA graphics cards](docs/NVIDIA.md): which card gets which model, memory use, what's tested
- [Use cases](docs/USE-CASES.md): chats, email, coding with prompt mode, games, privacy, and where it doesn't work well
- For developers: [Contributing](CONTRIBUTING.md) · [Architecture](docs/ARCHITECTURE.md) · [Design](docs/UI-DESIGN.md) · [Fine-tuning](docs/FINETUNING.md) · [Roadmap](docs/ROADMAP.md)

## Help make it better

The most useful thing you can send is **a sentence it got wrong**: what you said, what it typed, and what it should have been. Use **Help, Report a problem** in the app, the [short form](https://docs.google.com/forms/d/e/1FAIpQLSfTUHrvn5YmWldh0CSXsHkBukn7rC5_SRIr0cZhy6AWbKqTPg/viewform) (no account needed), or a GitHub issue. See [CONTRIBUTING](CONTRIBUTING.md).

## Contact

Questions, ideas, or want to help? Open an [issue](https://github.com/Hoppdie/vaarthAI/issues) or message [Hoppdie](https://github.com/Hoppdie) on GitHub. Other ways to reach the maker are on the [website](https://hoppdie.github.io/vaarthAI/#contact). Tamil or English are both fine. Security problems: please see [SECURITY.md](SECURITY.md) and report them privately.

## Licence

[MIT](LICENSE). Uses OpenAI's Whisper and Qt; see [third-party notices](THIRD_PARTY_NOTICES.md). VaarthAI is an independent project, not affiliated with OpenAI, Microsoft, NVIDIA or any other dictation product.
