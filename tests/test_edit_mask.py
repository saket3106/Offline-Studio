"""Image editor ▸ Select & edit: painted selections become FLUX inpaint masks (white = change, black = keep)."""
import base64, io, tempfile, unittest
from pathlib import Path

from PIL import Image, ImageDraw

from reference_workflow import fit_mask, save_edit_mask


def png_data_url(image):
    buffer = io.BytesIO(); image.save(buffer, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()


class EditMaskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)

    def painted(self, box=(10, 10, 40, 30), size=(100, 50)):
        image = Image.new('RGBA', size, (0, 0, 0, 255))
        ImageDraw.Draw(image).rectangle(box, fill=(255, 255, 255, 255))
        return image

    def test_selection_is_saved_as_a_binary_mask_with_its_coverage(self):
        path, covered = save_edit_mask(png_data_url(self.painted()), self.root / 'masks')
        with Image.open(path) as mask:
            self.assertEqual(mask.mode, 'L'); self.assertEqual(mask.size, (100, 50))
            self.assertEqual(mask.getpixel((20, 20)), 255); self.assertEqual(mask.getpixel((80, 45)), 0)
            self.assertEqual(set(mask.getdata()), {0, 255})
        self.assertAlmostEqual(covered, 31 * 21 / 5000, places=3)

    def test_feather_softens_the_edge(self):
        path, _ = save_edit_mask(png_data_url(self.painted()), self.root / 'masks', feather=4)
        with Image.open(path) as mask:
            self.assertTrue(0 < mask.getpixel((42, 20)) < 255)

    def test_empty_or_unreadable_selection_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Paint over'):
            save_edit_mask(png_data_url(Image.new('RGB', (100, 50))), self.root)
        for bad in ('', 'data:image/jpeg;base64,AAAA', 'data:image/png;base64,bm90IGEgcG5n'):
            with self.assertRaises(Exception):
                save_edit_mask(bad, self.root)

    def test_mask_is_scaled_to_the_edit_reference(self):
        path, _ = save_edit_mask(png_data_url(self.painted()), self.root / 'masks')
        reference = self.root / 'ref.png'; Image.new('RGB', (400, 200), 'grey').save(reference)
        fitted = fit_mask(path, reference, self.root / 'fitted')
        with Image.open(fitted) as mask:
            self.assertEqual(mask.size, (400, 200))
            self.assertEqual(mask.getpixel((100, 80)), 255); self.assertEqual(mask.getpixel((350, 180)), 0)
        self.assertEqual(fit_mask(path, reference, self.root / 'fitted'), fitted)  # reused, not rewritten

    def test_edit_command_passes_the_mask_with_the_init_image(self):
        source = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')
        block = source[source.index("mask=getattr(self,'config_overrides',{}).get('flux_mask')"):][:600]
        self.assertIn("'--mask'", block); self.assertIn("'-i'", block)
        self.assertIn('def editImageRegion(self,image_id,prompt,mask_data_url,feather)', source)

    def test_whole_image_edit_keeps_the_source_canvas(self):
        source = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')
        self.assertIn("mode not in ('same','new','reference','edit')", source)
        self.assertIn("if keep_canvas:self.backend.variation_resolution=self._source_canvas(image['path'])", source)
        self.assertEqual(source.count("self._source_canvas(image['path'])"), 2)  # whole-image and region edits
        ui = (Path(__file__).resolve().parents[1] / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('"imageVariation",image.id,request.prompt,"edit"', ui)



class EditChatTitleTests(unittest.TestCase):
    """Real app 2026-11-18: editor chats stayed "New chat", which the sidebar hides, until the next restart."""

    def test_new_edit_chat_is_named_from_the_request_and_renamed_chats_are_kept(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import app
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); root = Path(tmp.name)
        with patch.object(app, 'DB_PATH', root / 'db.sqlite3'), patch.object(app, 'DATA_DIR', root):
            store = app.Store()
            try:
                refreshed = []
                backend = SimpleNamespace(store=store, current=store.new_chat(), refresh_history=lambda: refreshed.append(1))
                bridge = SimpleNamespace(backend=backend)
                store.add(backend.current, 'user', 'a flock of white seagulls in the sky')
                app.DesktopBridge._name_new_chat(bridge, 'a flock of white seagulls in the sky')
                title = store.con.execute('SELECT title FROM chats WHERE id=?', (backend.current,)).fetchone()[0]
                self.assertNotEqual(title, 'New chat'); self.assertTrue(title.strip()); self.assertEqual(refreshed, [1])
                store.title(backend.current, 'My lighthouse')
                app.DesktopBridge._name_new_chat(bridge, 'something else')
                self.assertEqual(store.con.execute('SELECT title FROM chats WHERE id=?', (backend.current,)).fetchone()[0], 'My lighthouse')
            finally:
                store.con.close()


if __name__ == '__main__':
    unittest.main()
