# What you can use VaarthAI for

Each section says what to do and what to expect. The short version: click where the text should go, hold **Right Ctrl**, speak Tamil, English or Tanglish, and let go. English text is typed where your cursor is, followed by a space.

Two things are true everywhere:

- **Read before you send.** Speech recognition makes mistakes, and Tamil to English is hard for today's models. An amber pencil on the pill means VaarthAI got stuck on that recording, so check it closely. No amber doesn't mean the text is right.
- **Stay in the window until the text appears.** If you switch windows before it's ready, nothing is typed, and you can copy the text from the pill instead.

## Chats: WhatsApp, Telegram, Discord

Works in the desktop apps and in WhatsApp Web or Telegram Web in a browser.

1. Click in the message box.
2. Hold Right Ctrl, say the message, let go.
3. Read it, then press Enter yourself.

VaarthAI never presses Enter for you. It never types a line break, because in most chat boxes a line break sends the message. Saying "new line" or "full stop" types those words: there are no voice commands.

Slang like *semma*, *mokka* and *gethu* is turned into plain English (*awesome*, *lame*, *cool*). If you'd rather keep a word as it is, switch it off in **Dictionary**.

## Email: Outlook, Gmail and others

Works in the Outlook and Mail apps and in Gmail or Outlook in a browser.

- For a short reply, hold Right Ctrl and speak.
- For a longer email, use [hands-free dictation](#long-dictation-hands-free).
- Paragraphs: press Enter yourself between dictations. Each dictation is typed as one run of text.
- Names and email addresses are often heard wrong. Type those by hand, or correct them after.

## Documents: Word, Google Docs, Notepad

Click where the text should go and dictate. Google Docs works like any text box in a browser. If text doesn't appear in an app, copy it from the pill or from **Home, Last result** and paste it.

## Browser forms

Click into the field and dictate, as anywhere else.

- **Password fields are skipped.** VaarthAI checks whether the cursor is in a password box it can recognise: classic Windows password boxes, and boxes the browser marks as a password field for accessibility tools. If it is, nothing is typed. The pill says *Not typed: password box*.
- **Don't change tabs or fields while the text is on its way.** Windows sees the whole browser as one window, so VaarthAI can't tell that you moved to another tab or text box. The text would go where the cursor is now. Password boxes are still checked as it types.

## Coding with prompt mode

Prompt mode turns what you say into a clear prompt for an AI coding tool. You describe what you want, loosely and in Tanglish if you like, and VaarthAI types a prompt with the technical details spelled out: what should happen, edge cases, and how to check it works. It doesn't pick a language or framework for you unless you named one.

**Set it up once** in the full window, **Settings, Prompt mode**. Choose a writer:

| Writer | What you need | Where your words go |
|---|---|---|
| Built-in, on this PC | An NVIDIA card. Click **Download**, about 3.1 GB, once. | Nowhere. It runs on your PC. |
| Claude | Your own API key from console.anthropic.com. Usage is billed to that account. | The English text goes to Anthropic. |
| Another service | An OpenAI-compatible address and model name: OpenAI, Gemini, OpenRouter, or Ollama or LM Studio on your PC (for example `http://localhost:11434/v1`, with no key). | The English text goes to that address. |

Only the English text of a dictation that becomes a prompt is sent, never your voice. Keys are kept in Windows Credential Manager. Addresses must start with `https://`, or `http://localhost` for a server on your PC.

The built-in writer is small. It's fine for everyday requests and sometimes adds details nobody said, such as a number. Claude writes clearly better prompts.

**When it turns on**

- **By itself** in the apps listed under *On by itself in coding apps*, once a writer is set up. The list starts with VS Code, Cursor, Windsurf, Zed, Kiro, Trae, and the Claude and ChatGPT desktop apps. It also matches words in a window's title: ChatGPT, Claude, Lovable, bolt.new, Replit and Gemini. So a browser tab titled "ChatGPT" counts. You can edit the list. Entries ending in `.exe` match a program; anything else matches a word in the window title. That works on any window: a document called "Claude notes" also turns prompt mode on. Watch for the **Prompt** tag on the pill while you speak, and take a word off the list if it catches the wrong windows.
- **Always**, with the **Prompt mode** switch in the pill's **⋯** panel or in Settings.

While you speak, the pill shows **Prompt**, so you know before it happens. Then it says *Writing your prompt…*.

**What you get**

- The prompt is typed as **one paragraph**, because a line break would send the message. Lists become "(1) … (2) …".
- **Copy** on the pill gives the version with line breaks, to paste instead.
- If the prompt can't be written (no internet, a wrong key, not enough graphics memory, or more than about 1,500 words), your words are **typed as you said them**, and the pill tells you why. You never lose what you said.

**Tools**

- **VS Code, Cursor, Windsurf:** click in the AI chat box, then dictate. These are in the list, so prompt mode turns on by itself.
- **ChatGPT or Claude in a browser:** click in the message box and dictate. The tab title matches, so prompt mode turns on by itself.
- **Claude Code or another tool in a terminal:** terminals aren't in the list. Either turn prompt mode on from the pill while you use it, or add your terminal's program name, such as `WindowsTerminal.exe`, to the list. Then every dictation in that terminal becomes a prompt, including ones meant as commands. If the text doesn't appear in your terminal, use **Copy** and paste it.

## Long dictation, hands-free

1. **Double-tap** Right Ctrl. The pill says *Press Right Ctrl to stop*.
2. Speak as long as you need. You don't have to hold anything.
3. Press Right Ctrl **once** to stop. The text is typed.

What to expect:

- Speech over 30 seconds is written in parts, and a phrase is sometimes repeated. Read it through.
- One dictation can last 10 minutes at most. After that, VaarthAI stops, keeps your words and doesn't type them, because you may be looking at something else by then. They are in **Home, Last result**.
- If the microphone sends no sound at all for two seconds, VaarthAI assumes it was unplugged and stops. Your words so far are kept.
- Locking the PC stops dictation. Nothing is typed while nobody is there.

## Teaching it your slang

Whisper sometimes leaves a Tanglish word as it is, for example *machan*. VaarthAI has a short built-in list that turns such words into English. You can add your own.

**In the app:** open the full window, **Dictionary**. Fill in *When VaarthAI writes* (the word as it was typed, such as *gaana*) and *Use this instead* (such as *folk song*). Each built-in word has a switch, so you can turn off any you don't want.

**By hand:** edit `%APPDATA%\VaarthAI\glossary.json`:

```json
{
  "gaana": "folk song",
  "gethu": "stylish",
  "aama": ""
}
```

Your words win over the built-in ones. `""` switches a built-in word off. Keys starting with `_` are comments. Changes are used from your next dictation, without a restart. If the file has a typing mistake, VaarthAI says *Your word list has a mistake in it* and **Dictionary** shows where.

## Correcting a word

Click the **pencil** on the pill to correct the last result, or press **F2** on a result in **History**.

- The sentence is corrected in your history.
- If the word you fixed looks like slang, VaarthAI learns it and uses your meaning from then on. The pill says *Learned "…" → "…"*.
- Everyday English words are never learned as a rule. Correcting "him" to "her" fixes that sentence only, not every later "him".

The text already typed in your app isn't changed. Fix it there yourself, or copy the corrected sentence from History.

## Saving recordings to help train it

Off until you turn it on. Use the switch **Save recordings on this PC** in **Settings, Recordings and privacy**, or in the pill's **⋯** panel.

- From then on, VaarthAI keeps the audio and English text of everything you dictate, with the time, the detected language, a few technical scores and your corrections. That includes anything private you say aloud.
- They stay in `%LOCALAPPDATA%\VaarthAI\data` and are never uploaded.
- A dictation keeps the choice it started with. Turning saving on halfway through a sentence doesn't save that sentence.
- The **flag** on the pill marks the last result as wrong. That only means something while recordings are saved.
- Review, search or delete them in **History**, or delete them all.

They are meant for teaching a future version of the speech model your voice, on your own PC. That isn't built yet: see [FINETUNING.md](FINETUNING.md) and the [roadmap](ROADMAP.md). To help the project today, send sentences it got wrong, as text, with **Help, Report a problem**.

## Using a different shortcut key

No Right Ctrl on your keyboard, or you use it for something else? Change it in **Settings, Dictation, Shortcut**, or in the pill's **⋯** panel.

- Click the key box, then press the key or combination you want, such as Ctrl+Alt+V.
- Letters, digits and Space can't be used alone or with only Shift, because every time you typed that letter the microphone would open.
- The Windows key can't be used. Press Esc to cancel.

Shortcuts such as Ctrl+C keep working. When VaarthAI notices a second key, it stops listening and throws that sound away. If you had already been talking for more than a second, it keeps the words but doesn't type them, because the shortcut may have changed what is selected.

## Games and full-screen apps

**Pause in full-screen apps** is on by default. While a game, a video or a browser in full screen (F11) fills the screen, dictation is paused, so pressing Right Ctrl in a game doesn't open the microphone. A maximised window doesn't count. It turns back on by itself when you leave.

- To dictate in a full-screen app anyway, press **Resume** in the pill's **⋯** panel or choose **Resume dictation** in the tray menu. That lasts until you leave that app.
- To turn it off, switch off **Pause in full-screen apps** in Settings.
- **Some games ignore dictated text**, even when not paused.

You can also pause dictation yourself from the tray menu or Settings. Paused, the shortcut does nothing until you resume.

## Privacy-sensitive moments

- **Your voice never leaves the PC.** Speech is turned into text locally. Only prompt mode with Claude or another service sends text, and only for dictations that become prompts.
- **Password boxes are skipped**, as described under [Browser forms](#browser-forms). A password box VaarthAI can't recognise isn't protected, so don't dictate passwords.
- **History** is kept in memory and gone when you quit, unless you turned on saving recordings.
- **The pill hides from screenshots and screen sharing** while its glass effect is on. To show it, turn on *Show the pill in screenshots and recordings* in the tray menu.
- **The error log**, `%LOCALAPPDATA%\VaarthAI\errors.log`, notes the time, what kind of error happened and where in the code. Never what you said: error messages can quote your words, file names or your Windows user name, so they are left out.
- **Report a problem** shows you every line before anything opens in your browser. Your recordings aren't attached.

## Where it doesn't work well

| Situation | What happens | What to do |
|---|---|---|
| Apps running as administrator | Windows doesn't let VaarthAI type in them. | Copy the text from the pill and paste it. |
| Some games | They ignore dictated text. | Copy and paste, if the game allows it. |
| Tamil script | VaarthAI always writes English. It doesn't write Tamil script. | Use a Tamil keyboard for Tamil text. |
| Switching browser tabs or text boxes while text is on its way | Not noticed, because Windows sees one browser window. The text goes where the cursor is now. | Wait until the text appears. |
| Switching to another window while text is on its way | Nothing is typed. | Copy the text from the pill. |
| Smart App Control on | Windows may block the speech engine. VaarthAI can't run there yet. | Leave Smart App Control on. See [INSTALL.md](INSTALL.md#smart-app-control). |
| No NVIDIA card | Each sentence can take many seconds. | See [NVIDIA.md](NVIDIA.md). |
| Names, email addresses, numbers | Often heard wrong. | Type them by hand or correct them. |
