# Offline Studio

**A private AI studio for Windows that runs entirely on your own PC.** Chat, live voice conversation, image
understanding, image generation and a hands-free assistant, with no account, no subscription and nothing leaving the
machine. The web is used only when you ask for it.

[**Download the latest release**](https://github.com/saket3106/Offline-Studio/releases/latest) · Windows 10 / 11, 64-bit ·
NVIDIA, AMD, Intel or no graphics card

![Offline Studio chat: a local model answers with a formatted comparison table](docs/screenshots/chat.png)

---

## What's new in 1.3

- **Transcribe recordings on your PC.** Attach a meeting, lecture, voice note or video (MP3, M4A, WAV, MP4 and more)
  and get a timestamped transcript plus a summary with decisions and action items, or ask anything about it. The
  recording never leaves your computer.
- **See every time the app went online.** Settings ▸ Internet & privacy now shows whether anything left this PC in the
  last 7 days, and if so where, why (web search, update check, model download) and when. It records the place, never
  what was sent.
- **Spreadsheet analysis.** Ask about a CSV or Excel file ("total sales by region", "top 5 customers") and the answer is
  calculated from every row, not guessed from an excerpt.
- **Chat from your phone on home Wi-Fi** (off until you turn it on in Settings ▸ Desktop & startup). Pair once with a
  six-digit code; answers run on your PC's model.
- **Long chats remember their beginning.** Older turns are condensed instead of dropped, and very long chats open fast.
- **Type while it answers.** A message you send during an answer waits and goes as soon as the answer finishes.
- **Tray icon** with New chat, Voice conversation and Quit, and an optional check for new versions (off by default).

## What's new in 1.2

- **Runs on any Windows PC.** Offline Studio detects your processor, memory and graphics card and picks the fastest
  engine on its own: NVIDIA (CUDA), then any other graphics card (Vulkan), then the processor. If a model fails to load
  on the graphics card, it falls back automatically instead of stopping.
- **A one-click installer.** `OfflineStudio-1.2.0-Setup-x64.exe` installs for your user account with no administrator
  prompt. Upgrades keep your chats, settings and models, and uninstalling never deletes them.
- **A first-run welcome that sets up your PC.** It shows what your computer can do and recommends models that suit it.
  You download them from inside the app: each download asks first and shows its size and time left.
- **Live Voice.** A natural spoken conversation: replies are spoken word by word, you can interrupt at any time, words
  appear while you talk, and it understands English, Hindi and Marathi. "Hey Studio" wakes the Assistant, which also
  lowers your music while it listens.
- **The chat model can see.** Attach a photo and ask about it, or restyle it from a template gallery in Image Studio.
- **A refined, pure-black interface.** An AMOLED-black theme, a redesigned Appearance page (theme, accent, fonts,
  density) and Data controls for storage, export and clean-up.
- **Faster and steadier.** Models load memory-mapped, the window no longer stalls during start-up, and built-in run
  diagnostics record any slowdown so it can be fixed.

The full list is in the [release notes](https://github.com/saket3106/Offline-Studio/releases/latest).

## Screenshots

| | |
|---|---|
| ![Home screen in the pure-black theme](docs/screenshots/home.png) | ![The welcome's "Set up this PC" step with recommended models](docs/screenshots/welcome-this-pc.png) |
| **Home.** Ask anything, attach files, or start Live Voice. | **Welcome.** Recommends models that suit your hardware. |
| ![Model library with hardware summary and model catalog](docs/screenshots/model-library.png) | ![Image Studio template gallery](docs/screenshots/images.png) |
| **Model library.** Your PC, your models, and a catalog that tells you how each one will run. | **Images.** Generate, edit, restyle and upscale pictures locally. |

![Appearance settings with theme tiles, accents and fonts](docs/screenshots/appearance.png)

## Features

| Area | What it does |
|---|---|
| **Chat** | Streaming answers from local models (Qwen3.5, Gemma 4, GPT-OSS 20B and any GGUF file), projects, conversation history and file attachments |
| **Documents** | Reads PDF, Word and text files and answers with page-level citations; analyses CSV and Excel sheets with exact calculations |
| **Recordings** | Transcribes meetings, lectures, voice notes and videos with timestamps, then summarizes or answers questions about them |
| **Web, when needed** | Searches only when a question needs current facts (it asks first unless you allow it), and cites the pages it used; set it to Never in Settings |
| **Vision** | Describes, reads and answers questions about images with the chat model itself |
| **Image Studio** | Text-to-image, photo editing and restyling with FLUX.2 Klein, plus 4x upscaling |
| **Live Voice** | Talk naturally: speech recognition with Whisper, spoken replies with Kokoro, interruptions, live transcripts, English / Hindi / Marathi |
| **Assistant** | "Email my father at 7:30 tomorrow saying …", "send this on WhatsApp", "open Spotify": it drafts, shows you a card and acts once you confirm |
| **Agent mode** | Carries out multi-step tasks in a folder you choose; it asks before anything risky, or you can grant full access |
| **Run diagnostics** | Records slow operations, freezes and errors on your PC only, with a one-click copy for bug reports |

## Requirements

- Windows 10 or 11, 64-bit.
- **Any graphics card, or none.** An NVIDIA card with 6 GB or more of video memory is the fastest (tested on an RTX
  4060 Laptop, 8 GB). AMD and Intel graphics run through Vulkan. Without a graphics card, chat runs on the processor
  with smaller models, more slowly. Image generation needs an NVIDIA card with about 6 GB of video memory.
- 16 GB of RAM is recommended. The welcome suggests lighter models on PCs with less.
- Disk: about 3 GB for the app, plus the models you choose (roughly 1 to 12 GB each).

Everything the engines need (CUDA and Vulkan runtimes included) is in the package; there is nothing else to install.

## Install

**Installer (recommended).** Download `OfflineStudio-<version>-Setup-x64.exe` from the
[latest release](https://github.com/saket3106/Offline-Studio/releases/latest) and run it. No administrator rights are
needed; it installs to `%LOCALAPPDATA%\Programs\OfflineStudio` and adds a Start menu entry. Windows SmartScreen may warn
because the app is not code-signed: choose **More info → Run anyway**.

**Portable.** Download `OfflineStudio-<version>-win64.zip`, right-click it, choose **Extract All…**, and open
`Application\Offline Studio.exe`.

Either way you get the same layout:

```
OfflineStudio\
├── Application\   the program, replaced on every upgrade
├── Models\        your downloaded models and the bundled engines; never deleted by an upgrade or uninstall
└── UserData\      chats, settings, images, logs and diagnostics; never touched by setup
```

To check a download, compare its SHA-256 with `SHA256SUMS.txt` on the release page:

```powershell
Get-FileHash .\OfflineStudio-1.2.0-Setup-x64.exe -Algorithm SHA256
```

## First run

1. The welcome asks how you like the app to look, then shows **This PC**: your processor, memory, graphics card and
   which engine chat will use.
2. Pick the recommended models. Each download asks first, shows its size, and keeps going if you close the welcome.
3. Start chatting. You can change or add models any time in **Settings → Model library**, including any GGUF file you
   already have (**Add a model file**).

## Privacy

Everything runs locally. Nothing is sent anywhere unless a web search runs (it asks first by default), you send an email
or message, download a model, or turn on the update check. Settings ▸ Internet & privacy ▸ Network activity lists every
time the app or one of its helpers reached outside your PC and home network. Chats, settings, the email password (encrypted with Windows DPAPI), generated images and diagnostics stay in
`UserData\` on your PC.

## How it works

```mermaid
flowchart LR
    UI["React UI<br/>(frontend-source → ui/)"] <-->|Qt WebChannel| APP["app.py<br/>PySide6 desktop host"]
    APP --> ROUTER["router.py / intelligence_*<br/>intent + tool routing"]
    ROUTER --> CHAT["model_runtime.py<br/>llama-server (CUDA / Vulkan / CPU)"]
    ROUTER --> AGENT["agent_runtime.py<br/>workspace + permissions + MCP"]
    ROUTER --> DOCS["document_tools / rag_engine<br/>PDF + file retrieval"]
    ROUTER --> WEB["research_network.py<br/>web search on request"]
    ROUTER --> ACT["assistant_host / assistant_actions<br/>email, apps, WhatsApp, power"]
    APP --> IMG["image_pipeline.py<br/>stable-diffusion.cpp (FLUX.2)"]
    APP --> VOICE["voice_runtime / live_voice<br/>whisper.cpp + Kokoro"]
    APP --> DB[("SQLite<br/>chats, memory, settings")]
```

- **Desktop host:** `app.py` creates the Qt window, serves the built React UI and exposes the WebChannel bridge the UI
  calls.
- **Native engines** run as local child processes: `llama-server` (llama.cpp) for chat and vision, whisper.cpp for
  speech and `sd-cli` (stable-diffusion.cpp) for images. `model_library.py` reads the hardware and recommends models;
  `integrated_runtime.py` starts the chat engine on CUDA, Vulkan or the processor and falls back when one fails.
- **Models** are found by file name under `Models\`; the in-app catalog checks each download against the publisher's
  checksum.

More detail is in [`docs/`](docs/): `AGENT_MODE.md`, `MODEL_RUNTIME.md`, `MODEL_MANAGER.md` and
`RUNTIME_COMPATIBILITY.md`.

## Developing

Requires Python 3.12, Node 20+ and pnpm.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt -r requirements-agent.txt
cd frontend-source; pnpm install --frozen-lockfile; pnpm exec vite build; cd ..   # builds ui/
$env:OFFLINE_GPT_DATA_DIR = "$env:LOCALAPPDATA\OfflineStudio-dev"   # keep test data away from real chats
.\.venv\Scripts\python app.py
```

Tests:

```powershell
python -B tests/run_suite.py                                   # backend, one process per file
cd frontend-source; npx vitest run; node --test src/*.test.js  # frontend
```

The source checkout does not include the native engines. For a complete working app, use a release, or copy
`Application\` engines and `Models\Engines\` from one.

## Releases

Every push runs the unit suite on GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)). Pushing a version tag such as
`v1.2.0` runs [`release-windows.yml`](.github/workflows/release-windows.yml): it builds the app with PyInstaller, adds
the pinned engine bundle (`build/runtime.lock.json`), builds the installer with Inno Setup
([`build/installer.iss`](build/installer.iss)) and the portable zip, and uploads both with `SHA256SUMS.txt` to a draft
release for review before publishing.

## License and third-party components

Offline Studio bundles llama.cpp, whisper.cpp and stable-diffusion.cpp (MIT), Qt / PySide6 (LGPL v3), Kokoro, the
NVIDIA CUDA runtime (redistributable under NVIDIA's EULA) and the Inter font (OFL). Models are not included; each has
its own license; check it before use.
