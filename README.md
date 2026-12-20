# Offline Studio

**A private AI studio for Windows that runs entirely on your own PC.** It does chat, live voice conversation, image
understanding and generation, PowerPoint, Excel, Word and PDF files, and PDF editing, scans included. There is no
account and no subscription, and nothing leaves the machine; the web is used only when you ask for it.

[**Download the latest release**](https://github.com/saket3106/Offline-Studio/releases/latest) · Windows 10 / 11, 64-bit ·
NVIDIA, AMD, Intel or no graphics card

![Offline Studio chat: a local model answers with a formatted comparison table](docs/screenshots/chat.png)

---

## What's new in 1.6

1.6 is about trust: answers that stay with your document, actions that are checked before the app says "done", a memory
that understands you in your own words, and an app that keeps going when a part of it fails. It is still completely local.

### At a glance

Measured on the development PC (RTX 4060 Laptop GPU 8 GB, 16 GB RAM) with our own test sets, so read them as a comparison
with the version before, not as a general score.

| | Before | 1.6 |
|---|---|---|
| Short documents: right answer, or a clear "not in the file" | 31 of 53 | **53 of 53** (about 1.2 s slower) |
| Long documents asked about in another language | 24 of 120 | **93 of 120** (about 2.7 s slower) |
| Questions about you, worded differently from what you saved | 2 of 24 | **23 of 24** |
| Spoken Hindi and Marathi commands (synthetic voice) | 15 of 36 | **21 of 36** |
| Research questions | 91 of 100 | **96 of 100** (measured shortly before the final build) |
| Longest pause of the window in a long chat | 791 ms | **59 ms** |

### What changed

- **Documents that say where the answer comes from.** Under an answer you see the file and page, "Only partly in" or "Not
  in" the file. The web is searched only when you press the button. Questions may be in Hindi, Marathi or English.
- **PC actions that are checked.** The app looks whether the thing really happened and reports that, also when it did not.
- **Memory by meaning.** Saved facts are found even when you ask in other words. What you tell it inside a project stays
  in that project, and a newer fact replaces the older one.
- **Thumbs that count.** A rating changes the next answers in that chat. After a thumbs down, one click says why: too
  long, too short, too complicated, not correct, or not what you asked.
- **Studio Live.** Better at being interrupted, at stopping only the voice or the whole task, and at Hindi and Marathi.
- **Keeps going.** If the model, the page or the speech engine stops, or the PC sleeps, the app recovers and your chats
  stay. Backups are made every day by themselves.
- **One memory manager.** Models no longer compete for RAM. A model that does not fit is refused with the numbers, and the
  app offers an installed one that does.
- **Smaller PCs.** Simulated on the development PC, words per second: the 9B model wrote 41 with 8 GB of graphics memory, 19 with
  6 GB and 8 with 4 GB; the 4B model 74, 74 and 33, and 12 on the processor alone.

### Known limits

- Hindi and Marathi speech is the weakest part, and it was tested with a synthetic voice only.
- Smaller graphics cards were simulated, not tested on real ones. An eight-hour run of this version is still to be done.

## What's new in 1.5

- **Studio Live can use your PC for you.** Say "open the video with the red pepper", "search for black holes here" or
  "scroll down" and Offline Studio looks at the window in front, moves the real mouse, clicks and types, one checked step
  after another. It pauses when you take the mouse, asks before it sends or deletes something, and works on your PC only.
  It is off until you switch it on in Settings. Best with an 8 GB NVIDIA card: one look takes about 1 to 4 seconds.
- **Dictation you can watch and correct.** Words appear while you speak, new ones in grey. Fix a word while you talk: the
  correction stays and your speech goes on after it. A short pause no longer ends it.
- **Live Voice that keeps up.** Change, add to or cancel a running task by voice; natural pauses; Hindi and Marathi commands.
- **Better answers about your documents**, projects that know their files with undo for delete, research that shows what
  it found for each part, and one memory for chat, voice and the Assistant.
- **Updates inside the app** that download only the files that changed.
- **A real download manager.** Every model download shows its progress, size, speed and time left, and can be paused,
  resumed or cancelled. Downloads continue after a restart, and models can be deleted from the app.
- **A much larger model library.** More chat models, image-generation models, and a Hugging Face browser that marks
  what runs on your PC.
- **A calmer first start.** The welcome no longer flickers and recommends the models each feature needs.
- **One download and everything works.** Chat, Live Voice and the Assistant share the chat model you pick. The installer
  includes "Hey Studio", the Kokoro voices and speech recognition: Whisper large-v3 turbo for NVIDIA graphics cards and
  the quicker Whisper small for every other PC, chosen by itself.
- **Clearer settings.** Memory, Backup and Internet search are rebuilt in the same style as the other pages, and models
  are described in plain words instead of codes.
- **Projects save by themselves.** No save button; "Saved" appears when your change is stored.
- **Smoother and steadier.** Less redrawing in the background, Back and Forward that always work, and fixes for menus in
  small windows.
- **Answers in the model's own words.** Fixed refusal sentences and answer templates are gone.
- **An online setup that opens at once**, downloads the app with a progress bar and checks it.
- Offline Studio stands alone: the Ollama and LM Studio section is gone.

## What's new in 1.4

1.4 is the biggest update since the first release. Offline Studio now makes real PowerPoint, Excel, Word and PDF
files and edits PDFs, including scanned ones. It understands requests the way people actually type them, answers up to
3x faster on code and quoted text, and uses far less memory. All of it still runs on your own PC.

### At a glance

Measured on the development PC (RTX 4060 Laptop GPU 8 GB, 16 GB RAM), before and after the 1.4 work:

| | Before | 1.4 |
|---|---|---|
| Editing code, tokens per second (Qwen3.5 9B / Gemma 4 E4B / Qwen3 4B) | 41 / 62 / 75 | **98 / 190 / 236** |
| Qwen3 8B with a 32k window on an 8 GB card | 16.6 tokens/s | **31.4 tokens/s** |
| Free RAM while a chat model loads (from about 7.6 GB) | 1.0–2.3 GB | **6.1–6.7 GB** |
| Next answer after you press Stop | model reloads (2.5–10 s) | **first word in 0.33 s** |
| Chat model reloads in one session of making pictures | 16 | **0** while you stay on Images |
| Request-understanding test, 200 everyday prompts | 108 / 200 | **200 / 200**, and 109 unseen prompts at 100% |
| Page code loaded at start | 1,270 KiB | **1,096 KiB** |
| Page stylesheet | 637 KiB | **583 KiB** |

### Make real files, not just text

The model writes plain text; code does the layout, the maths and the checks.

- **Slides (.pptx).** "Make a 10-slide pitch deck about …" builds a PowerPoint deck. Each slide's layout is chosen
  from its content: title, summary, two columns, KPI cards, native charts, timelines, tables or code. There are five
  themes, text is sized to fit, and long tables, timelines and code continue on more slides. You can make slides from
  an attached PDF or from the previous answer.
- **Spreadsheets (.xlsx).** You get real formulas, not typed-in numbers. Totals, growth %, GST, qty × price and loan
  EMI schedules (PMT; the last payment clears the loan) are formulas Excel recalculates. Each workbook is re-opened and
  its totals checked before you get it, with a native chart beside the table. Lakh, crore, ₹/Rs and Indian digit
  grouping are read as numbers.
- **Word and PDF.** Tables become real tables, code is monospaced, and bold and italic are formatting instead of
  stars. PDFs draw Hindi, Tamil, Japanese and emoji with built-in fonts instead of dropping them.
- **Export what you already have.** "Export this table to Excel" or "save it as a PDF" saves the previous answer
  exactly as written. There is no new model call, so no invented data.

### Edit PDFs, including scans

- **Change text on scanned pages.** Offline OCR (bundled; nothing is downloaded) finds the words. The new text copies
  the size, weight, baseline and ink colour of the old, and the patch matches the paper, so cream stays cream.
- **Put a photo, signature or stamp in its box.** "Put my photo in the photo box" finds the empty box that fits.
  Signatures on white paper are cut out, and nothing is stretched.
- **Fill any form.**
  - Fillable PDFs get their own fields filled: "fill in date of birth 12/03/1990, country India, tick the terms".
  - On flat and scanned forms, values go on the line, in the box or after the printed label, and ticks are drawn in
    the squares.
  - A name that could mean two fields is asked back, not guessed.
- **A PDF editor pane.** "Edit" on a PDF card or in Files opens it beside the chat. Every change is a new version,
  with undo, redo and a history list. Your original file is never written to; "Save copy" makes a new PDF.

### Understands what you mean

- **Typos and mixed languages.** A new request reader (no model, about 1 ms) handles typos ("exel", "powerpiont"),
  Hinglish ("PPT bana do", "Excel mein") and Hindi ("प्रेजेंटेशन बनाओ").
- **Files versus questions.** It tells a file request ("resignation letter, Word format") from a question about a
  program ("how do I lock cells in Excel?"). It makes each file when you ask for several.
- **Pictures only when you ask for one.** "A car loan EMI table in Excel" makes a spreadsheet, not a picture of a car,
  and "paint a picture of our budget" stays text.
- **Vague or forged requests.** Vague requests ("make excel", "I need slides") get a quick question about the topic
  instead of a guess. Forged papers (fake doctor's notes, degrees, ID cards) are refused.
- **Exact sums, no looping.** Sums asked for "number only" come straight from the calculator. A reply that starts
  repeating itself is stopped and trimmed.

### Faster and lighter

- **Much lighter on memory.** Chat models now load straight onto the graphics card instead of passing through RAM.
  On a 16 GB laptop, free memory stays around 6 GB while a model loads instead of falling to 1-2 GB, and loading is as
  fast or faster. Making several pictures in a row no longer reloads the chat model between them.
- **Up to 3x faster on code and quoted text.** Speculative decoding drafts words already in the conversation and checks
  them in one pass. It needs no extra model and no extra memory, and the answers are the same. Free writing is as fast
  as before.
- **Bigger windows on smaller cards.** When a model's attention cache would not fit in video memory, it is stored at 8
  bits instead of spilling layers onto the processor.
- **Stop keeps the model loaded.** Stop takes about 70 ms, and the next message starts at once instead of reloading
  the model.
- **Faster Live Voice.** Spoken turns reuse the model's prompt cache, so after the first turn it re-reads 6x less text
  and replies start in less than half the time.
- **A lighter page.**
  - Rarely used parts (Intelligence, This PC, the PDF editor, Welcome and the workspaces) load when you first open
    them.
  - The stylesheet is 8.5% smaller.
  - The command palette no longer works in the background: with 5,000 chats, each round of background updates costs
    0–2 ms instead of about 300 ms.
- **Quieter when idle.** The graphics-card monitor runs only while a model runs, so a laptop's GPU can sleep. The app
  no longer raises Windows' timer precision. The picture and voice engines now close with the app, even after a
  crash.

### Your PC, your control

- **Optimize for this PC.** Settings ▸ This PC measures your processor, memory, graphics card and drives, then tunes
  threads, memory use and image settings in one click, with Undo. A quick self-check runs at every start (models,
  engines, graphics driver, disk space, database, runtimes, log size) and says only when something needs a look.
- **Offline really means offline.** In the Offline mode, every connection to anything other than this PC is refused,
  from any part of the app, and each attempt is counted so you can see it.
- **Local API for coding tools** (off by default; Settings ▸ Desktop & startup). Editors and coding tools on this PC
  can use your local model through an address on 127.0.0.1 that accepts the common chat-completions format. Tool calls are checked
  against each tool's schema. It never listens on your network and refuses requests from web pages.
- **See how full the context is.** A meter beside Send shows how much of the model's window the chat uses. When older
  messages had to be left out, the answer says so.

### Simpler, and more you can do with an answer

- **A simpler app.** Settings went from 15 sections to 12. The menu bar, status bar, Workspace context panel and
  duplicate menu entries are gone. The Assistant page is now part of chat and Live Voice ("Hey Studio" starts Live
  Voice), and Agent mode and Live Screen sit in the + menu. Phone access was removed, so nothing in the app listens on
  your network.
- **More you can do with an answer.** Branch from here, copy as plain text, save as PDF, quote a selection with "Ask
  about this", and find words inside your past messages with Ctrl+K.
- **Fixes.**
  - The first-run welcome now appears on a fresh install.
  - Dialogs no longer close when you switch windows.
  - Emptying the Library Trash removes items for good.
  - Edit whole image works again.
  - The app closes faster.

**Good to know.** Updating from 1.3 keeps your chats, settings and models. The OCR reads English letters, digits and
punctuation: on a scanned page you can write Hindi, but you can't search for Hindi text.

## What's new in 1.3

- **Transcribe recordings on your PC.** Attach a meeting, lecture, voice note or video (MP3, M4A, WAV, MP4 and more)
  and get a timestamped transcript plus a summary with decisions and action items, or ask anything about it. The
  recording never leaves your computer.
- **See every time the app went online.** Settings ▸ Internet & privacy now shows whether anything left this PC in the
  last 7 days, and if so where, why (web search, update check, model download) and when. It records the place, never
  what was sent.
- **Spreadsheet analysis.** Ask about a CSV or Excel file ("total sales by region", "top 5 customers") and the answer is
  calculated from every row, not guessed from an excerpt.
- **Chat from your phone on home Wi-Fi** (removed in 1.4).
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
| **Chat** | Streaming answers from local models (Qwen3.5, Gemma 4, GPT-OSS 20B and many more from the library, or any GGUF file), projects, conversation history and file attachments |
| **Documents** | Reads PDF, Word and text files and answers with page-level citations; analyses CSV and Excel sheets with exact calculations |
| **Office files** | Makes PowerPoint decks, Excel workbooks with live formulas and charts, Word documents and PDFs from one sentence, and exports any answer as a file |
| **PDF editor** | Changes text on normal and scanned pages, places photos and signatures in their boxes, and fills fillable, flat and scanned forms; every edit is a version you can undo, and the original is never changed |
| **Recordings** | Transcribes meetings, lectures, voice notes and videos with timestamps, then summarizes or answers questions about them |
| **Web, when needed** | Searches only when a question needs current facts (it asks first unless you allow it), and cites the pages it used; set it to Never in Settings |
| **Vision** | Describes, reads and answers questions about images with the chat model itself |
| **Image Studio** | Text-to-image, photo editing and restyling with FLUX.2 Klein, plus 4x upscaling |
| **Live Voice** | Talk naturally: speech recognition with Whisper, spoken replies with Kokoro, interruptions, live transcripts, English / Hindi / Marathi |
| **PC actions** | In chat or Live Voice: "Email my father at 7:30 tomorrow saying …", "send this on WhatsApp", "open Spotify": it drafts, shows you a card and acts once you confirm |
| **Agent mode** | Carries out multi-step tasks in a folder you choose (from the + menu); it asks before anything risky, or you can grant full access |
| **This PC** | One-click tuning for your hardware, a self-check at every start, and advice from your last session, all with Undo |
| **Local API** | An optional chat-completions API on 127.0.0.1 for editors and coding tools (off by default) |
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

**Installer.** Download `OfflineStudio-<version>-Setup-x64.exe` from the
[latest release](https://github.com/saket3106/Offline-Studio/releases/latest) and run it. The first time, Windows scans
the whole file before it opens, which can take from 15 seconds to a minute. From 1.5 on,
`OfflineStudio-<version>-Online-Setup.exe` (2 MB) opens at once and downloads the rest. No administrator rights are
needed; it installs to `%LOCALAPPDATA%\Programs\OfflineStudio` and adds a Start menu entry. Windows SmartScreen may warn
because the app is not code-signed: choose **More info → Run anyway**.

**Portable.** Download `OfflineStudio-<version>-win64.zip`, right-click it, choose **Extract All…**, and open
`Application\Offline Studio.exe`.

Either way you get the same layout:

```
OfflineStudio\
├── Application\   the program, replaced on every upgrade
├── Models\        your downloaded models, the bundled engines and OCR models; never deleted by an upgrade or uninstall
└── UserData\      chats, settings, images, logs and diagnostics; never touched by setup
```

To check a download, compare its SHA-256 with `SHA256SUMS.txt` on the release page:

```powershell
Get-FileHash .\OfflineStudio-1.6.0-Setup-x64.exe -Algorithm SHA256
```

## First run

1. The welcome asks how you like the app to look, then shows **This PC**: your processor, memory, graphics card and
   which engine chat will use.
2. Pick the recommended models for the features you want. Each one shows its size, and downloads keep going if you
   close the welcome.
3. Start chatting. You can change or add models any time in **Models**, including any GGUF file you already have.

## Privacy

Everything runs locally. Nothing is sent anywhere unless a web search runs (it asks first by default), you send an email
or message, download a model, or turn on the update check. Settings ▸ Internet & privacy ▸ Network activity lists every
time the app or one of its helpers reached outside your PC and home network. In the **Offline** mode nothing can reach
the internet at all: every attempt is refused and counted. Chats, settings, the email password (encrypted with Windows DPAPI), generated images and diagnostics stay in
`UserData\` on your PC.

## How it works

```mermaid
flowchart LR
    UI["React UI<br/>(frontend-source → ui/)"] <-->|Qt WebChannel| APP["app.py<br/>PySide6 desktop host"]
    APP --> ROUTER["router.py / intelligence_*<br/>intent + tool routing"]
    ROUTER --> CHAT["model_runtime.py<br/>llama-server (CUDA / Vulkan / CPU)"]
    ROUTER --> AGENT["agent_runtime.py<br/>workspace + permissions + MCP"]
    ROUTER --> DOCS["document_tools / rag_engine<br/>PDF + file retrieval"]
    ROUTER --> FILES["intent_router / slide_deck / spreadsheet_engine<br/>pdf_editor / pdf_forms / pdf_ocr"]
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
- **Files and PDFs:** `intent_router.py` reads what a request asks for without a model. `slide_deck.py`,
  `spreadsheet_engine.py` and the Word/PDF writers lay out what the model wrote, then re-open and check the file.
  `pdf_editor.py`, `pdf_forms.py` and `pdf_ocr.py` (PP-OCRv4 on onnxruntime) edit and fill PDFs on a copy.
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
the pinned engine bundle (`build/runtime.lock.json`) and the OCR and speech models (`tools/ocr_models.py`, `tools/voice_models.py`, hash-checked), builds the installer with Inno Setup
([`build/installer.iss`](build/installer.iss)) and the portable zip, and uploads both with `SHA256SUMS.txt` to a draft
release for review before publishing.

## License and third-party components

Offline Studio bundles llama.cpp, whisper.cpp and stable-diffusion.cpp (MIT), Qt / PySide6 (LGPL v3), Kokoro, the
NVIDIA CUDA runtime (redistributable under NVIDIA's EULA), the Inter font (OFL) and the PP-OCRv4 OCR models from RapidOCR
(Apache-2.0). Chat, voice and picture models are not included; each has its own license, so check it before use.
