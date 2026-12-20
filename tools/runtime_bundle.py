"""The runtime bundle: every released file that the PyInstaller build does not make (2026-12-01, Phase 6).

The chat, speech and image engines, the NVIDIA libraries, the Vulkan engine and the Kokoro voice data are prebuilt
binaries, not built from this repository. The release workflow (.github/workflows/release-windows.yml) builds the app
with PyInstaller, then adds these files from one pinned archive whose size and SHA-256 are recorded in
build/runtime.lock.json, so a release is reproducible and a changed or damaged archive is refused.

  python tools/runtime_bundle.py pack <pyinstaller dist folder> [out_dir]
      (owner, on the build PC) writes OfflineStudio-runtime-<sha12>.zip with the release files (tools/make_release_zip)
      that the dist folder lacks, and updates build/runtime.lock.json. Upload the zip to the GitHub release named in
      the lock (tag runtime-<sha12>) before the workflow can use it.
  python tools/runtime_bundle.py show <tag|file|sha256|bytes>   prints one lock field (for the workflow)
  python tools/runtime_bundle.py install <zip> <root>
      checks the zip against the lock, then extracts it into <root> (which holds Application/ from PyInstaller);
      refuses paths outside <root> and never overwrites a file PyInstaller built.

The lock may also name the portable zip of an earlier release (2026-12-20: the separate bundle was gone from GitHub,
and the engines had not changed since 1.5.0). Then "prefix" is the folder inside that zip and "only" lists the exact
runtime files to take; every one must be there, and nothing else in the zip is used."""
import hashlib, importlib.util, json, sys, zipfile
from pathlib import Path, PurePosixPath

SOURCE = Path(__file__).resolve().parents[1]
LOCK = SOURCE / 'build' / 'runtime.lock.json'
REPO = 'saket3106/Offline-Studio'


def release_tool():
    spec = importlib.util.spec_from_file_location('make_release_zip', SOURCE / 'tools' / 'make_release_zip.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def runtime_rows(dist, rows):
    """Release rows (source, 'Application/..' or 'Models/..') that the PyInstaller output does not contain."""
    dist = Path(dist)
    built = {p.relative_to(dist).as_posix().lower() for p in dist.rglob('*') if p.is_file()}
    keep = []
    for path, name in rows:
        if name.startswith('Application/') and name[len('Application/'):].lower() in built:
            continue
        if name.startswith('Models/Whisper/'):
            continue  # the workflow adds the speech models itself (tools/voice_models.py)
        keep.append((path, name))
    return keep


def pack(dist, out_dir):
    tool = release_tool()
    rows, _ = tool.files()
    keep = runtime_rows(dist, rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    temp = out_dir / 'OfflineStudio-runtime.partial.zip'
    with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for path, name in sorted(keep, key=lambda row: row[1]):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))  # same bytes in, same archive out
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, 'rb') as source, z.open(info, 'w', force_zip64=True) as target:
                for block in iter(lambda: source.read(1 << 20), b''):
                    target.write(block)
    digest = sha256(temp)
    target = out_dir / f'OfflineStudio-runtime-{digest[:12]}.zip'
    temp.replace(target)
    lock = {'tag': f'runtime-{digest[:12]}', 'file': target.name, 'sha256': digest, 'bytes': target.stat().st_size,
            'files': len(keep), 'url': f'https://github.com/{REPO}/releases/download/runtime-{digest[:12]}/{target.name}',
            'note': 'Written by tools/runtime_bundle.py pack. The workflow refuses any other archive.'}
    LOCK.write_text(json.dumps(lock, indent=2) + '\n', encoding='utf-8')
    raw = sum(p.stat().st_size for p, _ in keep)
    print(f'{len(keep)} files, {raw / 1e9:.2f} GB raw, {lock["bytes"] / 1e9:.2f} GB zip: {target}\nsha256 {digest}')


def safe_name(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or ':' in name or not path.parts or path.parts[0] not in ('Application', 'Models'):
        raise SystemExit(f'Refused archive entry: {name!r}')
    return path


VC_REDIST = ('vcomp140', 'vcruntime140', 'msvcp140', 'concrt140')


def ucrt_redistributable(name):
    """Microsoft's C runtime redistributables directly in Application/: the Universal C Runtime (api-ms-win-*.dll
    forwarders, ucrtbase.dll) and the Visual C++ runtime (vcomp140, vcruntime140*, msvcp140*, concrt140). Which ones
    PyInstaller collects depends on the Python build: GitHub's runner Python ships the UCRT files while the build PC's
    does not, so the bundle carries copies too. Any copy works; the build's own is kept (release run 46686666280
    stopped on api-ms-win-core-console-l1-1-0.dll)."""
    path = PurePosixPath(name)
    lower = path.name.lower()
    return (len(path.parts) == 2 and path.parts[0] == 'Application' and lower.endswith('.dll')
            and (lower.startswith('api-ms-win-') or lower == 'ucrtbase.dll' or lower.startswith(VC_REDIST)))


def install(archive, root):
    lock = json.loads(LOCK.read_text(encoding='utf-8'))
    archive, root = Path(archive), Path(root)
    if archive.stat().st_size != lock['bytes'] or sha256(archive) != lock['sha256']:
        raise SystemExit(f'{archive.name} does not match build/runtime.lock.json (size or SHA-256); refusing it.')
    added = kept = 0
    prefix, only = lock.get('prefix', ''), lock.get('only')
    with zipfile.ZipFile(archive) as z:
        rows = [(info, info.filename[len(prefix):]) for info in z.infolist()
                if not info.is_dir() and info.filename.startswith(prefix)]
        if only is not None:
            missing = set(only) - {name for _, name in rows}
            if missing:
                raise SystemExit(f'{archive.name} lacks runtime files: {", ".join(sorted(missing)[:5])}')
            rows = [row for row in rows if row[1] in set(only)]
        for info, name in rows:
            target = root.joinpath(*safe_name(name).parts)
            if target.exists():
                if ucrt_redistributable(name):
                    kept += 1
                    continue
                raise SystemExit(f'{name} is already in the build; the runtime bundle never overwrites it.')
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as source, open(target, 'wb') as out:
                for block in iter(lambda: source.read(1 << 20), b''):
                    out.write(block)
            added += 1
    print(f'added {added} runtime files to {root}' + (f'; kept the build\'s own copy of {kept} Windows C runtime files' if kept else ''))


def main(argv):
    if argv[:1] == ['pack'] and len(argv) >= 2:
        pack(Path(argv[1]), Path(argv[2]) if len(argv) > 2 else SOURCE.parent / 'Releases')
    elif argv[:1] == ['show'] and len(argv) == 2:
        print(json.loads(LOCK.read_text(encoding='utf-8'))[argv[1]])
    elif argv[:1] == ['install'] and len(argv) == 3:
        install(argv[1], argv[2])
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
