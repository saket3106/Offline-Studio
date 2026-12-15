"""The speech models that come with Offline Studio (owner, 2026-12-15: voice works right after installing).

Usage:  python tools/voice_models.py install ROOT    put them in ROOT/Models/Whisper (the release workflow's build root)
        python tools/voice_models.py check ROOT      exit 1 unless all are there with the catalog's hashes

"Hey Studio" wake word: whisper.cpp tiny.en (44 MB). Dictation and Live Voice: whisper.cpp large-v3 turbo (574 MB)
on an NVIDIA card, whisper.cpp small (190 MB) on every other PC. All are OpenAI Whisper weights under the MIT licence, converted by whisper.cpp. Name, size, address and sha256 come
from the app's own catalog (model_library.CATALOG), so the package and the in-app download can never differ. Only the
build downloads anything here. The installer carries all three; the portable zip has no room for turbo under
GitHub's 2 GiB limit, so there the app offers it as a download.
"""
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_library import CATALOG  # noqa: E402

WAKE, SPEECH, SMALL = 'whisper-tiny-en', 'whisper-large-v3-turbo', 'whisper-small'
MODELS = {entry['file']: entry for entry in CATALOG if entry['id'] in (WAKE, SPEECH, SMALL)}
LARGE = {entry['file'] for entry in MODELS.values() if entry['id'] == SPEECH}
README = ('Speech recognition models, converted by whisper.cpp from OpenAI Whisper (MIT licence).\n'
          'ggml-tiny.en-q8_0.bin listens for "Hey Studio"; ggml-large-v3-turbo-q5_0.bin turns speech into text on an\n'
          'NVIDIA graphics card and ggml-small-q5_1.bin on the processor. They run on this PC only.\n')


def digest(path: Path) -> str:
    total = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            total.update(block)
    return total.hexdigest()


def missing(root: Path) -> list:
    """Model names that are absent from root/Models/Whisper or differ from the catalog."""
    folder = Path(root) / 'Models' / 'Whisper'
    return [name for name, entry in MODELS.items()
            if not (folder / name).is_file() or (folder / name).stat().st_size != entry['bytes']
            or digest(folder / name) != entry['sha256']]


def install(root: Path) -> None:
    folder = Path(root) / 'Models' / 'Whisper'
    folder.mkdir(parents=True, exist_ok=True)
    for name in missing(root):
        part = folder / (name + '.part')
        request = urllib.request.Request(MODELS[name]['url'], headers={'User-Agent': 'release-build'})
        with urllib.request.urlopen(request, timeout=120) as response, open(part, 'wb') as out:
            shutil.copyfileobj(response, out, 1 << 20)
        if digest(part) != MODELS[name]['sha256']:
            part.unlink()
            raise SystemExit(f'{name} does not match its pinned sha256')
        part.replace(folder / name)
    print(f'Speech models ready in {folder}')


def main(argv) -> int:
    if len(argv) != 2 or argv[0] not in ('install', 'check'):
        print(__doc__)
        return 2
    if argv[0] == 'install':
        install(Path(argv[1]))
        return 0
    left = missing(Path(argv[1]))
    print('Speech models OK' if not left else 'Speech models missing or changed: ' + ', '.join(left))
    return 1 if left else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
