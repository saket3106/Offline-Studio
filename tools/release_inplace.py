"""Gated in-place release of Offline Studio (exe + ui) into ../Application.

Steps (run with the retained SDK Python, from Source):
  python -B tools/release_inplace.py prepare --prior <release dir name> --name <new release dir name>
  python -B tools/release_inplace.py build   --name <new release dir name>
  python -B tools/release_inplace.py install --name <new release dir name>
  python -B tools/release_inplace.py rollback --name <new release dir name>

prepare: seals SOURCE_MANIFEST.sha256 (changed + new tracked source files) and rebinds the
         unchanged owner-approved native pairs from the prior release (same procedure as
         Documentation/IntelligenceCompletion20261104/prepare_release.py). Trust records of
         earlier releases are never modified.
build:   runs PyInstaller with the reviewed build environment; the spec's own gates write
         PACKAGING_COMPATIBILITY.json and COMPILED_SOURCE_ACCEPTANCE.json.
install: refuses while Offline Studio runs; backs up exe, ui and a SQLite .backup() copy into
         Backups/Updates/, then swaps the verified exe and Source/ui into Application.
         Failed swaps restore artifacts. Prior backups and user data are retained.
rollback: restores the exe and ui saved by install.
"""
import argparse, copy, hashlib, json, os, shutil, sqlite3, subprocess, sys, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'Source'; APP = ROOT / 'Application'; CURRENT = ROOT / 'Recovery' / 'Current'
UPDATE_BACKUPS = ROOT / 'Backups' / 'Updates'


def data_dir():
    """The installed app's data folder: UserData beside Application when present (see default_data_dir)."""
    shared = ROOT / 'UserData'
    return shared if shared.is_dir() else APP


sys.path.insert(0, str(SOURCE))
from in_place_packaging import digest, manifest_inputs  # noqa: E402

NEW_FILES = [
    # F0 bridge contract package (imported by app.py) and its generated frontend tables.
    'contracts/__init__.py', 'contracts/bridge.py', 'contracts/validate.py', 'contracts/jobs.py', 'imaging/__init__.py', 'imaging/brief.py', 'imaging/compose.py', 'imaging/text_layer.py',
    'frontend-source/src/contracts.generated.js', 'frontend-source/src/presence.js', 'frontend-source/src/jobs.js',
    'frontend-source/src/polish.css', 'frontend-source/src/studio.css',
    # Local assistant actions (imported by app.py; bundled as root modules).
    'window_graphics.py', 'resource_manager.py', 'chat_recall.py', 'chat_pictures.py', 'frontend-source/src/chatPicture.jsx', 'frontend-source/src/chatScroll.js',
    'assistant_actions.py', 'assistant_host.py', 'assistant_agent.py', 'pc_control.py',
    # Offline math typesetting (KaTeX, fonts inlined): Vite emits it as its own chunk.
    'ui/assets/katex.css', 'ui/assets/katex.js',
    # Image template previews (rendered locally, inlined): loaded on demand by the Images page.
    'ui/assets/imageThumbs.js',
    # A5: one residency policy for chat, vision and image models (reviewed runtime package module).
    'imaging/residency.py',
    'recordings/__init__.py', 'recordings/transcript.py', 'recordings/decode.py',
    'netwatch/__init__.py', 'netwatch/ledger.py',
    # Settings > This PC: Optimize for this PC, launch self-check and run advisor (imported by app.py; root module).
    'system_optimizer.py',
    # Model downloads, Hugging Face browsing and the opt-in 127.0.0.1 API (imported by app.py; root modules).
    'download_manager.py', 'hub_library.py', 'startup_splash.py', 'local_api.py', 'slide_deck.py', 'spreadsheet_engine.py', 'pdf_forms.py',
    # What a request asks for, read from its grammar before routing (imported by app.py, router.py, document_tools.py; root module).
    'intent_router.py',
    # PDF editor: OCR for scanned pages (models in Models\OCR) and the click-to-edit / place / fill engine (root modules).
    'pdf_ocr.py', 'pdf_editor.py',
    # Updates, memory, projects, learning and document answers (root modules).
    'app_update.py', 'assistant_memory.py', 'memory_service.py', 'communication_profile.py', 'project_space.py', 'learning.py', 'evidence_engine.py', 'evidence_state.py', 'passage_ranker.py',
    'document_check.py', 'document_followup.py', 'quick_facts.py', 'idle_work.py', 'task_run.py',
    # Studio Live: turn taking, tasks, seeing and using the app in front, web search by mouse (root modules).
    'live_controller.py', 'live_screen.py', 'dictation_live.py', 'live_tasks.py', 'live_web.py', 'voice_turns.py', 'voice_commands_hi.py', 'desktop_awareness.py', 'desktop_control.py', 'desktop_vision.py',
]


def tracked_sources():
    out = subprocess.run(['git', 'ls-files'], cwd=SOURCE, capture_output=True, text=True, check=True).stdout.splitlines()
    return {p for p in out if p.endswith(('.py', '.jsx', '.js', '.css', '.json', '.md')) and not p.startswith(('backups/', 'logs/', 'generated/', 'thumbnails/'))}


def stale_ui(source=None):
    """Frontend sources newer than the built ui/ (2026-11-29: three releases shipped an old interface
    because `vite build` was never run). Returns their names, newest first."""
    source = Path(source or SOURCE); built = [p.stat().st_mtime for p in (source / 'ui').rglob('*') if p.is_file()]
    newest = max(built) if built else 0
    src = [p for p in (source / 'frontend-source' / 'src').rglob('*') if p.is_file()
           and not p.name.endswith(('.test.js', '.vitest.jsx', '.vitest.js')) and 'fixtures' not in p.parts]
    return [p.name for p in sorted(src, key=lambda p: -p.stat().st_mtime) if p.stat().st_mtime > newest]


def retire_missing_authorities(proof, bound_by, name):
    """Review receipts deleted from disk (2026-12-12 folder cleanup) cannot be read again. Owner decision
    2026-12-13: the prior release's proof, verified when that release was built and listing each one's
    sha256, stands in for them. They move to retiredAuthorities with their hashes; the native files
    themselves are still checked by hash and signature. Returns the retired entries."""
    bound = Path(bound_by)
    assert bound.is_file() and any(Path(a['path']) == bound for a in proof['authorityReceipts']), 'The prior proof must stay a live authority'
    gone = [a for a in proof['authorityReceipts'] if not Path(a['path']).is_file()]
    proof['authorityReceipts'] = [a for a in proof['authorityReceipts'] if Path(a['path']).is_file()]
    proof.setdefault('retiredAuthorities', []).extend(dict(a, retiredAt=name, boundBy=str(bound)) for a in gone)
    return gone


def prepare(prior_name, name):
    stale = stale_ui()
    assert not stale, 'Run `npx vite build` in frontend-source first; newer than ui/: ' + ', '.join(stale[:5])
    from in_place_packaging import native_pin_inputs, controlled_build_environment, verify_native_signatures
    prior = CURRENT / prior_name; release = CURRENT / name
    manifest = SOURCE / 'SOURCE_MANIFEST.sha256'; old = {}
    for line in manifest.read_text(encoding='utf-8').splitlines():
        if line and not line.startswith('#'):
            checksum, entry = line.split('  ', 1); old[entry] = checksum
    tracked = tracked_sources()
    # Root-level .py entries become hidden imports of the exe, so only already-sealed
    # root modules are kept; new entries are limited to UI styles and unit tests.
    # The whole built ui/ folder ships (the spec collects it and install checks every file), so every file Vite
    # emitted is sealed: template previews (C4 WebP), and the lazy chunks of Mermaid diagrams and Shiki grammars.
    built_ui = {p.relative_to(SOURCE).as_posix() for p in (SOURCE / 'ui').rglob('*') if p.is_file()}
    names = set(old) | {n for n in NEW_FILES if (SOURCE / n).is_file()} | built_ui | {n for n in tracked if n.startswith('tests/test_') and (SOURCE / n).is_file()}
    names = {n for n in names if (SOURCE / n).is_file()}
    new = {n: digest(SOURCE / n) for n in sorted(names)}
    for n in [n for n in new if '/' not in n and n.endswith('.py')]:
        compile((SOURCE / n).read_text(encoding='utf-8-sig'), n, 'exec')
    release.mkdir(exist_ok=False)
    (release / 'SOURCE_MANIFEST-before.sha256').write_bytes(manifest.read_bytes())
    manifest.write_text(''.join(c + '  ' + n + '\n' for n, c in new.items()), encoding='utf-8'); manifest_inputs(SOURCE)
    changes = {n: {'previous': old.get(n), 'current': c} for n, c in new.items() if old.get(n) != c}
    (release / 'SOURCE_SEAL.json').write_text(json.dumps({'status': 'PASS', 'manifestSha256': digest(manifest), 'entries': len(new), 'changes': changes}, indent=2), encoding='utf-8')

    def write(fname, value):
        path = release / fname; assert not path.exists(); path.write_text(json.dumps(value, indent=2), encoding='utf-8'); return path

    def authority(path): return {'path': str(path), 'sha256': digest(path)}
    approved_path = prior / 'PACKAGING_COMPATIBILITY.json'; approved = json.loads(approved_path.read_text())
    compiled = json.loads((prior / 'COMPILED_SOURCE_ACCEPTANCE.json').read_text()); current = digest(APP / 'Offline Studio.exe')
    assert current == compiled['exeSha256'], 'Installed exe does not match the prior release receipt'
    old_proof_path = Path(approved['nativeInputPins']['receipt']); assert digest(old_proof_path) == approved['nativeInputPins']['sha256']
    proof = copy.deepcopy(json.loads(old_proof_path.read_text())); proof['installedExeSha256'] = current
    proof['scope'] = f'Unchanged owner-approved native pairs reused for owner-requested in-place release {name}; no new signer, bytes, origins or independent authority.'
    proof['authorityReceipts'].extend([authority(old_proof_path), authority(prior / 'BUILD_ENVIRONMENT.json')])
    retired = retire_missing_authorities(proof, old_proof_path, name)
    # The gate admits at most 64 authorities and every in-place release appends two. Older in-place
    # chain receipts stay hash-bound through the prior proof (listed here), which lists its own
    # predecessors, so only the oldest chain pairs are dropped; independent originals are always kept.
    def chain(a): p = Path(a['path']); return p.parent.parent == CURRENT and p.name in ('NATIVE_PIN_REVIEW.json', 'BUILD_ENVIRONMENT.json')
    while len(proof['authorityReceipts']) > 64:
        proof['authorityReceipts'].remove(next(a for a in proof['authorityReceipts'] if chain(a)))
    pin = write('NATIVE_PIN_REVIEW.json', proof)
    relocation = copy.deepcopy(json.loads((prior / 'EXACT_ORIGINAL_RELOCATION.json').read_text()))
    relocation.update(installedExeSha256=current, historicalProofSha256=approved['nativeInputPins']['sha256'], continuingReleaseAuthorization=f'Owner-requested in-place release {name}; identical mapping, historical receipts retained.')
    relocated = write('EXACT_ORIGINAL_RELOCATION.json', relocation)
    compiled.update(nativeInputPinReceipt=str(pin), nativeInputPinSha256=digest(pin), originalInputRelocationReceipt=str(relocated), originalInputRelocationSha256=digest(relocated),
                    historicalBuildEnvironmentReceipt=str(prior / 'BUILD_ENVIRONMENT.json'), historicalBuildEnvironmentSha256=digest(prior / 'BUILD_ENVIRONMENT.json'))
    binding = write('COMPILED_BASELINE.json', compiled); pairs = native_pin_inputs(approved, APP, compiled); signatures = verify_native_signatures(pairs)
    old_env = json.loads((prior / 'BUILD_ENVIRONMENT.json').read_text())
    _, policy = controlled_build_environment(approved, APP, old_env['interpreter'], old_env['basePrefix'], old_env['systemRoot'], os.environ, compiled)
    write('BUILD_ENVIRONMENT.json', dict(priorCompatibilityReceipt=str(approved_path), priorCompatibilitySha256=digest(approved_path), priorCompiledReceipt=str(binding),
                                          priorCompiledSha256=digest(binding), interpreter=old_env['interpreter'], basePrefix=old_env['basePrefix'], systemRoot=old_env['systemRoot'], environment=policy))
    print(json.dumps({'status': 'PASS', 'installedExeSha256': current, 'nativePairs': len(pairs), 'validSignatures': len(signatures), 'manifestEntries': len(new), 'retiredAuthorities': len(retired), 'changedEntries': sorted(changes)}, indent=2))


def build(name):
    from in_place_packaging import verify_build_environment
    release = CURRENT / name; manifest_inputs(SOURCE)
    record = json.loads((release / 'BUILD_ENVIRONMENT.json').read_text())
    env = dict(os.environ, PATH=record['environment']['path'], OFFLINEGPT_APPROVED_INPLACE_BUILD='20261104-owner-approved', OFFLINEGPT_RELEASE_ROOT=str(release),
               OFFLINEGPT_COMPATIBILITY_RECEIPT=str(release / 'PACKAGING_COMPATIBILITY.json'), OFFLINEGPT_BUILD_ENV_RECEIPT=str(release / 'BUILD_ENVIRONMENT.json'))
    original = os.environ.copy()
    try: os.environ.clear(); os.environ.update(env); verify_build_environment(release / 'BUILD_ENVIRONMENT.json', APP)
    finally: os.environ.clear(); os.environ.update(original)
    assert not (release / 'BUILD_INVOCATION.json').exists(), 'One build per release root'
    command = [record['interpreter'], '-I', '-B', '-X', 'utf8', '-m', 'PyInstaller', '--noconfirm', '--workpath', str(release), '--distpath', str(release), str(SOURCE / 'Offline GPT.inplace.spec')]
    report = {'command': command, 'sourceManifestSha256': digest(SOURCE / 'SOURCE_MANIFEST.sha256'), 'previousExeSha256': digest(APP / 'Offline Studio.exe'), 'started': time.time(), 'output': str(release / 'Offline GPT.inplace' / 'Offline Studio.exe')}
    (release / 'BUILD_INVOCATION.json').write_text(json.dumps(report, indent=2))
    with (release / 'pyinstaller-build.txt').open('wb') as log: result = subprocess.run(command, cwd=SOURCE, env=env, stdout=log, stderr=subprocess.STDOUT)
    report.update(exitCode=result.returncode, finished=time.time())
    if Path(report['output']).is_file(): report['candidateExeSha256'] = digest(report['output'])
    (release / 'BUILD_RESULT.json').write_text(json.dumps(report, indent=2)); print(json.dumps(report, indent=2)); raise SystemExit(result.returncode)


def running():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Offline Studio.exe', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    return 'Offline Studio.exe' in out


def artifact_hashes(directory):
    """Verify a physical artifact tree before copying or swapping."""
    result = {}
    for path in directory.rglob('*'):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f'Redirected artifact: {path}')
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = digest(path)
    return result


def swap_artifacts(installed, staged, retained, expected_exe, expected_ui):
    """Install the UI first, then atomically replace the closed executable."""
    exe_name = 'Offline Studio.exe'
    live_exe, live_ui = installed / exe_name, installed / 'ui'
    old_exe, old_ui = retained / exe_name, retained / 'ui'
    assert not old_exe.exists() and not old_ui.exists(), 'Rollback paths already exist'
    shutil.copy2(live_exe, old_exe)
    ui_moved = ui_installed = exe_installed = False
    try:
        os.replace(live_ui, old_ui)
        ui_moved = True
        os.replace(staged / 'ui', live_ui)
        ui_installed = True
        os.replace(staged / exe_name, live_exe)
        exe_installed = True
        if digest(live_exe) != expected_exe or artifact_hashes(live_ui) != expected_ui:
            raise ValueError('Installed artifacts do not match verified inputs')
    except BaseException:
        if exe_installed:
            os.replace(old_exe, live_exe)
        if ui_installed:
            os.replace(live_ui, staged / 'ui')
        if ui_moved:
            os.replace(old_ui, live_ui)
        raise


def install(name):
    release = CURRENT / name
    exe_name = 'Offline Studio.exe'
    live_exe = APP / exe_name
    built = release / 'Offline GPT.inplace' / exe_name
    build_path = release / 'BUILD_RESULT.json'
    build = json.loads(build_path.read_text())
    compiled_path = release / 'COMPILED_SOURCE_ACCEPTANCE.json'
    compatibility_path = release / 'PACKAGING_COMPATIBILITY.json'
    verified_manifest = build['sourceManifestSha256']
    revalidation_path = release / 'ARTIFACT_REVALIDATION.json'
    if revalidation_path.is_file():
        review = json.loads(revalidation_path.read_text())
        compiled_path = release / 'COMPILED_SOURCE_ACCEPTANCE_FINAL.json'
        compatibility_path = release / 'PACKAGING_COMPATIBILITY_FINAL.json'
        assert review['status'] == 'PASS' and review['compiledInputsUnchanged'] is True
        assert review['buildReceiptSha256'] == digest(build_path)
        assert review['exeSha256'] == build['candidateExeSha256']
        assert review['compiledSha256'] == digest(compiled_path)
        assert review['compatibilitySha256'] == digest(compatibility_path)
        verified_manifest = review['sourceManifestSha256']
    accepted = json.loads(compiled_path.read_text())
    compatibility = json.loads(compatibility_path.read_text())
    approved = manifest_inputs(SOURCE)
    manifest_hash = digest(SOURCE / 'SOURCE_MANIFEST.sha256')
    assert compatibility['status'] == 'PASS' and build['exitCode'] == 0
    assert manifest_hash == verified_manifest == compatibility['sourceManifestSha256']
    assert digest(built) == build['candidateExeSha256'] == accepted['exeSha256']
    assert digest(live_exe) == build['previousExeSha256'], 'Installed executable changed since build'
    if running():
        raise SystemExit('Offline Studio is running; close it first.')
    for path in (APP, APP / 'ui', SOURCE / 'ui', release, live_exe):
        if path.is_symlink() or path.is_junction() or path.resolve() != path:
            raise ValueError(f'Redirected installation path: {path}')
    expected_ui = artifact_hashes(SOURCE / 'ui')
    assert expected_ui and all(approved.get('ui/' + p) == h for p, h in expected_ui.items())
    before_ui = artifact_hashes(APP / 'ui')
    stage = release / 'install-staging'
    retained = release / 'installed-before-swap'
    tag = f'pre-{name}'
    backups = UPDATE_BACKUPS
    backups.mkdir(parents=True, exist_ok=True)
    backup_exe = backups / f'Offline Studio.exe.bak-{tag}'
    backup_ui = backups / f'ui-{tag}.zip'
    backup_db = backups / f'offline_gpt-{tag}.sqlite3'
    assert not any(p.exists() for p in (backup_exe, backup_ui, backup_db)), 'Backup tag already exists'
    shutil.copy2(live_exe, backup_exe)
    assert digest(backup_exe) == build['previousExeSha256']
    with zipfile.ZipFile(backup_ui, 'x', zipfile.ZIP_DEFLATED) as archive:
        for path in before_ui:
            archive.write(APP / 'ui' / path, path)
    with zipfile.ZipFile(backup_ui) as archive:
        assert {p: hashlib.sha256(archive.read(p)).hexdigest() for p in archive.namelist()} == before_ui
    with sqlite3.connect((data_dir() / 'offline_gpt.sqlite3').as_uri() + '?mode=ro', uri=True) as source:
        with sqlite3.connect(backup_db) as target:
            source.backup(target)
            check = target.execute('PRAGMA quick_check').fetchone()[0]
            chats = target.execute('SELECT count(*) FROM chats').fetchone()[0]
    assert check == 'ok', 'Database backup failed integrity check'

    stage.mkdir()
    retained.mkdir()
    shutil.copytree(SOURCE / 'ui', stage / 'ui')
    shutil.copy2(built, stage / exe_name)
    assert digest(stage / exe_name) == accepted['exeSha256'] and artifact_hashes(stage / 'ui') == expected_ui
    if running() or digest(live_exe) != build['previousExeSha256'] or artifact_hashes(APP / 'ui') != before_ui:
        raise RuntimeError('Application changed during preparation')
    swap_artifacts(APP, stage, retained, accepted['exeSha256'], expected_ui)
    result = {
        'installedExeSha256': digest(live_exe),
        'expected': accepted['exeSha256'],
        'uiMismatches': [],
        'backupTag': tag,
        'chatsInBackup': chats,
        'dbBackupCheck': check,
    }
    (release / 'INSTALL_RESULT.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


def rollback(name):
    if running(): raise SystemExit('Offline Studio is running; close it first.')
    tag = f'pre-{name}'
    backups = next((d for d in (UPDATE_BACKUPS, ROOT / 'Backups' / 'Application-backups', APP / 'backups')
                    if (d / f'Offline Studio.exe.bak-{tag}').is_file()), UPDATE_BACKUPS)
    saved_exe, saved_ui = backups / f'Offline Studio.exe.bak-{tag}', backups / f'ui-{tag}.zip'
    # Prepare and check the whole previous version first, then swap it in like an install: an interrupted or damaged
    # rollback never leaves half of each version, and files only the newer interface had do not stay behind.
    receipt = CURRENT / name / 'BUILD_RESULT.json'
    expected = json.loads(receipt.read_text())['previousExeSha256'] if receipt.is_file() else digest(saved_exe)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    stage, retained = APP.parent / f'rollback-{stamp}-staging', APP.parent / f'rollback-{stamp}-replaced'
    stage.mkdir(); retained.mkdir()
    shutil.copy2(saved_exe, stage / 'Offline Studio.exe')
    if digest(stage / 'Offline Studio.exe') != expected:
        raise SystemExit('The saved program file is damaged; nothing was changed.')
    with zipfile.ZipFile(saved_ui) as z:
        if z.testzip():
            raise SystemExit('The saved interface files are damaged; nothing was changed.')
        z.extractall(stage / 'ui')
    swap_artifacts(APP, stage, retained, expected, artifact_hashes(stage / 'ui'))
    stage.rmdir()
    print('Restored', digest(APP / 'Offline Studio.exe'), '- the replaced version is in', retained)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('step', choices=['prepare', 'build', 'install', 'rollback'])
    parser.add_argument('--prior'); parser.add_argument('--name', required=True); a = parser.parse_args()
    {'prepare': lambda: prepare(a.prior, a.name), 'build': lambda: build(a.name), 'install': lambda: install(a.name), 'rollback': lambda: rollback(a.name)}[a.step]()
