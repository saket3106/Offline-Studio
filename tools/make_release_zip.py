"""Build the public Windows download: the installed Application without any personal data, plus an empty Models
layout with instructions.

Usage:  python tools/make_release_zip.py v1.1.0 [out_dir] [--dry-run] [--stage DIR]
Writes two files (default out_dir: OfflineGPT/Releases); attach both to a GitHub release (2 GiB limit per file):
  OfflineStudio-<version>-win64.zip         every PC: chat, voice and images run on the processor (U4, 2026-12-01)
  OfflineStudio-<version>-nvidia-pack.zip   NVIDIA graphics card support; unzip into the same folder
--dry-run prints what would be packed; --stage DIR copies the core files to DIR instead of zipping (to test them)."""
import fnmatch, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # OfflineGPT/ (this file is OfflineGPT/Source/tools/)
APP = ROOT / 'Application'
sys.path.insert(0, str(ROOT / 'Source'))
from model_library import NVIDIA_PACK  # noqa: E402  the app checks the same list

TOP = 'OfflineStudio'

# Personal data and machine-specific state never leave this PC.
# Data now lives in ROOT/UserData; the excludes below still guard older installs that kept it inside Application.
EXCLUDE_DIRS = {'generated', 'backups', 'logs', 'cache', 'thumbnails', 'attachments', 'input', 'output', 'diagnostics',
                'profiles', 'test-profiles', 'knowledge', 'memory', 'projects', 'agent-workspaces'}
EXCLUDE_FILES = ['chat.db', 'offline_gpt.sqlite3*', 'offline_gpt_config.json*', '*.dpapi', 'assistant_outbox.json',
                 '*crash.log', '*.log', '*.bak', '*.bak-*', '*.tmp', 'Offline GPT.exe.bak*', 'Offline Studio.exe.bak*',
                 '*.md']  # loose notes in the app folder are the owner's, never part of the app

APP_FILES = {'assistant_system_prompt.md'}  # bundled by the build (spec datas); always shipped

MODELS_README = """Offline Studio downloads models for you: open Settings > Models (or the welcome's "This PC" step) and
it suggests the ones that suit this computer. Each download asks first and is checked against its published checksum.

You can also put model files in these folders yourself; Offline Studio finds them by file name.
Chat\\     chat models (GGUF), e.g. Qwen3.5-9B-Q4_K_M.gguf
Vision\\   image-understanding models with their mmproj file
Image\\    image-generation models
Whisper\\  speech recognition, e.g. ggml-large-v3-turbo-q5_0.bin
Engines\\  extra chat engines downloaded from Settings > Models

More: https://github.com/saket3106/Offline-Studio
"""
START_HERE_TEMPLATE = """Open Application\\Offline Studio.exe. The first start shows "Set up this PC" with the models that suit it.

NVIDIA graphics card? Also unzip OfflineStudio-<version>-nvidia-pack.zip into this same folder, so chat, voice and
images use the card. Without it everything runs on the processor.
"""


# whisper/ ships older copies of the CUDA libraries that already sit in the Application root (the app puts the root
# on PATH when it starts the voice server; verified on GPU), plus demo tools the app never runs.
WHISPER_SKIP = {'cublas64_12.dll', 'cublaslt64_12.dll', 'cudart64_12.dll', 'nvblas64_12.dll', 'whisper-command.exe',
                'whisper-lsp.exe', 'whisper-quantize.exe', 'whisper-stream.exe', 'whisper-talk-llama.exe',
                'whisper-vad-speech-segments.exe', 'llama.dll', 'parakeet.dll', 'sdl2.dll'}
PACK = {name.lower() for name in NVIDIA_PACK}
# sd-cli.exe (images, which need the pack) also imports msvcp140_codecvt_ids.dll, which only the Visual C++ runtime in
# System32 provides; a PC without that runtime would fail to start it. Microsoft allows app-local copies.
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


def files():
    core, pack, trim = [], [], 0
    for path in sorted(APP.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(APP)
        if rel.as_posix().lower() in PACK:
            pack.append((path, rel))
        elif skipped(rel):
            trim += path.stat().st_size if trimmed(rel) else 0
        else:
            core.append((path, rel))
    missing = PACK - {rel.as_posix().lower() for _, rel in pack}
    if missing:
        raise SystemExit('NVIDIA pack files missing from Application: ' + ', '.join(sorted(missing)))
    return core, pack, trim


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    DRY = '--dry-run' in argv
    STAGE = Path(argv[argv.index('--stage') + 1]) if '--stage' in argv else None
    if STAGE is not None:
        args.remove(str(argv[argv.index('--stage') + 1]))
    version = args[0]
    out_dir = Path(args[1]) if len(args) > 1 else ROOT / 'Releases'

    START_HERE = START_HERE_TEMPLATE.replace('<version>', version)
    core, pack, trim = files()
    size = lambda rows: sum(p.stat().st_size for p, _ in rows)
    print(f'core {len(core)} files {size(core)/1e9:.2f} GB · nvidia pack {len(pack)} files {size(pack)/1e9:.2f} GB · '
          f'Qt parts left out {trim/1e6:.0f} MB')
    if DRY:
        return
    if STAGE is not None:
        app = STAGE / TOP / 'Application'
        if app.exists():
            raise SystemExit(f'{app} already exists; choose an empty folder.')
        for path, rel in core:
            (app / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, app / rel)
        for group in ('Chat', 'Vision', 'Image', 'Whisper', 'Engines'):
            (STAGE / TOP / 'Models' / group).mkdir(parents=True, exist_ok=True)
        (STAGE / TOP / 'UserData').mkdir(exist_ok=True)
        print(f'staged core at {app}')
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f'OfflineStudio-{version}-win64.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for path, rel in core:
            z.write(path, f'{TOP}/Application/{rel.as_posix()}')
        z.writestr(f'{TOP}/Application/kokoro/cache/', '')
        z.writestr(f'{TOP}/UserData/', '')  # chats, settings and images go here, never inside Application
        for group in ('Chat', 'Vision', 'Image', 'Whisper', 'Engines'):
            z.writestr(f'{TOP}/Models/{group}/.keep', '')
        z.writestr(f'{TOP}/Models/README.txt', MODELS_README)
        z.writestr(f'{TOP}/START HERE.txt', START_HERE)
    pack_target = out_dir / f'OfflineStudio-{version}-nvidia-pack.zip'
    with zipfile.ZipFile(pack_target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for path, rel in pack:
            z.write(path, f'{TOP}/Application/{rel.as_posix()}')
        for rel, path in PACK_RUNTIME.items():
            if path.is_file():
                z.write(path, f'{TOP}/Application/{rel}')
            else:
                print('WARNING: not in the pack (missing on this PC):', path)
    for t in (target, pack_target):
        if t.stat().st_size >= 2**31:
            print('WARNING: larger than the 2 GiB GitHub release limit:', t.name)
        print(f'{t.stat().st_size/1e9:.2f} GB zip: {t}')


if __name__ == '__main__':
    main(sys.argv[1:])
