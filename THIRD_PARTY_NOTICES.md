# Third-party notices

VaarthAI's own code is under the [MIT licence](LICENSE). It relies on the work below.

**This repository contains none of it.** Setup downloads each package from its publisher (pypi.org, download.pytorch.org) and the speech model from huggingface.co, and most packages bring their licence text along, in `sidecar\.venv\Lib\site-packages\<package>.dist-info`.

## Qt and PySide6 (LGPL)

VaarthAI's windows are drawn with **Qt for Python (PySide6)** and **Qt**, © The Qt Company Ltd. and other contributors, used under the **GNU Lesser General Public License, version 3**.

- Licence: <https://www.gnu.org/licenses/lgpl-3.0.html>, which adds to <https://www.gnu.org/licenses/gpl-3.0.html>
- Source code: <https://code.qt.io/cgit/pyside/pyside-setup.git/> and <https://download.qt.io/official_releases/qt/>
- VaarthAI does not modify Qt or PySide6. They are separate files that you may replace with your own build: install it into `sidecar\.venv` with pip.

## Speech model

| Component | Copyright | Licence |
|---|---|---|
| Whisper large-v3 and medium (weights) | OpenAI | MIT in OpenAI's repository; the Hugging Face pages these files come from say Apache-2.0 |
| Qwen2.5-1.5B-Instruct (prompt mode's built-in writer, downloaded only if you ask) | Alibaba Cloud, Qwen team | Apache-2.0 |

## Python packages used directly

| Component | Licence |
|---|---|
| PyTorch | BSD-3-Clause. NVIDIA builds include CUDA libraries under NVIDIA's own licence |
| Transformers, Accelerate, Safetensors, Tokenizers, huggingface_hub (Hugging Face) | Apache-2.0 |
| NumPy | BSD-3-Clause, with parts under 0BSD, MIT, Zlib and CC0-1.0 |
| sounddevice | MIT. Includes PortAudio, under PortAudio's MIT-style licence |
| anthropic (Claude SDK, for prompt mode) | MIT |
| pydantic, pydantic-core, jiter, httpx2 | MIT, BSD-3-Clause |

These bring in further packages under MIT, BSD, Apache-2.0, MPL-2.0 (certifi, tqdm) and similar licences.

## Names

VaarthAI is an independent project. It is not affiliated with or endorsed by OpenAI, Anthropic, Alibaba Cloud, The Qt Company, NVIDIA, Hugging Face, Microsoft or Apple.

<!--
For the maintainer, before shipping an installer or Store package that CONTAINS these files:
- include the full LGPL-3.0 and GPL-3.0 texts, and every bundled package's licence file
- keep the Qt DLLs as separate, replaceable files (no single-file bundle)
- publish the build script, so a user can rebuild with a modified Qt
- offer the exact Qt and PySide6 source versions that were bundled
- bundle only QtCore, QtGui, QtWidgets and the plugins they load. Both PySide6 packages also
  contain modules that Qt lists as GPL, not LGPL: Graphs, Virtual Keyboard, HTTP Server, Network
  Authorization and Quick 3D in Addons; Quick Timeline and Lottie in Essentials
- leave out sounddevice's libportaudio64bit-asio.dll (Steinberg ASIO terms)
- check NVIDIA's CUDA redistribution terms if PyTorch is bundled
-->
