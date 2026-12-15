"""Optimize for this PC, the launch self-check and the run advisor (DECISIONS 2026-12-13).

Everything stays on this computer. It reads the hardware through Windows and nvidia-smi, times a few seconds of
hashing and disk reads, reads UserData/diagnostics, and changes only settings keys that already exist. It never
downloads or runs an installer. Anything outside the app (the NVIDIA driver, the Visual C++ runtime) gets a link to
the official page instead.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GIB = 1024 ** 3
MIB = 1024 ** 2
STATE_NAME = 'optimizer.json'
NVIDIA_DRIVER_PAGE = 'https://www.nvidia.com/en-us/drivers/'
VC_REDIST_PAGE = 'https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist'
# The bundled CUDA 12.4 libraries (cudart64_12, nvrtc-builtins64_124) need driver 551.61 or later on Windows.
MIN_NVIDIA_DRIVER = (551, 61)
VC_RUNTIME = ('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll')
LOG_TRIM_BYTES = 5 * MIB
LOGS_WARN_BYTES = 100 * MIB
# Keys "Optimize for this PC" may set. chat_gpu_layers follows chat_gpu (load_config pairs them).
OPTIMIZED_KEYS = ('chat_gpu', 'chat_gpu_layers', 'chat_context', 'hardware_profile', 'voice_backend', 'voice_threads',
                  'flux_backend', 'flux_threads', 'flux_memory', 'flux_quality_preset', 'flux_steps', 'flux_width',
                  'flux_height', 'model_warm_start', 'model_keepalive_seconds', 'model_lifecycle_mode')
LABELS = {
    'chat_gpu': 'Chat runs on', 'chat_context': 'Chat memory', 'hardware_profile': 'Assistant resources',
    'voice_backend': 'Speech recognition', 'voice_threads': 'Speech processor threads', 'flux_backend': 'Images made on',
    'flux_threads': 'Image processor threads', 'flux_memory': 'Image memory use', 'flux_quality_preset': 'Image steps',
    'flux_size': 'Image size', 'model_warm_start': 'Load chat model at start', 'model_keepalive_seconds': 'Unload after idle',
    'model_lifecycle_mode': 'Memory mode',
}
VALUE_WORDS = {
    'chat_gpu': {'auto': 'Graphics card', 'cpu': 'Processor'},
    'voice_backend': {'auto': 'Graphics card when free', 'cpu': 'Processor', 'cuda': 'Graphics card'},
    'flux_backend': {'auto': 'Graphics card', 'cpu': 'Processor', 'cuda0': 'Graphics card', 'vulkan0': 'Graphics card (Vulkan)'},
    'hardware_profile': {'eco': 'Eco', 'balanced': 'Balanced', 'performance': 'Performance', 'custom': 'Custom'},
    'flux_memory': {'low': 'Memory safe', 'balanced': 'Balanced', 'performance': 'Fast'},
    'model_warm_start': {'on': 'On', 'off': 'Off'},
    'model_lifecycle_mode': {'low_ram': 'Low RAM', 'balanced': 'Balanced', 'fast': 'Fast'},
}
# Keys missing from DEFAULT_CONFIG: what the engines use when a profile never saved them.
EFFECTIVE_DEFAULTS = {'hardware_profile': 'balanced', 'voice_backend': 'auto'}
SECTION_DATA = 'Data'
SECTION_MODELS = 'Model Manager'
SECTION_DIAGNOSTICS = 'Backup & Diagnostics'


# ---------- hardware ----------------------------------------------------------------------------------------------

def nvidia_info(run=subprocess.run, which=shutil.which):
    """Name, driver version and video memory of the first NVIDIA card from nvidia-smi, or None."""
    exe = which('nvidia-smi')
    if not exe:
        return None
    try:
        out = run([exe, '--query-gpu=name,driver_version,memory.total,memory.used', '--format=csv,noheader,nounits'],
                  capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    rows = [[x.strip() for x in r.split(',')] for r in (out or '').splitlines() if r.count(',') >= 3]
    if not rows:
        return None
    name, driver, total, used = rows[0][:4]
    try:
        return {'name': name, 'driver': driver, 'totalMb': int(float(total)), 'usedMb': int(float(used))}
    except ValueError:
        return {'name': name, 'driver': driver, 'totalMb': None, 'usedMb': None}


def version_tuple(text):
    return tuple(int(p) for p in re.findall(r'\d+', str(text or ''))[:2])


def driver_ok(driver):
    found = version_tuple(driver)
    return bool(found) and found >= MIN_NVIDIA_DRIVER


THREAD_PRIORITY_LOWEST = -2


def _background_thread():
    """Lowest priority for the calling thread (Windows), so the window and the page keep the processor while it works.

    The processor timing runs on every logical processor; at normal priority it left the page no time, so a small
    re-render in Settings > This PC took 108-158 ms (diagnostics run 2026-12-14). The timing only fills idle time now.
    """
    kernel32 = _kernel32()
    return bool(kernel32 and kernel32.SetThreadPriority(kernel32.GetCurrentThread(), THREAD_PRIORITY_LOWEST))


@functools.lru_cache(maxsize=1)
def _kernel32():
    """A private kernel32 with typed thread calls (a HANDLE is 64-bit; ctypes' default int would cut it), or None."""
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.GetCurrentThread.restype = ctypes.c_void_p
        kernel32.GetCurrentThread.argtypes = ()
        kernel32.SetThreadPriority.argtypes = (ctypes.c_void_p, ctypes.c_int)
        kernel32.SetThreadPriority.restype = ctypes.c_int
        kernel32.GetThreadPriority.argtypes = (ctypes.c_void_p,)
        kernel32.GetThreadPriority.restype = ctypes.c_int
        return kernel32
    except (OSError, AttributeError):
        return None


def _hash_rate(seconds, threads, block):
    """MB/s of SHA-256 over `block` on `threads` threads (hashlib releases the GIL for large buffers)."""
    stop = time.perf_counter() + seconds

    def work(_):
        _background_thread()
        n = 0
        while time.perf_counter() < stop:
            hashlib.sha256(block).digest()
            n += 1
        return n

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=threads) as pool:
        total = sum(pool.map(work, range(threads)))
    return total * len(block) / MIB / max(1e-6, time.perf_counter() - start)


def cpu_speed(cores, threads, seconds=0.6, rate=_hash_rate, cancel=None):
    """Single-thread speed, the best total speed and the fewest threads within 5% of it."""
    block = os.urandom(MIB)
    single = rate(seconds, 1, block)
    counts = sorted({c for c in (max(1, cores // 2), cores, threads) if c and c > 1})
    results = {1: single}
    for count in counts:
        if cancel is not None and cancel.is_set():
            break
        results[count] = rate(seconds, count, block)
    top = max(results.values())
    best = min(c for c, v in results.items() if v >= top * 0.95)
    return {'singleMBs': round(single), 'multiMBs': round(top), 'bestThreads': best}


def disk_speed(folder, read_candidates=(), write_mb=128, read_mb=512, cancel=None):
    """Sequential write (with fsync) in `folder` and a read of the largest model file: about how fast models load."""
    folder = Path(folder)
    result = {'writeMBs': None, 'readMBs': None, 'readSource': None}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / '.optimizer-speed.tmp'
        chunk = os.urandom(4 * MIB)
        try:
            start = time.perf_counter()
            with open(probe, 'wb') as out:
                for _ in range(max(1, write_mb // 4)):
                    if cancel is not None and cancel.is_set():
                        break
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            written = probe.stat().st_size
            result['writeMBs'] = round(written / MIB / max(1e-6, time.perf_counter() - start))
        finally:
            try:
                probe.unlink()
            except OSError:
                pass
    except OSError:
        pass
    files = []
    for candidate in read_candidates:
        try:
            path = Path(candidate)
            if path.is_file():
                files.append((path.stat().st_size, path))
        except OSError:
            continue
    if files:
        _, biggest = max(files)
        try:
            limit, done = read_mb * MIB, 0
            start = time.perf_counter()
            with open(biggest, 'rb', buffering=0) as stream:
                while done < limit:
                    if cancel is not None and cancel.is_set():
                        break
                    data = stream.read(8 * MIB)
                    if not data:
                        break
                    done += len(data)
            if done:
                result['readMBs'] = round(done / MIB / max(1e-6, time.perf_counter() - start))
                result['readSource'] = 'model'
        except OSError:
            pass
    return result


def build_profile(hw, nvidia=None, cpu=None, disk=None):
    """One plain record of this PC from model_library.detect_hardware plus nvidia-smi and the timings."""
    hw = hw or {}
    cpu_hw = hw.get('cpu') or {}
    ram = hw.get('ram') or {}
    gpus = hw.get('gpus') or []
    nvidia_gpu = next((g for g in gpus if g.get('vendor') == 'NVIDIA'), None)
    gpu = None
    if nvidia_gpu or nvidia:
        vram_mb = (nvidia or {}).get('totalMb') or round((nvidia_gpu or {}).get('vramBytes', 0) / MIB)
        used = (nvidia or {}).get('usedMb')
        gpu = {'name': (nvidia or {}).get('name') or (nvidia_gpu or {}).get('name') or 'NVIDIA graphics card',
               'vramMb': vram_mb, 'freeMb': vram_mb - used if used is not None and vram_mb else None,
               'driver': (nvidia or {}).get('driver') or '', 'cudaDriver': bool(hw.get('cudaDriver')),
               'nvidiaPack': bool(hw.get('nvidiaPack', True))}
        gpu['driverOk'] = driver_ok(gpu['driver']) if gpu['driver'] else bool(hw.get('cudaDriver'))
        gpu['cuda'] = gpu['cudaDriver'] and gpu['nvidiaPack'] and gpu['driverOk'] and vram_mb >= 2048
    else:
        other = next((g for g in gpus if not g.get('integrated')), None)
        if other:
            gpu = {'name': other.get('name', ''), 'vramMb': round(other.get('vramBytes', 0) / MIB), 'freeMb': None,
                   'driver': '', 'cudaDriver': False, 'nvidiaPack': True, 'driverOk': True, 'cuda': False,
                   'vendor': other.get('vendor')}
    disk_free = (hw.get('disk') or {}).get('free')
    return {
        'cpu': {'name': cpu_hw.get('name') or 'Processor', 'cores': cpu_hw.get('cores') or 2,
                'threads': cpu_hw.get('threads') or os.cpu_count() or 2, 'avx2': cpu_hw.get('avx2', True), **(cpu or {})},
        'ram': {'totalGb': round((ram.get('total') or 0) / GIB, 1), 'availableGb': round((ram.get('available') or 0) / GIB, 1)},
        'gpu': gpu,
        'disk': {'freeGb': round(disk_free / GIB, 1) if disk_free else None, **(disk or {})},
    }


def fingerprint(profile):
    """Changes when the processor, memory size, graphics card, its driver or the app's NVIDIA files change."""
    cpu, gpu = profile.get('cpu') or {}, profile.get('gpu') or {}
    key = [cpu.get('name'), cpu.get('threads'), round((profile.get('ram') or {}).get('totalGb') or 0),
           gpu.get('name'), gpu.get('vramMb'), gpu.get('driver'), gpu.get('nvidiaPack'), gpu.get('cudaDriver')]
    return hashlib.sha1(json.dumps(key).encode('utf-8')).hexdigest()[:16]


# ---------- recommendation ----------------------------------------------------------------------------------------

def effective(cfg):
    """The settings as the engines read them (hardware_profile falls back to model_lifecycle_mode, then balanced)."""
    cfg = dict(cfg or {})
    if 'hardware_profile' not in cfg:
        mode = str(cfg.get('model_lifecycle_mode', 'balanced')).lower()
        cfg['hardware_profile'] = mode if mode in ('eco', 'balanced', 'performance') else 'balanced'
    for key, value in EFFECTIVE_DEFAULTS.items():
        cfg.setdefault(key, value)
    return cfg


def recommend(profile, cfg):
    """The settings this PC runs best with, and one plain reason for each."""
    cpu = profile.get('cpu') or {}
    ram_gb = (profile.get('ram') or {}).get('totalGb') or 0
    gpu = profile.get('gpu') or {}
    cuda = bool(gpu.get('cuda'))
    vram_gb = (gpu.get('vramMb') or 0) / 1024 if cuda else 0
    cores = cpu.get('cores') or 2
    best = cpu.get('bestThreads') or cores
    gpu_name = gpu.get('name') or 'your graphics card'
    out, why = {}, {}
    if cuda:
        out['chat_gpu'], out['chat_gpu_layers'] = 'auto', -1
        why['chat_gpu'] = f'{gpu_name} has {vram_gb:.0f} GB of video memory'
        out['chat_context'] = 16384 if vram_gb >= 7.5 else 8192 if vram_gb >= 5.5 else 4096
        why['chat_context'] = 'the longest window that fits beside the model on the graphics card'
    else:
        out['chat_gpu'], out['chat_gpu_layers'] = 'cpu', 0
        why['chat_gpu'] = ('the NVIDIA driver is too old for the bundled engine' if gpu.get('cudaDriver') and not gpu.get('driverOk')
                           else 'some NVIDIA files are missing from the app folder' if gpu and not gpu.get('nvidiaPack', True)
                           else 'no NVIDIA graphics card with 2 GB or more was found')
        out['chat_context'] = 8192 if ram_gb >= 24 else 4096 if ram_gb >= 12 else 2048
        why['chat_context'] = f'long windows are slow on the processor; {ram_gb:.0f} GB of memory'
    if str(cfg.get('hardware_profile', '')).lower() != 'custom':
        # Performance keeps the full window without the free-RAM tiers: safe when the graphics card holds the cache,
        # or with plenty of memory on the processor.
        roomy = cores >= 6 and (cuda and ram_gb >= 15 or ram_gb >= 24)
        out['hardware_profile'] = 'eco' if ram_gb < 8 else 'performance' if roomy else 'balanced'
        why['hardware_profile'] = f'{cores} cores and {ram_gb:.0f} GB of memory'
    out['voice_backend'] = 'auto' if cuda and vram_gb >= 4 else 'cpu'
    why['voice_backend'] = 'fast on the graphics card, on the processor while it is busy' if out['voice_backend'] == 'auto' else 'no suitable graphics card'
    out['voice_threads'] = max(4, min(12, best))
    why['voice_threads'] = f'the measured sweet spot of this processor ({best} threads)'
    image_gpu = cuda and vram_gb >= 5.5
    out['flux_backend'] = 'auto' if image_gpu else 'cpu'
    why['flux_backend'] = 'image generation needs about 6 GB of video memory' if not image_gpu else f'{gpu_name} can make images'
    out['flux_threads'] = max(2, min(16, best))
    why['flux_threads'] = why['voice_threads']
    out['flux_memory'] = 'performance' if vram_gb >= 12 and ram_gb >= 24 else 'balanced' if vram_gb >= 10 and ram_gb >= 16 else 'low'
    why['flux_memory'] = 'keeps image models on the graphics card' if out['flux_memory'] != 'low' else 'safe for 8 GB cards and 16 GB of memory'
    out['flux_quality_preset'] = 'balanced' if image_gpu else 'fast'
    out['flux_steps'] = 20 if image_gpu else 14
    why['flux_quality_preset'] = 'full quality on the graphics card' if image_gpu else 'fewer steps on the processor'
    out['flux_width'], out['flux_height'] = (1280, 720) if vram_gb >= 12 else (1024, 576) if image_gpu else (768, 432)
    why['flux_size'] = 'the largest size that renders without running out of video memory' if image_gpu else 'smaller images on the processor'
    read = (profile.get('disk') or {}).get('readMBs')
    slow_disk = read is not None and read < 250
    out['model_warm_start'] = 'on' if ram_gb >= 12 else 'off'
    why['model_warm_start'] = 'enough memory to have chat ready at start' if out['model_warm_start'] == 'on' else 'saves memory on this PC'
    keep = cfg.get('model_keepalive_seconds', 90)
    if keep != 0:  # 0 = never unload, the owner's own choice
        out['model_keepalive_seconds'] = 300 if slow_disk and ram_gb >= 12 else 90
        why['model_keepalive_seconds'] = (f'the model disk reads {read} MB/s, so reloading is slow' if out['model_keepalive_seconds'] == 300
                                          else 'frees memory soon after you stop')
    if ram_gb < 8:
        out['model_lifecycle_mode'] = 'low_ram'
        why['model_lifecycle_mode'] = f'only {ram_gb:.0f} GB of memory'
    return out, why


def _word(key, value):
    if key == 'chat_context':
        return f'{int(value):,} tokens'
    if key == 'model_keepalive_seconds':
        value = int(value)
        return 'Never' if value == 0 else f'{value // 60} min' if value % 60 == 0 and value >= 60 else f'{value} s'
    if key == 'flux_size':
        return value
    return VALUE_WORDS.get(key, {}).get(str(value), str(value))


def describe_changes(before, after, why):
    """Plain before/after rows for the summary. Width and height read as one size; steps follow the preset."""
    rows = []
    skip = {'chat_gpu_layers', 'flux_width', 'flux_height', 'flux_steps'}
    for key in OPTIMIZED_KEYS:
        if key in skip or key not in after:
            continue
        if before.get(key) == after[key] and not (key == 'flux_quality_preset' and before.get('flux_steps') != after.get('flux_steps')):
            continue
        old, new = before.get(key), after[key]
        if key == 'flux_quality_preset':
            old_text = f"{old or 'balanced'} · {before.get('flux_steps', 20)} steps".capitalize()
            new_text = f'{new} · {after.get("flux_steps", 20)} steps'.capitalize()
        else:
            old_text, new_text = ('—' if old is None else _word(key, old)), _word(key, new)
        rows.append({'key': key, 'label': LABELS.get(key, key), 'before': old_text, 'after': new_text, 'why': why.get(key, '')})
    if 'flux_width' in after and (before.get('flux_width'), before.get('flux_height')) != (after['flux_width'], after['flux_height']):
        rows.append({'key': 'flux_size', 'label': LABELS['flux_size'],
                     'before': f"{before.get('flux_width', '—')} × {before.get('flux_height', '—')}",
                     'after': f"{after['flux_width']} × {after['flux_height']}", 'why': why.get('flux_size', '')})
    return rows


def hardware_words(profile):
    """One line per part, e.g. 'NVIDIA GeForce RTX 4060 Laptop GPU · 8 GB · driver 566.36'."""
    cpu, ram, gpu, disk = (profile.get(k) or {} for k in ('cpu', 'ram', 'gpu', 'disk'))
    lines = []
    if gpu:
        bits = [gpu.get('name') or 'Graphics card', f"{(gpu.get('vramMb') or 0) / 1024:.0f} GB"]
        if gpu.get('driver'):
            bits.append(f"driver {gpu['driver']}")
        lines.append(' · '.join(bits))
    lines.append(f"{cpu.get('name', 'Processor')} · {cpu.get('cores')} cores, {cpu.get('threads')} threads")
    lines.append(f"{ram.get('totalGb', 0):g} GB memory, {ram.get('availableGb', 0):g} GB free now")
    if disk.get('readMBs') or disk.get('freeGb') is not None:
        parts = []
        if disk.get('readMBs'):
            parts.append(f"models load at {disk['readMBs']:,} MB/s")
        if disk.get('freeGb') is not None:
            parts.append(f"{disk['freeGb']:g} GB free")
        lines.append('Disk: ' + ', '.join(parts))
    return lines


# ---------- self-check --------------------------------------------------------------------------------------------

def _check(cid, label, state, detail, **extra):
    return {'id': cid, 'label': label, 'state': state, 'detail': detail, **{k: v for k, v in extra.items() if v}}


def _readable_model(path):
    """'ok', 'missing' or 'damaged' (a .gguf must start with GGUF)."""
    try:
        if not path or not Path(path).is_file():
            return 'missing'
        with open(path, 'rb') as stream:
            head = stream.read(4)
        if Path(path).suffix.lower() == '.gguf' and head != b'GGUF':
            return 'damaged'
        return 'ok' if head else 'damaged'
    except OSError:
        return 'damaged'


MODEL_ROLES = (('chat', 'chat model', 'gpt_oss_gguf', True), ('voice', 'speech model', 'voice_model_path', False),
               ('vision', 'image reading model', 'vision_model', False), ('image', 'image model', 'flux_model', False))


def check_models(cfg, resolve):
    found, problems, worst = 0, [], 'ok'
    for _role, label, key, required in MODEL_ROLES:
        name = str(cfg.get(key) or '').strip()
        if not name:
            continue
        try:
            path = resolve(name)
        except Exception:
            path = None
        state = _readable_model(path)
        if state == 'ok':
            found += 1
            continue
        problems.append(f"The {label} ({Path(name).name}) is {'missing' if state == 'missing' else 'unreadable or damaged'}.")
        worst = 'fail' if required or worst == 'fail' else 'warn'
    if not problems:
        return _check('models', 'Models', 'ok', f'{found} model{"s" if found != 1 else ""} present and readable.')
    return _check('models', 'Models', worst, ' '.join(problems), open=SECTION_MODELS, openLabel='Open model library')


def check_engines(app_dir, installed, engine=None):
    app_dir = Path(app_dir)
    if not installed:
        return _check('engines', 'Engines', 'ok', 'Development copy: the engines are checked in the installed app.')
    missing = [name for name in ('llama-server.exe', 'whisper/whisper-server.exe', 'stable-diffusion/sd-cli.exe')
               if not (app_dir / name).is_file()]
    if missing:
        return _check('engines', 'Engines', 'fail', f"Missing from the app folder: {', '.join(missing)}. Download Offline Studio again to restore them.")
    engine = engine or {}
    if engine.get('state') == 'error':
        reason = str(engine.get('error') or 'it stopped').strip().splitlines()[0][:160]
        return _check('engines', 'Engines', 'warn', f'The chat engine did not start last time: {reason}', open=SECTION_MODELS, openLabel='Open model library')
    return _check('engines', 'Engines', 'ok', 'Chat, speech and image engines are in place.')


def check_driver(profile):
    gpu = (profile or {}).get('gpu') or {}
    if not gpu or gpu.get('vendor') and gpu.get('vendor') != 'NVIDIA' and not gpu.get('cudaDriver'):
        return _check('driver', 'Graphics driver', 'ok', 'No NVIDIA graphics card: chat runs on the processor or Vulkan.')
    if not gpu.get('cudaDriver'):
        return _check('driver', 'Graphics driver', 'fail', 'The NVIDIA driver is not installed, so the graphics card cannot be used.',
                      link=NVIDIA_DRIVER_PAGE, linkLabel='Get the NVIDIA driver')
    if gpu.get('driver') and not gpu.get('driverOk'):
        need = '.'.join(map(str, MIN_NVIDIA_DRIVER))
        return _check('driver', 'Graphics driver', 'warn', f"NVIDIA driver {gpu['driver']} is older than {need}, which the bundled engines need. They run on the processor until it is updated.",
                      link=NVIDIA_DRIVER_PAGE, linkLabel='Get the NVIDIA driver')
    return _check('driver', 'Graphics driver', 'ok', f"NVIDIA driver {gpu.get('driver') or 'installed'}.")


def log_bytes(folder):
    """Only the logs (.log/.jsonl and their .1 copies): the folder also holds test pictures and reports."""
    total = 0
    try:
        for path in Path(folder).iterdir():
            name = path.name.lower()
            if ('.log' in name or '.jsonl' in name) and path.is_file():
                try:
                    total += path.stat().st_size
                except OSError:
                    continue
    except OSError:
        pass
    return total


def check_disk(paths, logs_dir, disk_usage=shutil.disk_usage):
    seen, low = set(), []
    worst = 'ok'
    smallest = None
    for path in paths:
        try:
            anchor = Path(path).anchor or str(path)
            if anchor in seen:
                continue
            seen.add(anchor)
            free = disk_usage(str(path if Path(path).exists() else Path(path).anchor or path)).free
        except OSError:
            continue
        smallest = free if smallest is None else min(smallest, free)
        if free < 2 * GIB:
            worst = 'fail'
            low.append(f'{anchor} has only {free / GIB:.1f} GB free')
        elif free < 10 * GIB:
            worst = 'warn' if worst == 'ok' else worst
            low.append(f'{anchor} has {free / GIB:.1f} GB free')
    if worst == 'ok':
        return _check('disk', 'Free disk space', 'ok', f'{smallest / GIB:.0f} GB free.' if smallest is not None else 'Enough free space.')
    logs = log_bytes(logs_dir)
    repair = {'id': 'trim_logs', 'label': f'Trim logs ({logs / MIB:.0f} MB)'} if logs > 20 * MIB else None
    return _check('disk', 'Free disk space', worst, '; '.join(low) + '. Images and models need room to save.',
                  repair=repair, open=SECTION_DATA, openLabel='See what uses space')


def check_database(db_path, timeout=5.0):
    db_path = Path(db_path)
    if not db_path.is_file():
        return _check('database', 'Chat database', 'ok', 'Created when you first chat.')
    try:
        con = sqlite3.connect(f'file:{db_path.as_posix()}?mode=ro', uri=True, timeout=timeout)
        try:
            rows = con.execute('PRAGMA quick_check').fetchall()
        finally:
            con.close()
    except sqlite3.Error as exc:
        return _check('database', 'Chat database', 'warn', f'Could not be checked right now ({type(exc).__name__}). It is checked again next start.')
    if rows and rows[0][0] == 'ok':
        return _check('database', 'Chat database', 'ok', 'Integrity check passed.')
    return _check('database', 'Chat database', 'fail', f'The integrity check found {len(rows)} problem{"s" if len(rows) != 1 else ""}. Restore the newest backup to be safe.',
                  open=SECTION_DIAGNOSTICS, openLabel='Open backups')


def check_runtimes(app_dir, installed, profile, system_dir=None, pack_ok=None):
    app_dir = Path(app_dir)
    system_dir = Path(system_dir or Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32')
    if not installed:
        return _check('runtimes', 'Bundled runtimes', 'ok', 'Development copy: the bundled runtimes are checked in the installed app.')
    places = (app_dir, app_dir / '_internal', system_dir)
    missing = [name for name in VC_RUNTIME if not any((p / name).is_file() for p in places)]
    if missing:
        return _check('runtimes', 'Bundled runtimes', 'fail', f"The Microsoft Visual C++ runtime is missing ({', '.join(missing)}). The engines cannot start without it.",
                      link=VC_REDIST_PAGE, linkLabel='Get it from Microsoft')
    gpu = (profile or {}).get('gpu') or {}
    if gpu and gpu.get('cudaDriver') and pack_ok is False:
        return _check('runtimes', 'Bundled runtimes', 'warn', 'Some NVIDIA files are missing from the app folder, so chat, speech and images run on the processor. Download Offline Studio again to restore them.')
    return _check('runtimes', 'Bundled runtimes', 'ok', 'Visual C++ and CUDA libraries are in place.' if gpu.get('cudaDriver') else 'Visual C++ libraries are in place.')


def broken_thumbnails(thumb_dir):
    """Empty or non-JPEG preview files (a crash mid-write leaves them); the Library shows a grey box for those."""
    broken = []
    try:
        for path in Path(thumb_dir).glob('*_thumb.jpg'):
            try:
                if path.stat().st_size < 3:
                    broken.append(path)
                    continue
                with open(path, 'rb') as stream:
                    if stream.read(2) != b'\xff\xd8':
                        broken.append(path)
            except OSError:
                continue
    except OSError:
        pass
    return broken


def check_housekeeping(logs_dir, thumb_dir):
    logs = log_bytes(logs_dir)
    broken = broken_thumbnails(thumb_dir)
    if logs > LOGS_WARN_BYTES:
        return _check('housekeeping', 'Logs and previews', 'warn', f'Logs use {logs / MIB:.0f} MB.', repair={'id': 'trim_logs', 'label': 'Trim logs'})
    if broken:
        return _check('housekeeping', 'Logs and previews', 'warn', f'{len(broken)} image preview{"s are" if len(broken) != 1 else " is"} damaged.',
                      repair={'id': 'thumbnails', 'label': 'Rebuild previews'})
    return _check('housekeeping', 'Logs and previews', 'ok', f'Logs use {logs / MIB:.0f} MB; image previews are fine.')


def trim_logs(logs_dir, limit=LOG_TRIM_BYTES):
    """Rotates each large .log/.jsonl to <name>.1 (replacing the older .1). A file the app holds open is skipped."""
    trimmed, freed = 0, 0
    try:
        files = [p for p in Path(logs_dir).iterdir() if p.is_file() and p.suffix.lower() in ('.log', '.jsonl')]
    except OSError:
        files = []
    for path in files:
        try:
            size = path.stat().st_size
            if size <= limit:
                continue
            old = path.with_name(path.name + '.1')
            old_size = old.stat().st_size if old.is_file() else 0
            os.replace(path, old)
            trimmed += 1
            freed += old_size
        except OSError:
            continue
    return {'trimmed': trimmed, 'freedMb': round(freed / MIB)}


def remove_broken_thumbnails(thumb_dir):
    removed = 0
    for path in broken_thumbnails(thumb_dir):
        try:
            path.unlink()
            removed += 1
        except OSError:
            continue
    return {'removed': removed}


# ---------- advisor (reads the last finished diagnostics run) -----------------------------------------------------

def screen_words(screen):
    screen = str(screen or '')
    if screen.startswith('view:'):
        return {'library': 'Images', 'chat': 'Chat', 'home': 'Home'}.get(screen[5:], screen[5:].capitalize())
    if screen.startswith('settings/'):
        return 'Settings ▸ ' + screen[9:]
    return screen or 'an unknown screen'


def last_finished_run(diag_root, current_session=''):
    """(folder, run.json) of the newest run that is not this one, or (None, None)."""
    runs = Path(diag_root) / 'runs'
    try:
        folders = sorted((p for p in runs.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
    except OSError:
        return None, None
    for folder in folders:
        if current_session and folder.name.endswith('_' + current_session):
            continue
        try:
            info = json.loads((folder / 'run.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            info = {}
        return folder, info
    return None, None


def read_events(folder, limit=200_000):
    events = []
    try:
        with open(Path(folder) / 'events.jsonl', encoding='utf-8', errors='replace') as stream:
            for index, line in enumerate(stream):
                if index >= limit:
                    break
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return events


# Patterns only a code change fixes: after an update they describe the old version (2026-12-13: the first run of
# 20261213c still offered "opening Images" from the run before the fix that removed that pause).
CODE_PATTERNS = ('library', 'freeze', 'errors')


def drop_fixed_by_update(cards, info, current_build):
    """Leave out code-fix cards when the last run was an older build than this one. Memory and crash cards stay."""
    before = str((info or {}).get('app_version') or '')
    if not before or not current_build or before == current_build:
        return cards
    return [c for c in cards if str(c.get('id', '')).split(':')[0] not in CODE_PATTERNS]


def advise(events, info, cfg, profile=None):
    """Cards for known patterns in one run. Never quotes message text: only kinds, places, screens and numbers."""
    cards = []
    session = str((info or {}).get('session_id') or 'run')
    profile = profile or {}
    ram_gb = (profile.get('ram') or {}).get('totalGb') or 0
    gpu_chat = str(cfg.get('chat_gpu', 'auto')) != 'cpu' and bool((profile.get('gpu') or {}).get('cuda', True))
    if (info or {}).get('status') == 'running':
        cards.append({'id': f'crash:{session}', 'severity': 'warn', 'title': 'Offline Studio closed unexpectedly last time',
                      'detail': 'Its report is kept. Copy the diagnostic report and share it, so the cause can be found and fixed.',
                      'open': SECTION_DIAGNOSTICS, 'openLabel': 'Open diagnostics'})
    low = [e.get('avail_mb') for e in events if e.get('type') == 'resource_spike' and isinstance(e.get('avail_mb'), (int, float)) and e['avail_mb'] < 1200]
    if len(low) >= 5:
        detail = f'Free memory fell to {min(low):.0f} MB {len(low)} times during your last session.'
        context = int(cfg.get('chat_context', 16384) or 16384)
        if not gpu_chat and context > 4096:
            cards.append({'id': f'low_ram:{session}', 'severity': 'warn', 'title': 'Memory ran low, so chat memory was lowered',
                          'detail': detail + f' Chat memory went from {context:,} to {max(2048, context // 2):,} tokens.',
                          'fix': {'id': 'settings', 'label': 'Lower chat memory', 'settings': {'chat_context': max(2048, context // 2)}}, 'auto': True})
        elif cfg.get('model_lifecycle_mode') != 'low_ram':
            cards.append({'id': f'low_ram:{session}', 'severity': 'warn', 'title': 'This made the app slower: memory ran low',
                          'detail': detail + ' Low RAM mode unloads models sooner so Windows has room.',
                          'fix': {'id': 'settings', 'label': 'Use Low RAM mode', 'settings': {'model_lifecycle_mode': 'low_ram'}}})
    library = [e.get('duration_ms') or 0 for e in events if e.get('type') in ('ui_block', 'slow_op') and str(e.get('screen', '')).startswith('view:library')]
    if library and (max(library) >= 1000 or sum(library) >= 2500):
        cards.append({'id': f'library:{session}', 'severity': 'warn', 'title': 'This made the app slower: opening Images',
                      'detail': f'Images paused the window for up to {max(library) / 1000:.1f} s. Rebuilding the previews removes damaged ones and makes them again in the background.',
                      'fix': {'id': 'thumbnails', 'label': 'Rebuild previews'}})
    loads = sum(1 for e in events if e.get('type') in ('ui_block', 'slow_op') and str(e.get('name', '')).endswith('ensure_chat'))
    keep = int(cfg.get('model_keepalive_seconds', 90) or 0)
    if loads >= 4 and 0 < keep < 300 and ram_gb >= 12:
        cards.append({'id': f'reloads:{session}', 'severity': 'warn', 'title': f'This made the app slower: the chat model loaded {loads} times',
                      'detail': f'It is unloaded after {keep} s idle. Keeping it for 5 minutes avoids most reloads on this PC.',
                      'fix': {'id': 'settings', 'label': 'Keep it loaded 5 min', 'settings': {'model_keepalive_seconds': 300}}})
    freezes = {}
    for e in events:
        if e.get('type') == 'ui_freeze':
            row = freezes.setdefault(str(e.get('screen') or ''), [0, 0])
            row[0] += 1
            row[1] = max(row[1], e.get('duration_ms') or 0)
    for screen, (count, longest) in sorted(freezes.items(), key=lambda kv: -kv[1][0]):
        if count >= 2 or longest >= 2000:
            cards.append({'id': f'freeze:{session}:{screen}', 'severity': 'info', 'title': f'The window froze on {screen_words(screen)}',
                          'detail': f'{count} time{"s" if count != 1 else ""}, the longest {longest / 1000:.1f} s. No setting changes this. Copy the diagnostic report and share it, so it can be fixed.',
                          'open': SECTION_DIAGNOSTICS, 'openLabel': 'Open diagnostics'})
            break
    errors = {}
    for e in events:
        if e.get('type') == 'error':
            key = (str(e.get('error_type') or 'Error'), str(e.get('place') or 'unknown place'))
            errors[key] = errors.get(key, 0) + int(e.get('count') or 1)
    for (kind, place), count in sorted(errors.items(), key=lambda kv: -kv[1]):
        if count >= 5:
            cards.append({'id': f'errors:{session}:{place}', 'severity': 'info', 'title': f'An error repeated {count} times',
                          'detail': f'{kind} in {place}. Copy the diagnostic report and share it, so it can be fixed.',
                          'open': SECTION_DIAGNOSTICS, 'openLabel': 'Open diagnostics'})
            break
    return cards


# ---------- the feature -------------------------------------------------------------------------------------------

class SystemOptimizer:
    """State lives in UserData/optimizer.json. Every outside effect is a callable, so tests use a test profile."""

    def __init__(self, *, data_dir, app_dir, load_config, apply_settings, resolve, hardware, nvidia=nvidia_info,
                 engine_status=None, current_session=None, installed=None, pack_ok=None, rebuild_previews=None,
                 disk_usage=shutil.disk_usage, model_folder=None, current_build=None):
        self.data_dir = Path(data_dir)
        self.app_dir = Path(app_dir)
        self.load_config = load_config
        self.apply_settings = apply_settings  # dict -> None; raises when the app is busy
        self.resolve = resolve
        self.hardware = hardware  # refresh: bool -> model_library.detect_hardware() result
        self.nvidia = nvidia
        self.engine_status = engine_status or (lambda: {})
        self.current_session = current_session or (lambda: '')
        self.current_build = current_build or (lambda: '')  # run.json app_version of this run ('' = unknown)
        # The packaged app (or a folder that has the engine): a missing engine there is a real problem.
        self.installed = (bool(getattr(sys, 'frozen', False)) or (self.app_dir / 'llama-server.exe').is_file()) if installed is None else bool(installed)
        self.pack_ok = pack_ok or (lambda: True)
        self.rebuild_previews = rebuild_previews or (lambda: None)
        self.disk_usage = disk_usage
        self.model_folder = model_folder
        self.path = self.data_dir / STATE_NAME
        self.lock = threading.RLock()

    # state
    def state(self):
        with self.lock:
            try:
                value = json.loads(self.path.read_text(encoding='utf-8'))
                return value if isinstance(value, dict) else {}
            except (OSError, ValueError):
                return {}

    def _save(self, **changes):
        with self.lock:
            value = {**self.state(), **changes, 'version': 1}
            tmp = self.path.with_name(self.path.name + '.tmp')
            tmp.write_text(json.dumps(value, indent=2), encoding='utf-8')
            os.replace(tmp, self.path)
            return value

    def status(self):
        state = self.state()
        dismissed = set(state.get('dismissed') or [])
        check = state.get('lastCheck') or {}
        cards = [c for c in check.get('cards') or [] if c.get('id') not in dismissed]
        return {'optimizedAt': state.get('optimizedAt'), 'changes': state.get('changes') or [], 'hardware': state.get('hardware') or [],
                'canUndo': bool(state.get('before')), 'auto': bool(state.get('autoRun')), 'checkedAt': check.get('at'),
                'checks': check.get('checks') or [], 'cards': cards, 'measured': state.get('measured') or {}}

    # optimize
    def measure(self, progress=None, cancel=None):
        progress = progress or (lambda message, fraction: None)
        progress('Reading graphics card, processor and memory', 0.05)
        hw = self.hardware(True)
        nvidia = self.nvidia() if any(g.get('vendor') == 'NVIDIA' for g in hw.get('gpus') or []) else None
        cpu_hw = hw.get('cpu') or {}
        progress('Timing the processor', 0.2)
        cpu = cpu_speed(cpu_hw.get('cores') or 2, cpu_hw.get('threads') or 2, cancel=cancel)
        progress('Timing the disk your models load from', 0.6)
        cfg = self.load_config()
        models = []
        for _role, _label, key, _required in MODEL_ROLES:
            try:
                path = self.resolve(str(cfg.get(key) or '')) if cfg.get(key) else None
            except Exception:
                path = None
            if path:
                models.append(path)
        disk = disk_speed(self.data_dir / 'cache', models, cancel=cancel)
        progress('Choosing settings', 0.9)
        return build_profile(hw, nvidia, cpu, disk)

    def optimize(self, progress=None, cancel=None, profile=None, auto=False):
        started = time.perf_counter()
        profile = profile or self.measure(progress, cancel)
        if cancel is not None and cancel.is_set():
            raise RuntimeError('Cancelled; nothing was changed.')
        cfg = effective(self.load_config())
        state = self.state()
        wanted, why = recommend(profile, cfg)
        if auto:
            # After a hardware change only settings still as the last optimization left them follow; your own edits stay.
            applied = state.get('applied') or {}
            wanted = {k: v for k, v in wanted.items() if k in applied and cfg.get(k) == applied[k]}
        settings = {k: v for k, v in wanted.items() if cfg.get(k) != v}
        before = {k: cfg.get(k) for k in settings}
        rows = describe_changes(cfg, {**{k: cfg.get(k) for k in wanted}, **settings}, why)
        if settings:
            self.apply_settings(settings)
        seconds = round(time.perf_counter() - started, 1)
        applied = {**(state.get('applied') or {}), **wanted}
        saved = self._save(fingerprint=fingerprint(profile), profile=profile, applied=applied,
                           before=before if settings else (state.get('before') or {}), changes=rows,
                           hardware=hardware_words(profile), optimizedAt=time.strftime('%Y-%m-%d %H:%M'), autoRun=auto,
                           measured={'seconds': seconds, 'cpu': {k: profile['cpu'].get(k) for k in ('singleMBs', 'multiMBs', 'bestThreads')},
                                     'disk': {k: (profile.get('disk') or {}).get(k) for k in ('readMBs', 'writeMBs')}})
        if progress:
            progress('Done', 1.0)
        return {'changes': rows, 'hardware': saved['hardware'], 'seconds': seconds, 'changed': len(settings)}

    def undo(self):
        state = self.state()
        before, applied = state.get('before') or {}, state.get('applied') or {}
        if not before:
            raise ValueError('There is nothing to undo.')
        cfg = effective(self.load_config())
        restore = {k: v for k, v in before.items() if v is not None and cfg.get(k) == applied.get(k)}
        if restore:
            self.apply_settings(restore)
        self._save(before={}, changes=[], applied={k: v for k, v in applied.items() if k not in restore})
        return {'restored': len(restore)}

    # self-check
    def check(self, profile=None):
        cfg = self.load_config()
        if profile is None:
            hw = self.hardware(False)
            nvidia = self.nvidia() if any(g.get('vendor') == 'NVIDIA' for g in hw.get('gpus') or []) else None
            profile = build_profile(hw, nvidia)
        logs, thumbs = self.data_dir / 'logs', self.data_dir / 'thumbnails'
        disk_paths = [self.data_dir] + ([self.model_folder] if self.model_folder else [])
        try:
            engine = self.engine_status() or {}
        except Exception:
            engine = {}
        checks = [check_models(cfg, self.resolve), check_engines(self.app_dir, self.installed, engine), check_driver(profile),
                  check_disk(disk_paths, logs, self.disk_usage), check_database(self.data_dir / 'offline_gpt.sqlite3'),
                  check_runtimes(self.app_dir, self.installed, profile, pack_ok=self.pack_ok()), check_housekeeping(logs, thumbs)]
        return checks, profile

    def review(self, *, auto_optimize=True):
        """The launch pass: self-check, advice from the last finished run, safe fixes, and a re-optimize after a
        hardware or driver change (only once the person has optimized at least once)."""
        state = self.state()
        checks, profile = self.check()
        cfg = self.load_config()
        folder, info = last_finished_run(self.data_dir / 'diagnostics', self.current_session())
        cards = advise(read_events(folder), info, cfg, profile) if folder else []
        cards = drop_fixed_by_update(cards, info, self.current_build())
        done = set(state.get('autoFixed') or [])
        notes = []
        logs = self.data_dir / 'logs'
        if log_bytes(logs) > LOGS_WARN_BYTES:
            result = trim_logs(logs)
            if result['trimmed']:
                notes.append(f"Trimmed {result['trimmed']} large log file{'s' if result['trimmed'] != 1 else ''}.")
        for card in cards:
            if card.get('auto') and card['id'] not in done:
                try:
                    self.apply_fix(card['fix'])  # stays listed as done, with Undo
                    card['applied'] = True
                    done.add(card['id'])
                except Exception as exc:
                    card['auto'] = False
                    card['detail'] += f' It could not be changed now ({exc}).'
            elif card.get('auto'):
                card['applied'] = True
        if auto_optimize and state.get('fingerprint') and fingerprint(profile) != state['fingerprint']:
            try:
                result = self.optimize(profile=self.measure(), auto=True)
                cards.insert(0, {'id': f"rehw:{fingerprint(profile)}", 'severity': 'info', 'title': 'Your hardware or driver changed, so settings were tuned again',
                                 'detail': f"{result['changed']} setting{'s' if result['changed'] != 1 else ''} changed; your own edits were kept.", 'applied': True})
            except Exception as exc:
                cards.insert(0, {'id': f"rehw:{fingerprint(profile)}", 'severity': 'warn', 'title': 'Your hardware or driver changed',
                                 'detail': f'Optimize again to tune Offline Studio for it ({exc}).', 'fix': {'id': 'optimize', 'label': 'Optimize'}})
        report = {'at': time.strftime('%Y-%m-%d %H:%M'), 'checks': checks, 'cards': cards, 'notes': notes,
                  'run': folder.name if folder else None}
        self._save(lastCheck=report, autoFixed=sorted(done)[-50:])
        dismissed = set(state.get('dismissed') or [])
        attention = sum(1 for c in checks if c['state'] != 'ok') + sum(1 for c in cards if c['id'] not in dismissed and not c.get('applied'))
        return {**report, 'attention': attention}

    def apply_fix(self, fix, card_id=None):
        kind = (fix or {}).get('id')
        if kind == 'trim_logs':
            result = trim_logs(self.data_dir / 'logs')
        elif kind == 'thumbnails':
            result = remove_broken_thumbnails(self.data_dir / 'thumbnails')
            self.rebuild_previews()
        elif kind == 'settings':
            settings = {k: v for k, v in (fix.get('settings') or {}).items() if k in OPTIMIZED_KEYS}
            if not settings:
                raise ValueError('That fix changes nothing.')
            cfg = effective(self.load_config())
            before = {k: cfg.get(k) for k in settings}
            self.apply_settings(settings)
            state = self.state()
            self._save(before={**(state.get('before') or {}), **{k: v for k, v in before.items() if k not in (state.get('before') or {})}},
                       applied={**(state.get('applied') or {}), **settings})
            result = {'changed': len(settings)}
        else:
            raise ValueError('Unknown fix.')
        if card_id:
            self.dismiss(card_id)
        return result

    def repair(self, target):
        """Runs the fix the last report offered for a card or a check row. The page sends only the id, so it can
        never ask for a setting or a file the report did not name."""
        report = self.state().get('lastCheck') or {}
        for card in report.get('cards') or []:
            if card.get('id') == target and card.get('fix'):
                if card['fix'].get('id') == 'optimize':
                    result = self.optimize()
                    self.dismiss(target)
                    return result
                return self.apply_fix(card['fix'], card_id=target)
        for row in report.get('checks') or []:
            if row.get('id') == target and row.get('repair'):
                result = self.apply_fix({'id': row['repair']['id']})
                checks, _profile = self.check()
                self._save(lastCheck={**report, 'checks': checks})
                return result
        raise ValueError('That fix is no longer offered; run the check again.')

    def dismiss(self, card_id):
        state = self.state()
        dismissed = [d for d in state.get('dismissed') or [] if d != card_id] + [str(card_id)]
        self._save(dismissed=dismissed[-200:])
        return {'dismissed': card_id}
