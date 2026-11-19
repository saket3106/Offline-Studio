"""Measure on-screen transition durations from the motion probe's screencast frames and write motion.md.

Frames are compared in grayscale at 640 px wide; two frames differ when more than PIXELS pixels differ by more than
LEVEL. Measured duration = from the first frame that differs from the start frame to the frame after the last one
that differs from the end frame (so spring overshoot counts). The gate compares it with the target from the motion presets (+-40 ms).

    python tools/qa/motion_diff.py docs/parity/qa/<build>
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

LEVEL = 4            # a pixel counts as changed when it differs by more than this (0-255)
PIXELS = 40          # frames differing in at most this many pixels (640 px wide) count as the same (caret blink)
TOLERANCE_MS = 40
# Targets from the motion presets (parity.css: --motion-route 120, --motion-overlay 180, menus --ease-spring 180,
# theme 200). Kinds without a target only need to animate.
TARGET_MS = {'Menu': 180, 'Popover': 180, 'Dialog': 180, 'Route': 120, 'Segmented indicator': 200}


def _load(case_dir, f):
    img = Image.open(case_dir / f['file']).convert('L')
    return img.resize((640, max(1, round(img.height * 640 / img.width))))


def _changed(a, b):
    return sum(ImageChops.difference(a, b).point(lambda v: 255 if v > LEVEL else 0).histogram()[255:])


def measure(case_dir):
    """Transition = from the first frame that differs from the start frame to the first frame equal to the end frame."""
    meta_file = case_dir / 'frames.json'
    if not meta_file.is_file():
        return None, 0
    meta = json.loads(meta_file.read_text(encoding='utf-8'))
    if len(meta) < 2:
        return 0, len(meta)
    meta = sorted(meta, key=lambda f: f['t'])
    imgs = [_load(case_dir, f) for f in meta]
    first, last = imgs[0], imgs[-1]
    begin = next((i for i, im in enumerate(imgs) if _changed(im, first) > PIXELS), None)
    if begin is None:
        return 0, len(meta)
    moving = [i for i in range(begin, len(imgs)) if _changed(imgs[i], last) > PIXELS]
    settle = min(moving[-1] + 1, len(imgs) - 1) if moving else begin
    return round((meta[settle]['t'] - meta[begin]['t']) * 1000), len(meta)


def main(argv):
    out = Path(argv[0])
    data = json.loads((out / 'motion.json').read_text(encoding='utf-8'))
    rows, fails = [], []
    for r in data['results']:
        measured, n = measure(out / 'motion' / r['name'])
        target = r.get('target') or TARGET_MS.get(r['kind'])  # a case may name its own (exit) target
        within = target is None or (measured is not None and abs(measured - target) <= TOLERANCE_MS)
        ok = r['pass'] and within
        r.update(measuredMs=measured, targetMs=target, gate=ok)
        if not ok:
            fails.append(r['name'])
        anims = ', '.join(f"{a['target']} {a['ms']} ms" for a in r.get('animations', [])[:4]) or (r.get('error') or 'none')
        rows.append(f"| {r['name']} | {r['kind']} | {'yes' if r['pass'] else '**no**'} | {r.get('maxMs', 0)} | "
                    f"{measured if measured is not None else '-'} | {target or '-'} | {'PASS' if ok else '**FAIL**'} | {anims} |")
    md = [f"# Motion probe · {out.name}", "",
          f"Created {data['created']} against `{data['url']}` (mock UI, 1280x800, reduced motion off).", "",
          "- **Animates**: at least one running animation/transition with duration > 0 after the trigger (document.getAnimations()).",
          f"- **Measured**: from the first screencast frame that differs from the start (> {PIXELS} pixels by > {LEVEL} levels) to the frame after the last one that differs from the end state.",
          f"- **Gate**: animates, and measured within +-{TOLERANCE_MS} ms of the target where the presets define one.", "",
          f"Result: {len(rows) - len(fails)}/{len(rows)} pass." + (f" Failing: {', '.join(fails)}." if fails else ""), "",
          "| case | kind | animates | longest anim (ms) | measured (ms) | target (ms) | gate | animations seen |",
          "|---|---|---|---|---|---|---|---|", *rows, ""]
    (out / 'motion.md').write_text('\n'.join(md), encoding='utf-8')
    (out / 'motion.json').write_text(json.dumps(data, indent=1), encoding='utf-8')
    print(f"{len(rows) - len(fails)}/{len(rows)} pass; {out / 'motion.md'}")
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
