"""Browse Hugging Face for models this PC can run (Models > Discover).

Only public listings are read: the search words, a page of results and the file list of one model. Nothing about this PC
or its chats is sent; whether a model fits is worked out here from its published size. A file can be downloaded only
after `files` has read its size and SHA-256 from Hugging Face itself, so the page can name a file but never its address."""
from __future__ import annotations

import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlencode

import model_library as ml

API = 'https://huggingface.co/api/models'
# The default lists come from publishers that convert the original models unchanged; a typed search covers everyone.
PUBLISHERS = ('unsloth', 'ggml-org', 'bartowski')
ALTERED = re.compile(r'uncensored|abliterat|heretic|jailbreak', re.I)
ADULT = re.compile(r'porn|nsfw|hentai|erotic|nude|lewd|sex|\berp\b', re.I)      # never listed
QUANT = re.compile(r'(?:^|[-_.])((?:UD-)?(?:I?Q\d(?:_[A-Z0-9]+)*|BF16|F16|F32|MXFP4))$', re.I)
CHAT_TASKS = (None, '', 'text-generation', 'image-text-to-text', 'any-to-any', 'text2text-generation')
SORTS = {'trending': 'trendingScore', 'downloads': 'downloads', 'new': 'lastModified'}
REPO = re.compile(r'^[A-Za-z0-9][\w.-]{0,95}/[A-Za-z0-9][\w.-]{0,95}$')
LIMIT = 8 * 1024 ** 2
# Picture models the app's image engine is set up for, and the catalog entry that brings their other parts.
IMAGE_FAMILIES = ((re.compile(r'flux[._-]?2[._-]klein[._-](?:base[._-])?4b', re.I), 'flux2-klein-4b'),
                  (re.compile(r'flux[._-]?2[._-]klein[._-](?:base[._-])?9b', re.I), 'flux2-klein-9b'),
                  (re.compile(r'z[._-]image', re.I), 'z-image-turbo'))
_listed = {}
_lock = threading.Lock()


def _get(url, connect=None):
    response, conn = ml._open_download(url, 0, connect, label='Model search')
    try:
        raw = response.read(LIMIT + 1)
    finally:
        conn.close()
    if len(raw) > LIMIT:
        raise RuntimeError('Hugging Face sent an unexpectedly large answer.')
    return json.loads(raw.decode('utf-8'))


def _refuse_offline():
    # The running program itself: in the built app it is __main__, and "import app" would load all of it a second time.
    app = sys.modules.get('app') or sys.modules['__main__']
    if app.internet_blocked(app.load_config()):
        raise ValueError(app.INTERNET_NEVER_TEXT)


def image_family(repo):
    return next((entry for pattern, entry in IMAGE_FAMILIES if pattern.search(repo.split('/')[-1])), None)


def _title(repo):
    return re.sub(r'[-_](?:i1-)?gguf$', '', repo.split('/')[-1], flags=re.I)


def _active(name):
    """Billions of active weights of a mixture of experts, when the name says so (35B-A3B)."""
    found = re.search(r'-A(\d+(?:\.\d+)?)B\b', name, re.I)
    return float(found.group(1)) if found else None


def _result(row, tier):
    repo, gguf = str(row.get('id') or ''), row.get('gguf') or {}
    params, architecture = gguf.get('total') or 0, str(gguf.get('architecture') or '')
    tags = [str(t) for t in row.get('tags') or []]
    image = image_family(repo)
    if image:
        entry = ml.catalog_entry(image)
        kind, usable, size = 'image', True, entry['bytes']
        fit = ml.fit_for(entry, tier)
    else:
        tag = row.get('pipeline_tag')
        kind = 'image' if tag in ('text-to-image', 'image-to-image') else 'chat' if tag in CHAT_TASKS else 'other'
        usable = kind == 'chat' and bool(gguf.get('chat_template')) and architecture in (ml.CHAT_ARCHITECTURES | ml.KNOWN_FAMILIES) and ml.engine_knows(architecture)
        # A 4-bit file takes about 0.6 bytes per weight: good enough to sort by; the file list has the exact sizes.
        size = round(params * 0.6)
        fit = ml.fit_for({'kind': 'chat', 'bytes': size, 'active': _active(repo)}, tier) if usable and size else None
    caps = ['image'] if kind == 'image' else ['chat'] + (['vision'] if row.get('pipeline_tag') == 'image-text-to-text' else []) + (
        ['coding'] if re.search(r'cod(?:e|er)\b', repo, re.I) else [])
    licence = next((t[8:] for t in tags if t.startswith('license:')), '')
    return {'repo': repo, 'name': _title(repo), 'publisher': repo.split('/')[0], 'kind': kind, 'params': params, 'context': gguf.get('context_length'),
            'downloads': row.get('downloads') or 0, 'likes': row.get('likes') or 0, 'updated': str(row.get('lastModified') or '')[:10], 'approxBytes': size,
            'fit': fit, 'caps': caps, 'license': licence, 'usable': usable, 'gated': bool(row.get('gated')),
            'reason': '' if usable else 'The image engine does not support this model' if kind == 'image' else 'Not a chat model this version can run'}


def search(args, tier, connect=None):
    """One page of results. kind: chat or image; sort: trending, downloads or new; fits: only what this PC can run."""
    _refuse_offline()
    words = ' '.join(str(args.get('query') or '').split())[:80]
    kind = 'image' if args.get('kind') == 'image' else 'chat'
    sort = SORTS.get(str(args.get('sort') or ''), 'trendingScore')
    common = [('filter', 'gguf'), ('sort', sort), ('direction', '-1'), ('limit', '60' if words else '40')]
    common += [('expand[]', field) for field in ('gguf', 'downloads', 'likes', 'lastModified', 'pipeline_tag', 'gated', 'tags')]
    if kind == 'image':
        # Two families are supported, so ask for those by name instead of paging through everything else.
        queries = [[('search', f'{term} {words}'.strip())] for term in ('FLUX.2-klein', 'Z-Image')]
    else:
        queries = [[('search', words)]] if words else [[('author', name)] for name in PUBLISHERS]
    with ThreadPoolExecutor(4) as pool:
        pages = list(pool.map(lambda q: _get(API + '?' + urlencode(q + common), connect), queries))
    seen, rows = set(), []
    for row in (r for page in pages for r in page if isinstance(r, dict)):
        repo = str(row.get('id') or '')
        # The default lists leave out altered models; they appear when the search words ask for them.
        if not REPO.match(repo) or repo in seen or ADULT.search(repo) or (ALTERED.search(repo) and not ALTERED.search(words)):
            continue
        seen.add(repo)
        rows.append((row.get(sort) if sort != 'lastModified' else str(row.get(sort) or ''), _result(row, tier)))
    if not words and kind == 'chat':
        rows.sort(key=lambda item: item[0] or (0 if sort != 'lastModified' else ''), reverse=True)
    found = [r for _, r in rows if r['kind'] == kind]
    hidden = 0
    if args.get('fits', True):
        kept = [r for r in found if r['usable'] and r['fit'] and r['fit']['level'] != 'too-large']
        hidden, found = len(found) - len(kept), kept
    if not words and kind == 'chat':
        # The same model from several publishers: the first (most used) is enough when only browsing.
        names, unique = set(), []
        for r in found:
            key = re.sub(r'[^a-z0-9]', '', re.sub(r'^(?:nvidia|google|meta|openai|qwen|mistralai|microsoft)[_-]', '', r['name'].lower()))
            if key not in names:
                names.add(key)
                unique.append(r)
        found = unique
    return {'results': found[:60], 'hidden': hidden, 'query': words, 'kind': kind}


def _quant(name):
    found = QUANT.search(re.sub(r'\.gguf$', '', name.split('/')[-1], flags=re.I))
    return found.group(1).upper() if found else ''


def files(args, tier, connect=None):
    """The downloadable versions of one model, each with its exact size and how it would run here."""
    _refuse_offline()
    repo = str(args.get('repo') or '')
    if not REPO.match(repo):
        raise ValueError('This is not a Hugging Face model name.')
    info = _get(f'{API}/{quote(repo)}?blobs=true', connect)
    if info.get('gated'):
        raise ValueError('This publisher asks you to sign in and accept terms on Hugging Face first. Download the file there, then use “Add a model file”.')
    family = image_family(repo)
    gguf = info.get('gguf') or {}
    rows, projectors = [], []
    for item in info.get('siblings') or []:
        name, size, sha = str(item.get('rfilename') or ''), item.get('size'), (item.get('lfs') or {}).get('sha256')
        if not name.lower().endswith('.gguf') or not isinstance(size, int) or not re.fullmatch(r'[0-9a-f]{64}', str(sha or '')) or '..' in name:
            continue
        base = name.split('/')[-1]
        spec = {'file': base, 'url': f'{ml.HF}{repo}/resolve/main/{quote(name)}', 'bytes': size, 'sha256': sha}
        if base.lower().startswith('mmproj'):
            projectors.append(spec)
        elif not re.search(r'-\d{5}-of-\d{5}\.gguf$|imatrix|^(?:dflash|mtp|draft)', base, re.I) and _quant(base):
            entry = {'kind': 'image' if family else 'chat', 'bytes': size, 'active': _active(repo)}
            if family:
                entry.update(ram=ml.catalog_entry(family)['ram'], vram=ml.catalog_entry(family)['vram'])
            rows.append({**spec, 'quant': _quant(base), 'fit': ml.fit_for(entry, tier)})
    rows.sort(key=lambda r: r['bytes'])
    projector = min((p for p in projectors if 'bf16' not in p['file'].lower() and 'f32' not in p['file'].lower()), key=lambda p: p['bytes'], default=None)
    if projector is None and projectors:
        projector = projectors[0]
    best = _best(rows)
    root = ml.models_root()
    folder = root / ml.KIND_FOLDER['image' if family else 'chat']
    extras = [x for x in ml.extra_entries(ml.catalog_entry(family)) if not ml.extra_installed(x, root)] if family else []
    with _lock:
        _listed[repo] = {'family': family, 'projector': projector, 'rows': {r['file']: r for r in rows}, 'extras': extras}
    architecture = str(gguf.get('architecture') or '')
    usable = bool(family) or (architecture in (ml.CHAT_ARCHITECTURES | ml.KNOWN_FAMILIES) and ml.engine_knows(architecture) and bool(gguf.get('chat_template')))
    return {'repo': repo, 'name': _title(repo), 'usable': usable, 'vision': bool(projector) and not family,
            'extraBytes': sum(x['bytes'] for x in extras) if family else projector['bytes'] if projector else 0,
            'extraNames': [x['role'] for x in extras] if family else ['vision part'] if projector else [],
            'versions': [{**{k: r[k] for k in ('file', 'bytes', 'quant', 'fit')}, 'recommended': r is best, 'installed': (folder / r['file']).is_file()} for r in rows]}


def _best(rows):
    """The version to offer first: the best quality that still runs fully on the graphics card, Q4_K_M upwards; else the
    usual Q4_K_M if it runs at all; else the largest that does."""
    runs = [r for r in rows if r['fit'] and r['fit']['level'] != 'too-large' and not re.search(r'F16|F32', r['quant'])]
    fast = [r for r in runs if r['fit']['level'] == 'gpu' and re.search(r'Q[4-6]_K|MXFP4', r['quant'])]
    middle = [r for r in runs if re.search(r'Q4_K_M|MXFP4', r['quant'])]
    return (fast or middle or runs or [None])[-1]


def job_for(repo, name):
    """What download_manager needs for one listed file, with the parts it cannot run without."""
    with _lock:
        listed = _listed.get(repo)
    row = (listed or {}).get('rows', {}).get(name)
    if not row:
        raise ValueError('Open this model in the list again, then choose a version.')
    keep = ('file', 'url', 'bytes', 'sha256')
    if listed['family']:
        return {'key': f'{repo}/{name}', 'name': f"{_title(repo)} {row['quant']}", 'kind': 'image', 'source': 'huggingface.co', 'use': listed['family'],
                'files': [{**{k: row[k] for k in keep}, 'folder': 'Image'}] + [{**{k: x[k] for k in keep}, 'folder': 'Image'} for x in listed['extras']]}
    rows = [{**{k: row[k] for k in keep}, 'folder': 'Chat'}]
    if listed['projector']:
        stem = re.sub(r'[-_.](?:UD-)?(?:I?Q\d\w*|BF16|F16|MXFP4)$', '', name[:-5], flags=re.I)
        projector = {**{k: listed['projector'][k] for k in keep}, 'file': f'mmproj-{stem}-F16.gguf', 'folder': 'Chat'}
        rows.append(projector)
    return {'key': f'{repo}/{name}', 'name': f"{_title(repo)} {row['quant']}", 'kind': 'chat', 'source': 'huggingface.co', 'use': '', 'files': rows}
