"""Build the public Windows download: the installed Application without any personal data, plus an empty Models
layout with instructions.

Usage:  python tools/make_release_zip.py v1.1.0 [out_dir] [--dry-run] [--stage DIR]
Writes one file (default out_dir: OfflineGPT/Releases), OfflineStudio-<version>-win64.zip, that runs on every Windows
PC as it is (owner, 2026-12-01: no optional packs). It carries the NVIDIA libraries, the Vulkan chat engine for AMD and
Intel graphics and processors without AVX2, and the Visual C++ part the image engine needs; the app picks what suits the
PC when it starts and falls back to the processor when a graphics engine cannot start. GitHub allows 2 GiB per file.
--dry-run prints what would be packed; --stage DIR copies the same files to DIR instead of zipping (to test them, and
for tools/build_installer.py). --root DIR reads Application and Models from DIR instead of OfflineGPT/ (the release
workflow assembles them there from a PyInstaller build and the pinned runtime bundle)."""
import fnmatch, os, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # OfflineGPT/ (this file is OfflineGPT/Source/tools/)
APP = ROOT / 'Application'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # this repository (CI checks it out without OfflineGPT/)
from model_library import NVIDIA_PACK  # noqa: E402  the app checks the same list
sys.path.insert(1, str(Path(__file__).resolve().parent))  # tools/, however this file is loaded
from ocr_models import MODELS as OCR_MODELS, missing as ocr_missing  # noqa: E402
import voice_models  # noqa: E402

TOP = 'OfflineStudio'
MODEL_GROUPS = ('Chat', 'Vision', 'Image', 'Whisper', 'Engines')

# Personal data and machine-specific state never leave this PC.
# Data now lives in ROOT/UserData; the excludes below still guard older installs that kept it inside Application.
EXCLUDE_DIRS = {'generated', 'backups', 'logs', 'cache', 'thumbnails', 'attachments', 'input', 'output', 'diagnostics',
                'profiles', 'test-profiles', 'knowledge', 'memory', 'projects', 'agent-workspaces'}
EXCLUDE_FILES = ['chat.db', 'offline_gpt.sqlite3*', 'offline_gpt_config.json*', '*.dpapi', 'assistant_outbox.json',
                 '*crash.log', '*.log', '*.bak', '*.bak-*', '*.tmp', 'Offline GPT.exe.bak*', 'Offline Studio.exe.bak*',
                 '*.md']  # loose notes in the app folder are the owner's, never part of the app

APP_FILES = {'assistant_system_prompt.md'}  # bundled by the build (spec datas); always shipped

MODELS_README = """Offline Studio downloads models for you: open Models (or the Models step of the welcome) and it
suggests the ones that suit this computer. Every download is checked against its published checksum.

You can also put model files in these folders yourself; Offline Studio finds them by file name.
Chat\\     chat models (GGUF), e.g. Qwen3.5-9B-Q4_K_M.gguf
Vision\\   image-understanding models with their mmproj file
Image\\    image-generation models
Whisper\\  speech recognition; the "Hey Studio" and Whisper small models come with Offline Studio, and the
           installer adds ggml-large-v3-turbo-q5_0.bin for NVIDIA cards (the zip leaves it to a download in the app)
Engines\\  chat engines (the Vulkan engine for AMD and Intel graphics comes with Offline Studio)

More: https://github.com/saket3106/Offline-Studio
"""
START_HERE_TEMPLATE = """Offline Studio <version>. Open Application\\Offline Studio.exe. The first start shows "Set up this PC"
with the models that suit it.

Nothing else to install: Offline Studio finds what this computer has (NVIDIA, AMD or Intel graphics, or only the
processor) and runs chat, voice and images on the best of them. Keep this whole folder together.
"""


# whisper/ ships older copies of the CUDA libraries that already sit in the Application root (the app puts the root
# on PATH when it starts the voice server; verified on GPU), plus demo tools the app never runs.
WHISPER_SKIP = {'cublas64_12.dll', 'cublaslt64_12.dll', 'cudart64_12.dll', 'nvblas64_12.dll', 'whisper-command.exe',
                'whisper-lsp.exe', 'whisper-quantize.exe', 'whisper-stream.exe', 'whisper-talk-llama.exe',
                'whisper-vad-speech-segments.exe', 'llama.dll', 'parakeet.dll', 'sdl2.dll'}
PACK = {name.lower() for name in NVIDIA_PACK}
# sd-cli.exe (images, which need the pack) also imports msvcp140_codecvt_ids.dll, which only the Visual C++ runtime in
# System32 provides; a PC without that runtime would fail to start it. Microsoft allows app-local copies.
# The Vulkan chat engine (catalog id llama-vulkan) ships inside Models/Engines, where the app looks for it. Only the
# files llama-server.exe loads are packed (its 15 CPU builds, the Vulkan backend and the server); the demo tools stay out.
VULKAN = ROOT / 'Models' / 'Engines' / 'llama-vulkan-b12780'
VULKAN_KEEP = ('ggml*.dll', 'libomp.dll', 'llama.dll', 'llama-common.dll', 'llama-server.exe', 'llama-server-impl.dll',
               'mtmd.dll')
PACK_RUNTIME = {'stable-diffusion/msvcp140_codecvt_ids.dll': Path(r'C:\Windows\System32\msvcp140_codecvt_ids.dll')}


def trimmed(rel: Path) -> bool:
    """U8 (2026-12-01): Qt parts the app never loads. Release Qt reads the non-debug .pak files; the UI is English
    (Chromium falls back to en-US.pak); nothing uses QML or a Qt translator."""
    parts = [p.lower() for p in rel.parts]
    if parts[0] != 'pyside6':
        return False
    if len(parts) > 2 and parts[1] == 'resources' and ('.debug.' in parts[-1]):
        return True
    if len(parts) > 2 and parts[1] == 'translations':
        return not (len(parts) == 4 and parts[2] == 'qtwebengine_locales' and parts[3] == 'en-us.pak')
    return len(parts) > 2 and parts[1] == 'qml'


def skipped(rel: Path) -> bool:
    if rel.parts[0] == 'whisper' and rel.name.lower() in WHISPER_SKIP:
        return True
    if rel.parts[:2] == ('kokoro', 'cache'):  # spoken replies cached on this PC
        return True
    if rel.parts[0] in EXCLUDE_DIRS and len(rel.parts) > 1:
        return True
    if trimmed(rel):
        return True
    if len(rel.parts) == 1 and rel.name.lower() in APP_FILES:
        return False
    return any(fnmatch.fnmatch(rel.name, pattern) for pattern in EXCLUDE_FILES) and len(rel.parts) == 1


def files(root=ROOT, large_speech=True):
    """(source, path inside OfflineStudio/) for everything in the download, and the bytes of Qt parts left out.
    large_speech=False leaves out Whisper large-v3 turbo (the zip would pass GitHub's 2 GiB; the app offers it)."""
    app, vulkan = root / 'Application', root / VULKAN.relative_to(ROOT)
    rows, trim = [], 0
    for path in sorted(app.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(app)
        if rel.as_posix().lower() not in PACK and skipped(rel):
            trim += path.stat().st_size if trimmed(rel) else 0
        else:
            rows.append((path, 'Application/' + rel.as_posix()))
    shipped = {name.lower() for _, name in rows}
    missing = {name for name in PACK if 'application/' + name not in shipped}
    if missing:
        raise SystemExit('NVIDIA files missing from Application: ' + ', '.join(sorted(missing)))
    for rel, path in PACK_RUNTIME.items():
        if (app / rel).is_file():
            continue  # already in the folder (a runtime bundle carries it)
        if not path.is_file():
            raise SystemExit(f'{path} is missing on this PC; the image engine needs it in the download.')
        rows.append((path, 'Application/' + rel))
    engine = [p for p in sorted(vulkan.glob('*')) if p.is_file() and any(fnmatch.fnmatch(p.name.lower(), k) for k in VULKAN_KEEP)]
    if not any(p.name.lower() == 'llama-server.exe' for p in engine):
        raise SystemExit(f'The Vulkan chat engine is missing: {vulkan}')
    rows += [(p, f'Models/Engines/{vulkan.name}/{p.name}') for p in engine]
    # The OCR models for scanned PDF pages (pdf_ocr.py) ship too: without them a fresh install cannot edit a scan.
    # The release workflow puts them in its build root with tools/ocr_models.py install (pinned and hash-checked).
    ocr = root / 'Models' / 'OCR'
    if ocr_missing(root):
        raise SystemExit(f'The OCR models are missing or changed in {ocr}: run python tools/ocr_models.py install {root}')
    rows += [(ocr / name, f'Models/OCR/{name}') for name in (*OCR_MODELS, 'README.txt') if (ocr / name).is_file()]
    # Speech (owner, 2026-12-15): "Hey Studio" and voice input work right after installing.
    speech = root / 'Models' / 'Whisper'
    left = voice_models.missing(root)
    if left:
        raise SystemExit(f'Speech models missing or changed in {speech}: {", ".join(left)}. '
                         f'Run python tools/voice_models.py install {root}')
    rows += [(speech / name, f'Models/Whisper/{name}') for name in voice_models.MODELS
             if large_speech or name not in voice_models.LARGE]
    return rows, trim


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    DRY = '--dry-run' in argv
    value = lambda flag: Path(argv[argv.index(flag) + 1]) if flag in argv else None
    STAGE, root = value('--stage'), value('--root') or ROOT
    for flag in ('--stage', '--root'):
        if flag in argv:
            args.remove(argv[argv.index(flag) + 1])
    version = args[0]
    out_dir = Path(args[1]) if len(args) > 1 else ROOT / 'Releases'

    START_HERE = START_HERE_TEMPLATE.replace('<version>', version)
    rows, trim = files(root, large_speech=STAGE is not None)  # the installer (--stage) has room for it, the zip has not
    group = lambda test: sum(p.stat().st_size for p, name in rows if test(name)) / 1e9
    nvidia = lambda name: name.lower().removeprefix('application/') in PACK
    print(f'{len(rows)} files {group(lambda n: True):.2f} GB (NVIDIA {group(nvidia):.2f} GB, '
          f'Vulkan engine {group(lambda n: n.startswith("Models/")):.2f} GB) · Qt parts left out {trim/1e6:.0f} MB')
    if DRY:
        return
    if STAGE is not None:
        top = STAGE / TOP
        if (top / 'Application').exists():
            raise SystemExit(f'{top} already exists; choose an empty folder.')
        for path, name in rows:
            (top / name).parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(path, top / name)  # same drive: no second copy of 2.9 GB (the CI runner's disk is small)
            except OSError:
                shutil.copy2(path, top / name)
        for group_name in MODEL_GROUPS:
            (top / 'Models' / group_name).mkdir(parents=True, exist_ok=True)
        (top / 'UserData').mkdir(exist_ok=True)
        (top / 'Models' / 'Whisper' / 'README.txt').write_text(voice_models.README, encoding='utf-8')
        (top / 'Models' / 'README.txt').write_text(MODELS_README, encoding='utf-8')
        (top / 'START HERE.txt').write_text(START_HERE, encoding='utf-8')
        print(f'staged at {top}')
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f'OfflineStudio-{version}-win64.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for path, name in rows:
            z.write(path, f'{TOP}/{name}')
        z.writestr(f'{TOP}/Application/kokoro/cache/', '')
        z.writestr(f'{TOP}/UserData/', '')  # chats, settings and images go here, never inside Application
        for group_name in MODEL_GROUPS:
            z.writestr(f'{TOP}/Models/{group_name}/.keep', '')
        z.writestr(f'{TOP}/Models/Whisper/README.txt', voice_models.README)
        z.writestr(f'{TOP}/Models/README.txt', MODELS_README)
        z.writestr(f'{TOP}/START HERE.txt', START_HERE)
    if target.stat().st_size >= 2**31:
        print('WARNING: larger than the 2 GiB GitHub release limit:', target.name)
    print(f'{target.stat().st_size/1e9:.2f} GB zip: {target}')


if __name__ == '__main__':
    main(sys.argv[1:])
