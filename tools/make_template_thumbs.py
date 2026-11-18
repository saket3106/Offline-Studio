"""D4/D5: renders, checks and encodes the Explore / Templates card art with the local models. Nothing is downloaded.

Each card uses the same prompt the template sends in the app (imaging.parse_brief + compose_prompt on the
template's preview_subject), at the template's native ~1 MP size.

  1. candidates  FLUX.2 Klein, 4 steps, one seed per round
  2. QA          Qwen3-VL (llama-server) answers: any text? which subject? style match? defects? how many faces?
  3. retry       a failed card is rendered again with the next seed, up to 6 seeds
  4. refine      the accepted seed is rendered again with the hires pass (4x-UltraSharp + 4 low-denoise steps) to
                 2048 px on the long side (the Quality 2K tier, C3)
  5. text        text templates get preview_text as a type layer (imaging.text_layer, C7); Qwen3-VL reads it back
  6. encode      WebP q88 at 512, 1024 and 2048 px (long side) for DPR-matched previews (C4)

Every attempt is logged to docs/parity/marathon-20261118/thumbnails_qa.md (and .json). FLUX and the VL model take
turns on the GPU; run this with the chat model unloaded.

    python -B tools/make_template_thumbs.py [--only id,id] [--seeds 6] [--no-refine] [--qa-only]
"""
import argparse, base64, io, json, os, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from imaging import parse_brief, compose_prompt, native_size  # noqa: E402
from imaging.text_layer import apply_text_layer  # noqa: E402

TEMPLATES = ROOT / 'frontend-source' / 'src' / 'data' / 'image_templates'
THUMBS = TEMPLATES / 'thumbs'
WORK = ROOT.parent / 'docs' / 'parity' / 'marathon-20261118' / 'thumbs_work'
LOG_MD = ROOT.parent / 'docs' / 'parity' / 'marathon-20261118' / 'thumbnails_qa.md'
LOG_JSON = LOG_MD.with_suffix('.json')
CONFIG = ROOT.parent / 'UserData' / 'offline_gpt_config.json'
APP = ROOT.parent / 'Application'
MODELS = ROOT.parent / 'Models'
SEED0 = 20261119
SIZES = (512, 1024, 2048)
VL_PORT = 8411


def cfg():
    return json.loads(CONFIG.read_text(encoding='utf-8'))


def template_prompt(t):
    brief = parse_brief(t['preview_subject'], template=t)
    if t.get('text_layer') and t.get('preview_text'):
        brief['text_elements'] = [{'text': t['preview_text'], 'role': 'headline'}]
    return compose_prompt(brief, t)


HIRES_DENOISE = 0.3


def sd_cli(c, prompt, w, h, seed, out, hires=None):
    cli = Path(c.get('sd_cli') or 'stable-diffusion/sd-cli.exe')
    cli = cli if cli.is_absolute() else APP / cli
    cmd = [str(cli), '-t', '0', '--diffusion-model', c['flux_model'], '--vae', c['flux_vae'], '--llm', c['flux_encoder'],
           '-p', prompt, '--cfg-scale', '1', '--sampling-method', 'euler', '--steps', '4', '-W', str(w), '-H', str(h),
           '--seed', str(seed), '--vae-conv-direct', '--vae-tiling', '--diffusion-fa', '--offload-to-cpu', '-o', str(out)]
    if hires:
        cmd += ['--hires', '--hires-upscalers-dir', str(MODELS / 'Image'), '--hires-upscaler', '4x-UltraSharp',
                '--hires-width', str(hires[0]), '--hires-height', str(hires[1]), '--hires-denoising-strength', str(HIRES_DENOISE),
                '--hires-steps', '4']
    env = dict(os.environ, PATH=os.pathsep.join([str(cli.parent), str(APP), os.environ.get('PATH', '')]))
    started = time.time()
    run = subprocess.run(cmd, cwd=cli.parent, env=env, capture_output=True, text=True, errors='replace',
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    ok = run.returncode == 0 and Path(out).is_file()
    return ok, round(time.time() - started, 1), '' if ok else (run.stderr or run.stdout)[-300:].replace('\n', ' | ')


class VL:
    def __init__(self, c):
        self.cfg = c
        model = c.get('vision_model') or str(MODELS / 'Vision' / 'Qwen3VL-8B-Instruct-Q4_K_M.gguf')
        mmproj = str(MODELS / 'Vision' / 'mmproj-Qwen3VL-8B-Instruct-F16.gguf')
        if not Path(mmproj).is_file():
            mmproj = c.get('vision_projector')
        self.log = open(WORK / 'vl_server.log', 'w', encoding='utf-8')
        self.proc = subprocess.Popen([str(APP / 'llama-server.exe'), '-m', model, '--mmproj', mmproj, '--host', '127.0.0.1',
                                      '--port', str(VL_PORT), '-ngl', '99', '-c', '6144', '--no-webui'],
                                     cwd=str(APP), stdout=self.log, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for _ in range(240):
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{VL_PORT}/health', timeout=2) as r:
                    if b'ok' in r.read():
                        return
            except Exception:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError('VL server exited; see vl_server.log')
            time.sleep(1)
        raise RuntimeError('VL server did not become ready')

    def ask(self, image_path, question, max_tokens=200):
        from PIL import Image
        with Image.open(image_path) as im:
            im = im.convert('RGB'); im.thumbnail((896, 896))
            buf = io.BytesIO(); im.save(buf, 'JPEG', quality=90)
        url = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()
        body = {'messages': [{'role': 'user', 'content': [{'type': 'image_url', 'image_url': {'url': url}},
                                                          {'type': 'text', 'text': question}]}],
                'temperature': 0, 'max_tokens': max_tokens}
        req = urllib.request.Request(f'http://127.0.0.1:{VL_PORT}/v1/chat/completions', json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
        # One request in the 2026-11-19 run timed out on connect (WinError 10060) while the server was healthy:
        # retry, then restart the server once, instead of losing the whole run.
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    return json.loads(r.read())['choices'][0]['message']['content'].strip()
            except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
                print(f'  VL request failed ({exc}); retry {attempt + 1}', flush=True)
                if attempt == 2:
                    self.close(); self.__init__(self.cfg)
                time.sleep(3)
        raise RuntimeError('VL server did not answer after retries')

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(20)
        except Exception:
            self.proc.kill()
        self.log.close()


QA_PROMPT = ('Look at this image carefully and answer in JSON with these keys only:\n'
             '"text": every letter, word, number or letter-like mark you can see, or "none" if there is none at all;\n'
             '"subject": the main subject in a few words;\n'
             '"matches_subject": true if the image clearly shows: {subject};\n'
             '"matches_style": true if the image is clearly: {style};\n'
             '"faces": the number of human faces;\n'
             '"defects": "none", or a short list of deformed hands, extra limbs, melted or duplicated faces, broken objects.')


def parse_json(s):
    m = re.search(r'\{.*\}', s, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def style_words(t):
    s = re.sub(r'\{subject\}', 'the subject', t['style'])
    return s.split('.')[0][:220]


def judge(t, qa):
    reasons = []
    txt = str(qa.get('text', '')).strip().lower()
    if txt not in ('none', '', 'no', 'n/a', 'no text', 'null'):
        reasons.append(f"text: {qa.get('text')}")
    if qa.get('matches_subject') is not True:
        reasons.append(f"subject: {qa.get('subject')}")
    if qa.get('matches_style') is not True:
        reasons.append('style mismatch')
    d = str(qa.get('defects', 'none')).strip().lower()
    if d not in ('none', '', 'no', '[]', 'null'):
        reasons.append(f'defects: {qa.get("defects")}')
    if t.get('category') == 'people':
        try:
            if int(qa.get('faces', 0)) != 1:
                reasons.append(f"faces: {qa.get('faces')}")
        except Exception:
            reasons.append(f"faces: {qa.get('faces')}")
    return reasons


def norm_text(s):
    return re.sub(r'[^a-z0-9]+', ' ', str(s).casefold()).strip()


def encode(src, tid):
    from PIL import Image
    out = {}
    with Image.open(src) as im:
        im = im.convert('RGB')
        for size in SIZES:
            c = im.copy(); c.thumbnail((size, size), Image.LANCZOS)
            p = THUMBS / f'{tid}-{size}.webp'
            c.save(p, 'WEBP', quality=88, method=6)
            out[size] = p.stat().st_size
    return out


def write_log(log):
    LOG_JSON.write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding='utf-8')
    rows = ['# Template thumbnail QA (D5)', '',
            'Qwen3-VL 8B checked every candidate: text present, subject, style, faces, defects. Text cards were read back '
            'after the type layer was set. Generated by tools/make_template_thumbs.py.', '',
            '| Template | Subject | Attempts | Accepted seed | Result | Notes |', '|---|---|---|---|---|---|']
    passed = 0
    for tid, e in sorted(log['templates'].items()):
        res = e.get('result', 'pending')
        passed += res == 'pass'
        notes = '; '.join(f"seed {a['seed']}: {', '.join(a['reasons']) or 'ok'}" for a in e.get('attempts', []))
        if e.get('ocr'):
            notes += f"; OCR read '{e['ocr']}'"
        rows.append(f"| {tid} | {e.get('subject', '')} | {len(e.get('attempts', []))} | {e.get('seed', '')} | {res} | {notes} |")
    rows += ['', f"**{passed} of {len(log['templates'])} pass.** Distinct subjects: {len({e.get('subject') for e in log['templates'].values()})}."]
    LOG_MD.write_text('\n'.join(rows) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default=''); ap.add_argument('--seeds', type=int, default=6)
    ap.add_argument('--no-refine', action='store_true')
    ap.add_argument('--hires-denoise', type=float, default=0.3, help='lower keeps the refine from inventing text')
    args = ap.parse_args()
    global HIRES_DENOISE
    HIRES_DENOISE = args.hires_denoise
    c = cfg()
    for key in ('flux_model', 'flux_encoder', 'flux_vae'):
        if not Path(c.get(key) or '').is_file():
            sys.exit(f'{key} not found; select it in Settings first.')
    THUMBS.mkdir(exist_ok=True); WORK.mkdir(parents=True, exist_ok=True)
    only = {s for s in args.only.split(',') if s}
    templates = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(TEMPLATES.glob('*.json'))]
    templates = [t for t in templates if not only or t['id'] in only]
    log = json.loads(LOG_JSON.read_text(encoding='utf-8')) if LOG_JSON.is_file() else {'templates': {}}
    for t in templates:
        e = log['templates'].setdefault(t['id'], {})
        if only or e.get('result') != 'pass':
            log['templates'][t['id']] = {'subject': t['preview_subject'], 'attempts': [], 'prompt': template_prompt(t)[0]}
    pending = [t for t in templates if log['templates'][t['id']].get('result') != 'pass']
    print('templates to do:', len(pending), flush=True)
    # 1-3. Candidates and QA in rounds: FLUX for the round, then the VL model for the round.
    for rnd in range(args.seeds):
        todo = [t for t in pending if log['templates'][t['id']].get('result') not in ('pass', 'accepted')]
        if not todo:
            break
        seed = SEED0 + rnd * 7919
        for t in todo:
            w, h = native_size(t['aspect'])
            out = WORK / f"{t['id']}-s{seed}.png"
            if out.is_file() and out.stat().st_size > 10000:
                ok, secs, err = True, 0, ''  # rendered by an earlier, interrupted run with the same prompt and seed
            else:
                ok, secs, err = sd_cli(c, log['templates'][t['id']]['prompt'], w, h, seed, out)
            log['templates'][t['id']]['attempts'].append({'seed': seed, 'seconds': secs, 'file': out.name, 'reasons': [] if ok else [f'render failed: {err}']})
            print(f"round {rnd + 1} {t['id']} {w}x{h} {secs}s {'ok' if ok else 'FAILED'}", flush=True)
        write_log(log)
        vl = VL(c)
        try:
            for t in todo:
                a = log['templates'][t['id']]['attempts'][-1]
                if a['reasons']:
                    continue
                qa = parse_json(vl.ask(WORK / a['file'], QA_PROMPT.format(subject=t['preview_subject'], style=style_words(t))))
                a['qa'] = qa
                a['reasons'] = judge(t, qa)
                if not a['reasons']:
                    log['templates'][t['id']].update(result='accepted', seed=a['seed'])
                print(f"  QA {t['id']}: {'pass' if not a['reasons'] else a['reasons']}", flush=True)
        finally:
            vl.close()
        write_log(log)
    # 4-6. Refine the accepted seed to 2048 px, set text, read it back, encode.
    accepted = [t for t in pending if log['templates'][t['id']].get('result') == 'accepted']
    for t in accepted:
        e = log['templates'][t['id']]
        w, h = native_size(t['aspect'])
        scale = 2048 / max(w, h)
        hw, hh = int(w * scale) // 16 * 16, int(h * scale) // 16 * 16
        final = WORK / f"{t['id']}-final.png"
        if args.no_refine:
            final.write_bytes((WORK / f"{t['id']}-s{e['seed']}.png").read_bytes()); secs = 0
        else:
            ok, secs, err = sd_cli(c, e['prompt'], w, h, e['seed'], final, hires=(hw, hh))
            if not ok:
                e.update(result='fail', note=f'refine failed: {err}'); print('refine FAILED', t['id'], err, flush=True); continue
        e['refine_seconds'] = secs
        if t.get('text_layer') and t.get('preview_text'):
            apply_text_layer(str(final), t['preview_text'], place=t.get('text_place') or 'top', face=t.get('text_face') or 'sans')
        print(f"refined {t['id']} {hw}x{hh} {secs}s", flush=True)
        write_log(log)
    if accepted:
        vl = VL(c)
        try:
            for t in accepted:
                e = log['templates'][t['id']]
                final = WORK / f"{t['id']}-final.png"
                if not final.is_file() or e.get('result') == 'fail':
                    continue
                if t.get('text_layer') and t.get('preview_text'):
                    read = vl.ask(final, 'Read all the text in this image exactly as written. Reply with the text only.', 60)
                    e['ocr'] = read
                    if norm_text(read) != norm_text(t['preview_text']):
                        e.update(result='fail', note='OCR mismatch'); continue
                else:
                    qa = parse_json(vl.ask(final, QA_PROMPT.format(subject=t['preview_subject'], style=style_words(t))))
                    e['final_qa'] = qa
                    bad = [r for r in judge(t, qa) if r.startswith(('text', 'faces', 'defects'))]
                    if bad:
                        e.update(result='fail', note='after refine: ' + ', '.join(bad)); continue
                e['bytes'] = encode(final, t['id'])
                e['result'] = 'pass'
                print('PASS', t['id'], e['bytes'], flush=True)
        finally:
            vl.close()
    for t in pending:
        if log['templates'][t['id']].get('result') not in ('pass',):
            log['templates'][t['id']].setdefault('result', 'fail')
            if log['templates'][t['id']]['result'] == 'accepted':
                log['templates'][t['id']]['result'] = 'fail'
    write_log(log)
    print('done:', sum(e.get('result') == 'pass' for e in log['templates'].values()), 'of', len(log['templates']), flush=True)


if __name__ == '__main__':
    main()
