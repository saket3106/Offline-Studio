"""Renders the image-template thumbnails locally with the installed FLUX engine (brief §8.3, "pre-rendered at build").

Nothing is downloaded. Each template is rendered once at a small size from its own prompt with a neutral sample subject,
then saved as a 320 px WebP beside the templates. Close Offline Studio first so the chat model is not holding the GPU.

    python tools/make_template_thumbs.py [--only id,id] [--force]
"""
import argparse, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / 'frontend-source' / 'src' / 'data' / 'image_templates'
THUMBS = TEMPLATES / 'thumbs'
CONFIG = ROOT.parent / 'UserData' / 'offline_gpt_config.json'
APP = ROOT.parent / 'Application'
# A neutral sample subject per category, so a thumbnail shows the style rather than a person or a brand.
SAMPLE = {'people': 'a friendly person with short hair', 'art': 'a lighthouse on a rocky coast',
          'design': 'a small independent coffee shop', 'scenes': 'a quiet mountain village'}
SAMPLE_TEXT = 'OPEN'
SIZES = {'1:1': (512, 512), '3:4': (448, 576), '4:3': (576, 448), '9:16': (384, 672), '16:9': (672, 384), '21:9': (768, 336)}


def fill(template, subject, text):
    prompt = template['prompt'].replace('{subject}', subject)
    return prompt.replace('{text}', text)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--only', default=''); ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    from PIL import Image
    cfg = json.loads(CONFIG.read_text(encoding='utf-8'))
    cli = Path(cfg.get('sd_cli') or 'stable-diffusion/sd-cli.exe')
    cli = cli if cli.is_absolute() else APP / cli
    for key in ('flux_model', 'flux_encoder', 'flux_vae'):
        if not Path(cfg.get(key) or '').is_file(): sys.exit(f'{key} not found; select it in Settings first.')
    if not cli.is_file(): sys.exit('sd-cli.exe not found: ' + str(cli))
    THUMBS.mkdir(exist_ok=True)
    only = {s for s in args.only.split(',') if s}
    templates = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(TEMPLATES.glob('*.json'))]
    done = 0
    for t in templates:
        out = THUMBS / (t['id'] + '.webp')
        if (only and t['id'] not in only) or (out.exists() and not args.force): continue
        w, h = SIZES.get(t['aspect'], (512, 512))
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / 'thumb.png'
            # FLUX.2 Klein is step-distilled: 4 steps at CFG 1, the same as the app's own setting for it.
            cmd = [str(cli), '-t', '0', '--diffusion-model', cfg['flux_model'], '--vae', cfg['flux_vae'], '--llm', cfg['flux_encoder'],
                   '-p', fill(t, SAMPLE.get(t['category'], 'a still life'), SAMPLE_TEXT), '--cfg-scale', '1', '--sampling-method', 'euler',
                   '--steps', '4', '-H', str(h), '-W', str(w), '--seed', '20261118', '--vae-conv-direct', '--vae-tiling',
                   '--diffusion-fa', '--offload-to-cpu', '-o', str(png)]
            started = time.time()
            # Same DLL search path the app gives sd-cli: its own folder and the application folder (CUDA runtime).
            env = dict(os.environ, PATH=os.pathsep.join([str(cli.parent), str(APP), os.environ.get('PATH', '')]))
            run = subprocess.run(cmd, cwd=cli.parent, env=env, capture_output=True, text=True, errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if run.returncode or not png.is_file():
                print(t['id'], 'FAILED', run.returncode, (run.stderr or run.stdout)[-400:].replace('\n', ' | '), flush=True); continue
            with Image.open(png) as im:
                im = im.convert('RGB'); im.thumbnail((320, 320)); im.save(out, 'WEBP', quality=80, method=6)
        done += 1
        print(t['id'], f'{time.time() - started:.0f}s', out.stat().st_size, 'bytes', flush=True)
    print('rendered', done)


if __name__ == '__main__':
    main()
