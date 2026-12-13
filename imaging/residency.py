"""A5: one residency policy for the heavy local models (chat LLM, Qwen3-VL, FLUX).

The rules, measured on the 8 GB RTX 4060 this ships on:
- At most one heavy model is resident, unless both fit with HEADROOM (3 GiB) to spare.
- Qwen3-VL loads on demand and is released after each vision job (EngineManager.vision_completions already stops it).
- FLUX runs as a one-shot sd-cli process; its weights leave VRAM when the job ends. After an image job the chat
  model is restored in the background, except while the user stays on an image screen (Images, Image studio,
  Library): then it waits until they leave (checked every WAIT_POLL_MS after FLUX_WARM_SECONDS). Measured
  2026-12-12: chat was reloaded 16 times in one image session (4-7 s each), and FLUX's files (10.8 GB) plus the
  chat model (5.7 GB) do not fit a 15.7 GB PC's file cache together, so every reload pushed the next picture's
  files out of RAM and drove free memory toward zero.
- Image briefs never load the default 9B chat model: they use the model that is already resident, else the small
  Qwen3 4B, else the rule parser.
"""
from pathlib import Path

GiB = 1024 ** 3
HEADROOM = 3 * GiB
FLUX_WARM_SECONDS = 120
RESTORE_DELAY_MS = 1500
WAIT_POLL_MS = 10_000
IMAGE_SCREENS = ('view:images', 'view:studio', 'view:library')


def on_image_screen(screen):
    """True on Images, Image studio and Library (the page's diagnostics screen names)."""
    return str(screen or '') in IMAGE_SCREENS


def keep_chat_for_image(free_vram, free_ram, flux_bytes):
    """True only when FLUX fits next to the resident chat model with HEADROOM to spare, on GPU and in RAM.

    free_vram / free_ram are measured with the chat model still loaded. Unknown memory means no."""
    if free_vram is None or free_ram is None or not flux_bytes:
        return False
    return free_vram >= flux_bytes + HEADROOM and free_ram >= flux_bytes + HEADROOM


def after_heavy_job(kind, free_ram, flux_bytes=0, queued_images=0, on_images_page=False, chat_resident=False,
                    low_ram_mode=False, warm_start=True):
    """What to do with the chat model when a vision or image job ends.

    Returns {'action': 'restore'|'wait'|'skip', 'delay_ms': int, 'reason': str}."""
    if chat_resident:
        return {'action': 'skip', 'delay_ms': 0, 'reason': 'chat model already resident'}
    if low_ram_mode or not warm_start:
        return {'action': 'skip', 'delay_ms': 0, 'reason': 'low RAM mode' if low_ram_mode else 'warm start off'}
    if kind == 'image' and queued_images > 0:
        return {'action': 'skip', 'delay_ms': 0, 'reason': 'another image is queued'}
    if free_ram is not None and free_ram < HEADROOM:
        return {'action': 'skip', 'delay_ms': 0, 'reason': 'free RAM under 3 GiB'}
    if kind == 'image' and on_images_page:
        # Waiting holds no memory; restoring between pictures costs a 5.7 GB read and evicts FLUX's cached files.
        return {'action': 'wait', 'delay_ms': FLUX_WARM_SECONDS * 1000, 'reason': 'still on an image screen'}
    return {'action': 'restore', 'delay_ms': RESTORE_DELAY_MS, 'reason': f'{kind} job finished'}


def after_wait(on_images_page, superseded=False):
    """The warm window ended: keep waiting while the user is still on an image screen, else restore now."""
    if superseded:
        return {'action': 'skip', 'delay_ms': 0, 'reason': 'a newer image job planned its own restore'}
    if on_images_page:
        return {'action': 'wait', 'delay_ms': WAIT_POLL_MS, 'reason': 'still on an image screen'}
    return {'action': 'restore', 'delay_ms': 0, 'reason': 'left the image screens'}


def _is_chat_model(path):
    from model_inspection import looks_like_gguf
    name = Path(str(path or '')).name.lower()
    return looks_like_gguf(path) and 'mmproj' not in name and '-vl' not in name and 'vl-' not in name


def brief_planner_model(resident_path='', resident_has_projector=False, chat_folder=None):
    """Model for the LLM image-brief planner, or None for the rule parser. Never the 9B unless it is already resident."""
    if resident_path and not resident_has_projector and _is_chat_model(resident_path):
        return str(resident_path)
    if chat_folder:
        try:
            small = sorted(p for p in Path(chat_folder).glob('*.gguf') if p.name.lower().startswith('qwen3-4b'))
        except OSError:
            small = []
        if small:
            return str(small[0])
    return None


def resident_rows(runtime_path='', runtime_projector='', runtime_ready=False, runtime_ram=None, vram_used=None,
                  vram_idle=None, image_running=False, image_ram=None, speech_backend=None, speech_ram=None):
    """Rows for the status-chip popover: one per resident model, with RAM and an estimated VRAM share.

    Per-process VRAM is not reported under Windows WDDM (nvidia-smi shows [N/A]), so the GPU model's VRAM is the
    measured GPU use minus the idle baseline taken while no model was loaded; it is marked as an estimate."""
    rows = []
    vram = max(0, vram_used - vram_idle) if vram_used is not None and vram_idle is not None else None
    if runtime_ready and runtime_path:
        kind = 'vision' if runtime_projector else 'chat'
        rows.append({'id': kind, 'kind': kind, 'name': Path(str(runtime_path)).stem, 'ramBytes': runtime_ram,
                     'vramBytes': vram, 'vramEstimated': vram is not None, 'unloadable': True})
        vram = None
    if image_running:
        rows.append({'id': 'image', 'kind': 'image', 'name': 'FLUX.2 Klein', 'ramBytes': image_ram, 'vramBytes': vram,
                     'vramEstimated': vram is not None, 'unloadable': False})
    if speech_backend:
        rows.append({'id': 'speech', 'kind': 'speech', 'name': f'Whisper ({speech_backend.upper()})', 'ramBytes': speech_ram,
                     'vramBytes': None, 'vramEstimated': False, 'unloadable': True})
    return rows
