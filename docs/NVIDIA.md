# NVIDIA graphics cards

VaarthAI's speech engine (Whisper, run by PyTorch) is only fast on an NVIDIA graphics card today. This page says exactly what Setup picks for your card, how much graphics memory it uses, and what has been tested. All the rules below come from [scripts/setup.py](../scripts/setup.py).

## Check your card and driver

Open a Command Prompt and type:

```bat
nvidia-smi
```

The top of the table shows the driver version and your card's name and memory. To see exactly what Setup sees:

```bat
nvidia-smi --query-gpu=name,compute_cap,driver_version,memory.total --format=csv
```

`compute_cap` is the card's CUDA compute capability, and `memory.total` is in MB. If `nvidia-smi` isn't found, either there is no NVIDIA card or its driver isn't installed. Get the driver from [nvidia.com/drivers](https://www.nvidia.com/drivers).

You can also run `Setup.cmd --check`. Step 2 says what it found and which model it would use, and nothing is changed.

## What Setup picks

If the PC has more than one NVIDIA card, Setup looks at the one with the most memory. Then:

| Your card | PyTorch build | Speech model | Notes |
|---|---|---|---|
| No NVIDIA card, or no driver | CPU | Whisper medium | Works, but a sentence can take many seconds. For trying it out. |
| Compute capability below 5.0, or under 3,500 MB | CPU | Whisper medium | Too old or too small for the Tamil models. |
| Driver older than 528 | none | none | Setup stops and asks you to update the driver. |
| 3,500 to 5,499 MB | CUDA | Whisper medium | Good English. Tamil and Tanglish are clearly weaker than with large-v3. |
| 5,500 to 7,499 MB | CUDA | Whisper large-v3 | The best model, but a tight fit. Close games and other GPU apps while dictating. |
| 7,500 MB or more | CUDA | Whisper large-v3 | The best model. |

Which CUDA build you get depends on the compute capability:

| Compute capability | Build | Cards, for example |
|---|---|---|
| 7.5 or higher | `cu128` (CUDA 12.8) | GTX 16 series, RTX 20, 30, 40 and 50 series |
| 5.0 to 7.4 | `cu126` (CUDA 12.6) | GTX 900 and GTX 10 series |

In everyday terms: a 4 GB card gets Whisper medium, a 6 GB card gets large-v3 with a warning, and an 8 GB or larger card gets large-v3. A 3 GB card runs on the processor.

**GTX 16 series.** Setup shows a heads-up for these cards. Some GTX 16-series cards return empty or garbled text in the half-precision (fp16) mode VaarthAI uses. If that happens to you, please report it.

**Choosing the model yourself.** `Setup.cmd --model medium` or `Setup.cmd --model large-v3` overrides the automatic choice, and Setup remembers it. If large-v3 runs out of memory on your card, try medium.

If the driver is installed but `nvidia-smi` can't describe the card, Setup says the driver is probably too old or damaged, and offers to install for the processor only. Updating the driver is the better choice.

## How much graphics memory it uses

Measured on the reference PC, an RTX 5070 Laptop GPU with 8 GB:

| What is running | Graphics memory |
|---|---|
| Whisper large-v3, fp16 | about 3.1 GB allocated |
| Whisper large-v3 plus prompt mode's built-in writer, while it writes | peak of 6.2 GB |

The built-in prompt writer stays in normal memory (RAM) and moves to the graphics card only while it writes a prompt, then moves back. Before it moves, it checks that about 3.4 GB of graphics memory is free. If not, the prompt isn't written: you get a message, and your words are typed as you said them. On a card with less than 8 GB this may happen often. Claude or another service for prompt mode needs no graphics memory. See [USE-CASES.md](USE-CASES.md#coding-with-prompt-mode).

Whisper medium wasn't measured.

Other programs use graphics memory too: games, video editors, some browsers with many tabs, and other AI tools. If VaarthAI says *The graphics card is out of memory*, close them and dictate again.

## Laptops

- **Plug in the charger.** On battery, many laptops slow the graphics card down to save power, so each sentence takes longer.
- **Power mode.** In **Settings, System, Power & battery**, a power mode of *Best performance* helps on some laptops.
- **Graphics settings.** You don't need to pick the NVIDIA card for Python in Windows' Graphics settings. That setting chooses which card draws a program's windows. PyTorch talks to the NVIDIA card directly through CUDA.

## Is the card being used?

The **⋯** button on the pill has a tooltip that names the model and says CUDA or CPU. CPU means the graphics card isn't being used, and the tooltip says it will be slow.

If you have an NVIDIA card but see CPU, run `Setup.cmd` again and read step 2. *PyTorch cannot use the graphics card* means: update the NVIDIA driver, restart the PC, and run Setup again.

## Tested on

| Graphics card | Memory | Model | Status |
|---|---|---|---|
| RTX 5070 Laptop GPU | 8 GB | Whisper large-v3, fp16 | Tested. VaarthAI is developed on it. |
| Any other NVIDIA card | | | Untested |
| AMD or Intel graphics | | | Runs on the processor only, slow |

Everything except the RTX 5070 Laptop is untested. The rules above are what Setup does, not a promise that a card works well.

**Reports are welcome.** If you try VaarthAI on another card, please tell us: the card, its memory, the driver version, Windows version, which model Setup chose, and roughly how long a normal sentence takes to appear. Use **Help, Report a problem** in the app (choose *It's too slow* or *Something else*), or open a [GitHub issue](https://github.com/Hoppdie/vaarthAI/issues).

## AMD and Intel

Not supported for speed yet. VaarthAI runs on the processor on those PCs, which is too slow for daily use. Support for them is on the [roadmap](ROADMAP.md).

## Smart App Control

Some Windows 11 PCs run Smart App Control, which can block PyTorch because its files aren't signed. This happens whatever graphics card you have. Please leave it on. See [INSTALL.md](INSTALL.md#smart-app-control).
