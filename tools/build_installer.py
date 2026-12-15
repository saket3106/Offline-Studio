"""Build the Windows installer, OfflineStudio-<version>-Setup-x64.exe, from the same files as the portable zip.

Usage:  python tools/build_installer.py 1.2.0 [out_dir] [--root DIR] [--compression lzma2/max] [--zip]
  out_dir        default OfflineGPT/Releases
  --root DIR     read Application and Models from DIR (default OfflineGPT/, the installed copy); see make_release_zip
  --compression  Inno Setup compression (default lzma2/max)
  --zip          also write the portable OfflineStudio-<version>-win64.zip and its file list,
                 OfflineStudio-<version>-files.json (tools/release_manifest.py), which in-app updates read

Also compiles build/updater.iss into OfflineStudio-<version>-Updater.exe (about 2 MB): the program an in-app update
starts to swap in the changed files once the app has closed (app_update.py); and build/installer-online.iss into
OfflineStudio-<version>-Online-Setup.exe (about 2 MB), which opens at once and downloads, checks and runs the installer.

Stages the files (hard links where possible) with tools/make_release_zip.py --stage into a new short-named folder inside
out_dir (or the temp folder when out_dir's path is long: ISCC cannot read paths over 260 characters), compiles build/installer.iss
with ISCC.exe (Inno Setup 6: ISCC env var, PATH, the per-user or Program Files install), writes <exe>.sha256 next to it,
then removes the staging folder it created. Nothing is uploaded."""
import hashlib, importlib.util, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
ROOT = SOURCE.parent
GIB2 = 2 ** 31  # GitHub release asset limit
MAX_BASE = 100  # longest out_dir that still leaves room for the deepest packaged file (~110 characters)


def release_tool(name='make_release_zip'):
    spec = importlib.util.spec_from_file_location(name, SOURCE / 'tools' / f'{name}.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def find_iscc():
    candidates = [os.environ.get('ISCC'), shutil.which('ISCC'), shutil.which('ISCC.exe')]
    for base in (os.environ.get('LOCALAPPDATA'), os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')):
        if base:
            candidates += [str(Path(base) / 'Programs' / 'Inno Setup 6' / 'ISCC.exe'), str(Path(base) / 'Inno Setup 6' / 'ISCC.exe')]
    for item in candidates:
        if item and Path(item).is_file():
            return Path(item)
    raise SystemExit('ISCC.exe (Inno Setup 6) was not found. Install Inno Setup 6 or set ISCC to its path.')


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main(argv):
    value = lambda flag, default=None: argv[argv.index(flag) + 1] if flag in argv else default
    taken = {argv.index(f) + 1 for f in ('--root', '--compression') if f in argv}
    args = [a for i, a in enumerate(argv) if not a.startswith('--') and i not in taken]
    version = args[0]
    out_dir = Path(args[1]) if len(args) > 1 else ROOT / 'Releases'
    root = value('--root')
    compression = value('--compression', 'lzma2/max')  # 2.3 min for 2.9 GB on the build PC
    iscc = find_iscc()
    tool = release_tool()

    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir if len(str(out_dir.resolve())) <= MAX_BASE else Path(tempfile.gettempdir())
    stage = Path(tempfile.mkdtemp(prefix='osi-', dir=base))
    try:
        extra = ['--root', root] if root else []
        tool.main([version, '--stage', str(stage)] + extra)
        longest = max((len(str(p)) for p in stage.rglob('*')), default=0)
        if longest >= 259:
            raise SystemExit(f'A staged path is {longest} characters; ISCC cannot read paths of 260 or more. Use a shorter out_dir.')
        if '--zip' in argv:
            tool.main([version, str(out_dir)] + extra)
        started = time.monotonic()
        command = [str(iscc), '/Q', f'/DAppVersion={version}', f'/DSourceDir={stage / tool.TOP}', f'/DOutputDir={out_dir}',
                   f'/DCompression={compression}', str(SOURCE / 'build' / 'installer.iss')]
        result = subprocess.run(command, cwd=SOURCE / 'build')
        if result.returncode:
            raise SystemExit(f'ISCC failed with exit code {result.returncode}')
        seconds = time.monotonic() - started
        updater = [str(iscc), '/Q', f'/DAppVersion={version}', f'/DOutputDir={out_dir}', str(SOURCE / 'build' / 'updater.iss')]
        if subprocess.run(updater, cwd=SOURCE / 'build').returncode:
            raise SystemExit('ISCC failed for the updater')
        full = out_dir / f'OfflineStudio-{version}-Setup-x64.exe'
        online = [str(iscc), '/Q', f'/DAppVersion={version}', f'/DOutputDir={out_dir}', f'/DFullHash={sha256(full)}',
                  f'/DFullSize={full.stat().st_size}', str(SOURCE / 'build' / 'installer-online.iss')]
        if subprocess.run(online, cwd=SOURCE / 'build').returncode:
            raise SystemExit('ISCC failed for the online setup')
    finally:
        shutil.rmtree(stage, ignore_errors=True)  # only the staging folder made above
    exe = out_dir / f'OfflineStudio-{version}-Setup-x64.exe'
    digest = sha256(exe)
    (out_dir / (exe.name + '.sha256')).write_text(f'{digest}  {exe.name}\n', encoding='ascii')
    size = exe.stat().st_size
    print(f'{size / 1e9:.2f} GB installer ({compression}, compiled in {seconds / 60:.1f} min): {exe}\nsha256 {digest}')
    if size >= GIB2:
        raise SystemExit('The installer is larger than the 2 GiB GitHub release limit.')
    if '--zip' in argv:
        release_tool('release_manifest').main([str(out_dir / f'OfflineStudio-{version}-win64.zip'), str(out_dir)])


if __name__ == '__main__':
    main(sys.argv[1:])
