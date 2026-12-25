# Install and run VaarthAI

This guide takes you from nothing to dictating. You don't need to know programming. If something goes wrong, the [troubleshooting](#troubleshooting) section lists the messages Setup and the app can show, and what to do about each.

## What you need

- Windows 10 version 2004 or newer, or Windows 11, on a 64-bit Intel or AMD processor. Windows on ARM isn't supported yet.
- About 13 GB of free space while installing.
- A microphone. A headset microphone works better than a laptop's built-in one in a noisy room.
- Ideally an NVIDIA graphics card with 4 GB of memory or more. Without one VaarthAI works, but each sentence can take many seconds. See [NVIDIA.md](NVIDIA.md) for which card gets which model.
- An internet connection for the one-time download of about 6 GB.

You don't need administrator rights. Setup changes no Windows setting.

## 1. Download

1. On the [GitHub page](https://github.com/Hoppdie/vaarthAI), click the green **Code** button, then **Download ZIP**.
2. Right-click the ZIP and choose **Extract All**. Don't run anything from inside the ZIP.

**Where to extract it.** Pick a folder with a short path that isn't inside OneDrive, for example `C:\Users\<you>\VaarthAI`.

- **Not in OneDrive.** Setup refuses OneDrive folders. OneDrive would try to upload several GB of program files. Your Desktop and Documents are often inside OneDrive, so check the address bar in File Explorer.
- **Short path.** If Windows long paths are off, which is the default, Setup refuses folder paths longer than 70 characters.
- **Not in Program Files.** Setup needs to write into the folder.

## 2. Run Setup.cmd

Double-click **`Setup.cmd`** in the extracted folder. A black window opens and shows each step.

If Windows shows a blue "Windows protected your PC" box, it's because the file came from the internet. You can read [Setup.cmd](../Setup.cmd) and [scripts/setup.py](../scripts/setup.py) first if you like. They are plain text.

**Python first.** Setup needs Python 3.12, 3.13 or 3.14, 64-bit. Python 3.15 is too new. If none is found, Setup offers to install Python 3.14 from python.org using winget, which is part of Windows. Type `Y` to accept. Without winget, it tells you to get the "Windows installer, 64-bit" from [python.org](https://www.python.org/downloads/windows/) and run Setup again. The Microsoft Store version of Python isn't used.

Then Setup runs six steps:

| Step | What it does |
|---|---|
| **1. Checking this PC** | Checks the Windows version, the processor, the folder (path length, OneDrive) and Smart App Control. Also checks that VaarthAI isn't already running. |
| **2. Looking at the graphics card** | Asks `nvidia-smi` about your NVIDIA card and picks a PyTorch version and a speech model that fit. It then tells you how much it will download and asks **Continue?** Type `y` and press Enter. |
| **3. Installing packages** | Downloads PyTorch (about 2.9 GB for NVIDIA cards, about 0.1 GB without one) and the other packages into `sidecar\.venv`. Nothing is installed system-wide. Installing PyTorch takes a few minutes and is quiet while it works. |
| **4. Getting the speech model** | Downloads Whisper large-v3 or medium (about 3.1 GB) from huggingface.co and checks it. |
| **5. Testing the microphone** | Records four seconds and measures how loud it was. Say something. The sound is thrown away. |
| **6. Starting VaarthAI** | Starts the app. |

The total is about 6 GB on an NVIDIA PC. You can stop Setup at any time with Ctrl+C or by closing the window. Run it again and it continues where it stopped. Finished downloads are kept, and an interrupted download resumes.

Setup only connects to download.pytorch.org, pypi.org and huggingface.co, and uploads nothing.

### Setup options

For most people, double-clicking is enough. To use an option, open a Command Prompt in the VaarthAI folder and type, for example, `Setup.cmd --check`.

| Option | What it does |
|---|---|
| `--check` | Only reports what would be downloaded. Changes nothing. |
| `--model medium` or `--model large-v3` | Uses that model instead of the automatic choice. Setup remembers it. |
| `--skip-mic` | Skips the microphone test. |
| `--no-start` | Doesn't start the app at the end. |

## 3. First start

When Setup finishes, a small glass pill appears at the bottom of the screen. The first time, the full window also opens and shows how it works.

1. Wait until the pill says **Hold Right Ctrl to talk**. Loading the speech model takes a moment.
2. Click into any text box, for example Notepad.
3. Hold **Right Ctrl**, say a sentence in Tamil, English or Tanglish, and let go.
4. The English text is typed where your cursor is.

From now on, start VaarthAI by double-clicking **`VaarthAI.cmd`**. You don't need Setup again. VaarthAI lives in the tray, near the clock. Closing the full window keeps it running. To stop it, use **Quit VaarthAI** in the tray menu or in Settings.

VaarthAI doesn't start with Windows by itself. If you want it to, put a shortcut to `VaarthAI.cmd` in your Startup folder: press Win+R, type `shell:startup`, press Enter, and paste the shortcut there.

## Updating to a new version

1. Quit VaarthAI from the tray icon.
2. Download the new ZIP and extract it **into the same folder**, replacing the old files. Keep the `sidecar\.venv` folder.
3. Run `Setup.cmd` again. It checks what is there and installs only what changed.

Your settings, your dictionary and any saved recordings are kept, because they live in `%APPDATA%\VaarthAI` and `%LOCALAPPDATA%\VaarthAI`, not in the program folder. The speech model is kept too.

If you extract the new version into a **different** folder instead, Setup builds a new `sidecar\.venv` there and downloads PyTorch again (about 2.9 GB). The speech model isn't downloaded again. Delete the old folder afterwards.

If you used `git clone`, run `git pull` and then `Setup.cmd`.

## Uninstalling

1. Quit VaarthAI from the tray icon.
2. Delete the VaarthAI folder.
3. Delete `%APPDATA%\VaarthAI` (settings and your dictionary) and `%LOCALAPPDATA%\VaarthAI` (saved recordings, downloads, error log). Paste each into the File Explorer address bar to open it.
4. In `%USERPROFILE%\.cache\huggingface\hub`, delete the folders starting with `models--openai--whisper` (the speech model) and `models--Qwen` (the built-in prompt writer, if you downloaded it). Leave other folders there alone if other programs use them.
5. If you saved a prompt mode key: open **Credential Manager**, **Windows Credentials**, and remove the entries starting with `VaarthAI/prompt/`.
6. If Setup installed Python for you, remove it in **Settings, Apps** if nothing else needs it.

## Troubleshooting

### Messages from Setup

| Setup says | What to do |
|---|---|
| *scripts\setup.py is missing* | You ran Setup.cmd from inside the ZIP. Extract the ZIP first (right-click, **Extract All**). |
| *VaarthAI needs Python 3.12, 3.13 or 3.14, 64-bit* | Let Setup install Python 3.14, or install it from python.org yourself. Choose 3.14, not 3.15. |
| *VaarthAI needs a 64-bit Intel or AMD PC* | Windows on ARM isn't supported yet. |
| *VaarthAI needs Windows 10 version 2004 or newer* | Update Windows. |
| *VaarthAI is running* | Quit it from the tray icon, then run Setup again. |
| *This folder's path is too long for Windows* | Move the VaarthAI folder somewhere shorter, such as `C:\Users\<you>\VaarthAI`. |
| *This folder is inside OneDrive* | Move the VaarthAI folder out of OneDrive. |
| *Smart App Control is on* | See [Smart App Control](#smart-app-control) below. |
| *Drive C:\ needs about N GB free* | Free some space, then run Setup again. |
| *NVIDIA software is installed, but it can't describe the graphics card* | The driver is probably old or damaged. Update it from [nvidia.com/drivers](https://www.nvidia.com/drivers) and run Setup again. You can also choose to install for the processor only, which is slow. |
| *Its driver is too old* | Your NVIDIA driver is older than version 528. Update it from [nvidia.com/drivers](https://www.nvidia.com/drivers). |
| *The download keeps failing* | Check the internet connection and run Setup again. It continues from where it stopped. |
| *something other than the file came back, perhaps a network login page* | A hotel, office or college network may want you to sign in first. Open a web page, sign in, then run Setup again. |
| *The server refused the download* | Try again later. If it keeps happening, report it with the message. |
| *The download was damaged and has been removed* | Run Setup again. |
| *The drive is full* | Free some space and run Setup again. It continues from there. |
| *Could not create ...\.venv. Is this folder writable?* | Move the VaarthAI folder to your user folder. Program Files isn't writable. |
| *Installing packages failed* | The lines above it say why. Usually it's the internet connection. Run Setup again. |
| *Windows blocked part of the speech engine because it is not signed* | See [Smart App Control](#smart-app-control). |
| *PyTorch cannot use the graphics card* | Update the NVIDIA driver, restart the PC, and run Setup again. |
| *The installation did not pass its test* | Run Setup again once. If the same message comes back, report it with the message. |
| *No working microphone* or *heard almost nothing* | Plug a microphone in, or pick another one in Windows **Settings, System, Sound**. In **Settings, Privacy & security, Microphone**, turn on *Let desktop apps access your microphone*. Setup carries on either way. |

### Smart App Control

Some Windows 11 PCs run Smart App Control. It only lets known or signed programs load, and it may refuse PyTorch, the library that runs the speech model, because its files aren't signed. Setup warns you before downloading and asks whether to try anyway.

If it is blocked, VaarthAI can't run on that PC yet. **Please leave Smart App Control on.** It protects the whole PC, and VaarthAI isn't worth lowering that protection for. A version built on signed components is on the [roadmap](ROADMAP.md).

### Messages in the app

The app shows problems on the pill and on the Home page of the full window.

| The app says | What to do |
|---|---|
| *Windows blocked a file VaarthAI needs* | Smart App Control, see above. |
| *The graphics card is out of memory* | Close games and other apps that use the graphics card, then dictate again. |
| *The speech model didn't finish downloading* | Run `Setup.cmd` again. It needs about 3.5 GB of free space. |
| *The speech model couldn't start* | Restart VaarthAI. If it happens again, use **Help, Report a problem**. |
| *Your word list has a mistake in it* | You edited `glossary.json` by hand and a comma or quote is wrong. Open **Dictionary** to see where. Until it's fixed, only the built-in words are used. |
| *The microphone stopped working* | Check that it's connected. What it heard is in Last result on the Home page. |
| *VaarthAI couldn't use the microphone* | Choose another one in **Settings, Microphone**, or allow microphone access for desktop apps in Windows privacy settings. |
| *Stopped after 10 minutes* | One dictation can be 10 minutes at most. What you said is in Last result. |
| *Not typed, because you switched windows* | You changed windows before the text was ready. Copy it from the pill or Last result. |
| *Windows won't let VaarthAI type in that app* | The app runs as administrator. Copy the text and paste it. |
| *Not typed into a password box* | On purpose. VaarthAI never types into password boxes. |
| *Shortcut isn't working. Restart VaarthAI* | Quit and start VaarthAI again. |
| *Settings weren't saved* | Another program has the settings file open. The change works now, and VaarthAI keeps trying. |

### It's slow

- Check the pill's **⋯** button tooltip. It names the model and says CPU or CUDA. CPU means the graphics card isn't used. See [NVIDIA.md](NVIDIA.md).
- On a laptop, plug in the charger.
- Close games and other apps that use the graphics card.

### Still stuck

Use **Help and feedback, Report a problem** in the full window. You see exactly what will be sent before anything opens, and what you said isn't included. Or open a [GitHub issue](https://github.com/Hoppdie/vaarthAI/issues). The error log `%LOCALAPPDATA%\VaarthAI\errors.log` notes what kind of error happened and where in the code, never what you said.

## For developers

You still install with `Setup.cmd`. It creates `sidecar\.venv`, a normal virtual environment on a python.org Python, with VaarthAI installed in editable mode, so your code changes are used the next time it starts.

To run the app with a console, so you can see what it prints:

```bat
sidecar\.venv\Scripts\python.exe -m vaarthai_app
```

Quit any running copy first: only one VaarthAI runs at a time, and starting a second one opens the window of the first.

The tests and the rules for pull requests are in [CONTRIBUTING.md](../CONTRIBUTING.md). Most tests need no GPU and run in CI. `test_app_e2e.py` needs the model and an NVIDIA card; run it yourself after changing the engine or the controller. The modules are described in [ARCHITECTURE.md](ARCHITECTURE.md).
