"""Ollama and LM Studio models are found and used in place, never copied (owner 2026-12-14)."""
import hashlib
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

import external_models as ext
from model_inspection import looks_like_gguf
from model_library import ModelLibrary

try:
    from test_model_inspection import fixture
except ModuleNotFoundError:
    from tests.test_model_inspection import fixture

ROOT = Path(__file__).resolve().parents[1]


def gguf(architecture='qwen3', name='Synthetic model'):
    return fixture([('general.architecture', 8, architecture), ('general.name', 8, name), ('split.count', 4, 1),
                    ('tokenizer.ggml.model', 8, 'test'), ('tokenizer.chat_template', 8, '{{ messages }}')])


class FoundWhereTheyAre(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        # Ollama: manifests/<registry>/<namespace>/<model>/<tag> -> blobs/sha256-<hex>
        self.ollama = self.root / 'ollama'
        weights, projector = gguf('llama', 'Llama 3.2 3B'), gguf('clip', 'projector')
        self.blobs = {}
        for label, data in (('model', weights), ('projector', projector)):
            digest = hashlib.sha256(data).hexdigest()
            path = self.ollama / 'blobs' / f'sha256-{digest}'
            path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
            self.blobs[label] = (digest, path, len(data))
        layers = [{'mediaType': ext.MODEL_LAYER, 'digest': 'sha256:' + self.blobs['model'][0], 'size': self.blobs['model'][2]},
                  {'mediaType': ext.PROJECTOR_LAYER, 'digest': 'sha256:' + self.blobs['projector'][0], 'size': 1},
                  {'mediaType': 'application/vnd.ollama.image.template', 'digest': 'sha256:' + '0' * 64, 'size': 1}]
        for registry, *rest in (('registry.ollama.ai', 'library', 'llama3.2', '3b'), ('hf.co', 'bartowski', 'Qwen3-GGUF', 'Q4_K_M')):
            manifest = self.ollama / 'manifests' / registry / Path(*rest)
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(json.dumps({'schemaVersion': 2, 'layers': layers}), encoding='utf-8')
        broken = self.ollama / 'manifests' / 'registry.ollama.ai' / 'library' / 'gone' / 'latest'
        broken.parent.mkdir(parents=True); broken.write_text(json.dumps({'layers': [{'mediaType': ext.MODEL_LAYER, 'digest': 'sha256:' + 'f' * 64}]}))
        (self.ollama / 'manifests' / 'registry.ollama.ai' / 'library' / 'junk').mkdir()
        (self.ollama / 'manifests' / 'registry.ollama.ai' / 'library' / 'junk' / 'x').write_text('not json')
        # LM Studio: <publisher>/<model>/<file>.gguf, with an mmproj beside it
        self.lms = self.root / 'lmstudio'
        folder = self.lms / 'Qwen' / 'Qwen3-VL-8B-GGUF'; folder.mkdir(parents=True)
        (folder / 'Qwen3VL-8B-Q4_K_M.gguf').write_bytes(gguf('qwen3vl'))
        (folder / 'mmproj-Qwen3VL-8B-F16.gguf').write_bytes(gguf('clip'))
        pictures = self.lms / 'unsloth' / 'FLUX.2-klein-4B-GGUF'; pictures.mkdir(parents=True)
        (pictures / 'flux-2-klein-4b-Q4_K_S.gguf').write_bytes(gguf('flux'))
        (self.lms / 'notes.gguf').write_bytes(b'not a gguf at all')
        self.files_before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def test_ollama_manifests_name_their_weight_blobs(self):
        rows = {r['name']: r for r in ext.scan_ollama(self.ollama)}
        self.assertEqual(set(rows), {'llama3.2:3b', 'hf.co/bartowski/Qwen3-GGUF:Q4_K_M'})
        self.assertEqual(rows['llama3.2:3b']['path'], str(self.blobs['model'][1]))
        self.assertEqual(rows['llama3.2:3b']['projector'], str(self.blobs['projector'][1]))
        self.assertTrue(looks_like_gguf(rows['llama3.2:3b']['path']))
        self.assertFalse(looks_like_gguf(self.root / ('sha256-' + 'a' * 64)))  # only inside a blobs folder

    def test_lm_studio_files_and_their_projector(self):
        rows = {r['name']: r for r in ext.scan_lmstudio([self.lms])}
        self.assertEqual(set(rows), {'Qwen/Qwen3-VL-8B-GGUF/Qwen3VL-8B-Q4_K_M', 'unsloth/FLUX.2-klein-4B-GGUF/flux-2-klein-4b-Q4_K_S'})
        self.assertTrue(rows['Qwen/Qwen3-VL-8B-GGUF/Qwen3VL-8B-Q4_K_M']['projector'].endswith('mmproj-Qwen3VL-8B-F16.gguf'))

    def test_scan_marks_picture_models_and_what_is_already_added(self):
        blob = str(self.blobs['model'][1])
        found = ext.scan([blob], ollama=self.ollama, lmstudio=[self.lms])
        rows = {r['name']: r for r in found['models']}
        self.assertEqual(len(found['models']), 3)  # one Ollama blob behind two tags is listed once
        self.assertTrue(next(r for r in found['models'] if r['path'] == blob)['added'])
        self.assertEqual(rows['unsloth/FLUX.2-klein-4B-GGUF/flux-2-klein-4b-Q4_K_S']['kind'], 'picture')
        self.assertEqual(rows['Qwen/Qwen3-VL-8B-GGUF/Qwen3VL-8B-Q4_K_M']['architecture'], 'qwen3vl')

    def test_nothing_in_their_folders_changes(self):
        ext.scan(ollama=self.ollama, lmstudio=[self.lms])
        after = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(after, self.files_before)

    def test_an_ollama_blob_is_referenced_in_place(self):
        con = sqlite3.connect(self.root / 'test.db', check_same_thread=False); self.addCleanup(con.close)
        con.execute('CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,updated REAL)')
        con.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY,chat_id TEXT,role TEXT,content TEXT,created REAL)'); con.commit()
        library = ModelLibrary(SimpleNamespace(con=con, lock=threading.RLock(), directory=self.root))
        blob = str(self.blobs['model'][1])
        result = library.import_file(blob, source={'app': 'Ollama', 'name': 'llama3.2:3b'})
        self.assertFalse(result['weightsCopied'])
        row = library.list()[0]
        self.assertEqual((row['path'], row['sourceApp'], row['sourceName'], row['fileState']), (blob, 'Ollama', 'llama3.2:3b', 'present'))
        self.assertEqual(len(list(self.root.rglob('sha256-*'))), 2)  # still only Ollama's own two blobs
        from unittest.mock import patch
        with patch.object(ext, 'ollama_root', return_value=self.ollama), patch.object(ext, 'lmstudio_roots', return_value=[self.lms]):
            listed = library.action({'operation': 'externalScan'}, None, None, None)['models']
        self.assertTrue(next(r for r in listed if r['path'] == blob)['added'])
        with self.assertRaises(ValueError):
            library.import_file(str(self.lms / 'notes.txt'))

    def test_default_folders(self):
        home = Path('C:/Users/someone')
        self.assertEqual(ext.ollama_root({}, home), home / '.ollama' / 'models')
        self.assertEqual(ext.ollama_root({'OLLAMA_MODELS': 'D:/ollama'}, home), Path('D:/ollama'))
        self.assertEqual(ext.lmstudio_roots(home)[:2], [home / '.lmstudio' / 'models', home / '.cache' / 'lm-studio' / 'models'])

    def test_the_scan_is_a_read_and_the_page_offers_it(self):
        app = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn("args.get('operation') in {'list','hardware','externalScan'}", app)
        page = (ROOT / 'frontend-source' / 'src' / 'models.jsx').read_text(encoding='utf-8')
        self.assertIn("run({operation:'externalScan'})", page)
        self.assertIn("run({operation:'import',path:m.path,sourceApp:m.source,sourceName:m.name})", page)


if __name__ == '__main__':
    unittest.main()
