"""PDF editor (2026-12-14): style-matched replacement on digital and scanned pages, pictures and signatures in boxes,
flat and scanned forms, the editor pane's versions, and no network. Scanned cases need Models\\OCR (skipped without)."""
import hashlib
import json
import shutil
import socket
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pymupdf
from PIL import Image, ImageDraw

import document_tools as dt
import pdf_editor as pe
import pdf_ocr

ROOT = Path(__file__).resolve().parents[1]
CREAM = (0.96, 0.93, 0.84)
OCR = unittest.skipUnless(pdf_ocr.available(), "OCR models (Models\\OCR) are not installed")


def _scan(source: Path, target: Path, dpi: int = 150) -> Path:
    """An image-only copy of a PDF: every page becomes a picture, no text layer."""
    out = pymupdf.open()
    with pymupdf.open(source) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            new.insert_image(new.rect, stream=pix.tobytes("png"))
    out.save(target)
    out.close()
    return target


def _ocr_text(path: Path, page: int = 0) -> str:
    with pymupdf.open(path) as doc:
        return " ".join(line["text"] for line in pdf_ocr.ocr_page(doc[page]))


def _text(path, page: int = 0) -> str:
    with pymupdf.open(path) as doc:
        return doc[page].get_text()


def _pixel(path: Path, x: float, y: float, page: int = 0) -> tuple:
    with pymupdf.open(path) as doc:
        pix = doc[page].get_pixmap(dpi=72, alpha=False)
        return pix.pixel(int(x), int(y))[:3]


class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="pdfedit_"))
        cls.readme = (ROOT / "README.md").read_bytes() if (ROOT / "README.md").is_file() else b""
        d = cls.dir
        doc = pymupdf.open()
        p = doc.new_page()
        p.draw_rect(p.rect, color=None, fill=CREAM)
        p.insert_text((72, 100), "Name: Rahul Sharma", fontsize=14, fontname="hebo", color=(0.1, 0.1, 0.35))
        p.insert_text((72, 140), "Father: Mohan Lal Gupta", fontsize=12, fontname="helv")
        p.insert_text((72, 180), "Date: 12/03/2024  City: Pune", fontsize=11)
        doc.save(d / "letter.pdf")
        doc.close()
        _scan(d / "letter.pdf", d / "letter_scan.pdf")
        doc = pymupdf.open()
        p = doc.new_page()
        p.insert_text((72, 80), "APPLICATION FORM", fontsize=16, fontname="hebo")
        p.insert_text((72, 130), "Full Name:", fontsize=11)
        p.draw_line((135, 132), (380, 132), width=0.8)
        p.insert_text((72, 165), "Date of Birth:", fontsize=11)
        p.draw_line((150, 167), (380, 167), width=0.8)
        p.insert_text((72, 200), "Address:", fontsize=11)
        p.draw_line((122, 202), (380, 202), width=0.8)
        p.insert_text((72, 235), "Mobile:", fontsize=11)
        p.insert_text((250, 235), "Email:", fontsize=11)
        p.draw_rect(pymupdf.Rect(420, 100, 520, 228), width=1)
        p.insert_text((440, 240), "Photo", fontsize=9)
        p.draw_rect(pymupdf.Rect(72, 262, 84, 274), width=0.8)
        p.insert_text((90, 272), "I agree to the terms", fontsize=11)
        p.draw_rect(pymupdf.Rect(380, 700, 540, 750), width=0.8)
        p.insert_text((420, 765), "Signature", fontsize=9)
        doc.save(d / "form.pdf")
        doc.close()
        _scan(d / "form.pdf", d / "form_scan.pdf")
        photo = Image.new("RGB", (350, 450), (70, 120, 200))
        ImageDraw.Draw(photo).ellipse((100, 80, 250, 250), fill=(240, 200, 170))
        photo.save(d / "photo.jpg")
        sign = Image.new("RGB", (600, 200), (255, 255, 255))
        ImageDraw.Draw(sign).line([(30, 150), (150, 40), (250, 160), (380, 50), (560, 140)], fill=(10, 20, 90), width=9)
        sign.save(d / "signature.jpg")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)
        now = (ROOT / "README.md").read_bytes() if (ROOT / "README.md").is_file() else b""
        assert now == cls.readme, "README.md changed during the PDF editor tests"

    def copy(self, name: str) -> Path:
        out = self.dir / f"{Path(name).stem}_{time.time_ns()}.pdf"
        shutil.copy2(self.dir / name, out)
        return out


class DigitalText(Fixtures):
    def test_replacement_keeps_font_weight_size_and_colour_and_the_original(self):
        before = hashlib.sha256((self.dir / "letter.pdf").read_bytes()).hexdigest()
        out, summary = dt.apply_document_operations(self.dir / "letter.pdf", [{"type": "replace", "find": "Rahul Sharma", "replace": "Priya Verma"}],
                                                    output_dir=self.dir / "out")
        self.assertIn("Priya Verma", summary)
        with pymupdf.open(out) as doc:
            spans = [s for b in doc[0].get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"]]
        new = next(s for s in spans if "Priya Verma" in s["text"])
        self.assertTrue(new["flags"] & 16 or "Bold" in new["font"])
        self.assertAlmostEqual(new["size"], 14, delta=0.2)
        self.assertEqual(new["color"], 0x1A1A59)
        self.assertFalse(any("Rahul" in s["text"] for s in spans))
        self.assertEqual(before, hashlib.sha256((self.dir / "letter.pdf").read_bytes()).hexdigest())

    def test_a_click_changes_only_that_occurrence(self):
        doc = pymupdf.open()
        p = doc.new_page()
        p.insert_text((72, 100), "Owner: Asha", fontsize=12)
        p.insert_text((72, 140), "Witness: Asha", fontsize=12)
        path = self.dir / "twice.pdf"
        doc.save(path)
        doc.close()
        with pymupdf.open(path) as doc:
            hit = doc[0].search_for("Asha")[1]
        self.assertEqual(dt._replace_pdf(path, "Asha", "Meera", only=(0, hit)), 1)
        text = _text(path)
        self.assertIn("Owner: Asha", text)
        self.assertIn("Witness: Meera", text)


@OCR
class ScannedText(Fixtures):
    def test_ocr_reads_word_boxes_on_an_image_only_page(self):
        with pymupdf.open(self.dir / "letter_scan.pdf") as doc:
            self.assertFalse(doc[0].get_text().strip())
            self.assertTrue(pe.scan_like(doc[0]))
            lines = pdf_ocr.ocr_page(doc[0])
        name = next(w for l in lines for w in l["words"] if w["text"] == "Rahul")
        self.assertLess(abs(name["rect"].x0 - 119.5), 3)
        self.assertLess(abs(name["rect"].y1 - 100), 3)

    def test_name_date_and_place_replaced_in_place_and_read_back(self):
        out = self.copy("letter_scan.pdf")
        for find, new in [("Rahul Sharma", "Priya Verma"), ("Mohan Lal Gupta", "Suresh Kumar"), ("12/03/2024", "15/08/2025"), ("Pune", "Nagpur")]:
            self.assertEqual(pe.edit_scanned(out, find, new), 1, find)
        text = _ocr_text(out)
        for word in ("Priya Verma", "Suresh Kumar", "15/08/2025", "Nagpur"):
            self.assertIn(word, text)
        for word in ("Rahul", "Mohan", "12/03/2024", "Pune"):
            self.assertNotIn(word, text)
        with pymupdf.open(out) as doc:
            spans = {s["text"]: s for b in doc[0].get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"]}
        self.assertIn("Bold", spans["Priya Verma"]["font"])
        self.assertNotIn("Bold", spans["Suresh Kumar"]["font"])
        self.assertAlmostEqual(spans["Priya Verma"]["size"], 14, delta=0.8)
        self.assertAlmostEqual(spans["Suresh Kumar"]["size"], 12, delta=0.8)
        ink = spans["Priya Verma"]["color"]
        self.assertLess(((ink >> 16) & 255, (ink >> 8) & 255, ink & 255)[0], 80)

    def test_the_patch_matches_cream_paper_not_white(self):
        out = self.copy("letter_scan.pdf")
        pe.edit_scanned(out, "Mohan Lal Gupta", "Ram")
        # Where "Lal Gupta" was is now empty paper: it must be the scan's cream, not #FFFFFF.
        r, g, b = _pixel(out, 200, 136)
        cream = tuple(int(c * 255) for c in CREAM)
        self.assertLessEqual(max(abs(r - cream[0]), abs(g - cream[1]), abs(b - cream[2])), 6, (r, g, b))

    def test_chat_edits_on_a_scan_go_through_the_normal_command(self):
        out, summary = dt.apply_document_operations(self.dir / "letter_scan.pdf", [{"type": "replace", "find": "Rahul Sharma", "replace": "Priya Verma"}],
                                                    output_dir=self.dir / "out")
        self.assertIn("Priya Verma", summary)
        out, summary = dt.apply_document_operations(self.dir / "letter_scan.pdf", [{"type": "redact", "find": "12/03/2024"}], output_dir=self.dir / "out")
        self.assertNotIn("12/03/2024", _ocr_text(Path(out)))
        self.assertEqual(_pixel(Path(out), 130, 176), (0, 0, 0))

    def test_a_hindi_name_is_written_on_a_scan(self):
        out = self.copy("letter_scan.pdf")
        self.assertEqual(pe.edit_scanned(out, "Rahul Sharma", "प्रिया वर्मा"), 1)
        with pymupdf.open(out) as doc:
            text = doc[0].get_text()
            self.assertIn("प्रिया", text.replace("‍", ""))
            words = doc[0].get_text("words")
        hindi = [w for w in words if "प्रिया" in w[4]]
        self.assertTrue(hindi and hindi[0][0] < 125 and 85 < hindi[0][3] < 112, hindi)
        self.assertNotIn("Rahul", _ocr_text(out))

    def test_a_longer_name_shrinks_to_its_room_and_an_impossible_one_is_refused(self):
        out = self.copy("letter_scan.pdf")
        self.assertEqual(pe.edit_scanned(out, "Pune", "Thiruvananthapuram"), 1)  # end of line: room to the margin
        with self.assertRaises(ValueError):
            pe.edit_scanned(self.copy("letter_scan.pdf"), "12/03/2024", "the twelfth of March two thousand twenty four")


class Pictures(Fixtures):
    def check_inside(self, placed, box, ratio):
        r = pymupdf.Rect(placed)
        self.assertTrue(box.contains(r), (placed, box))
        self.assertAlmostEqual(r.width / r.height, ratio, delta=0.03)

    def test_photo_and_signature_go_into_their_boxes_on_a_digital_form(self):
        out = self.copy("form.pdf")
        _, text, placed = pe.place_image(out, self.dir / "photo.jpg", 1, "box", "photo")
        self.assertIn("inside the box", text)
        self.check_inside(placed, pymupdf.Rect(420, 100, 520, 228), 350 / 450)
        _, _, placed = pe.place_image(out, self.dir / "signature.jpg", 1, "box", "signature")
        self.check_inside(placed, pymupdf.Rect(380, 700, 540, 750), 3.0)

    @OCR
    def test_boxes_are_found_on_a_scanned_form_too(self):
        out = self.copy("form_scan.pdf")
        _, _, placed = pe.place_image(out, self.dir / "photo.jpg", 1, "box", "photo")
        self.check_inside(placed, pymupdf.Rect(418, 98, 522, 230), 350 / 450)
        _, _, placed = pe.place_image(out, self.dir / "signature.jpg", 1, "box", "signature")
        self.check_inside(placed, pymupdf.Rect(378, 698, 542, 752), 3.0)

    def test_a_signature_on_white_paper_is_cut_out(self):
        data, ratio = pe._image_bytes(self.dir / "signature.jpg", cut_out=True)
        picture = Image.open(__import__("io").BytesIO(data))
        self.assertEqual(picture.mode, "RGBA")
        alpha = np.asarray(picture.getchannel("A"))
        self.assertEqual(alpha[5, 5], 0)  # the paper
        self.assertGreater(alpha.max(), 240)  # the ink
        self.assertAlmostEqual(ratio, 3.0, places=2)

    def test_named_places_stay_on_the_page(self):
        out = self.copy("letter.pdf")
        _, text, placed = pe.place_image(out, self.dir / "signature.jpg", 1, "bottom right", "signature")
        r, page = pymupdf.Rect(placed), pymupdf.Rect(0, 0, 595, 842)  # A4
        self.assertTrue(r.x1 <= page.x1 - 30 and r.y1 <= page.y1 - 30 and r.x0 > page.x1 / 2 and r.y0 > page.y1 * 0.75, placed)
        _, _, placed = pe.place_image(out, self.dir / "photo.jpg", 1, "top left", "photo")
        self.assertTrue(pymupdf.Rect(placed).x0 < 60 and pymupdf.Rect(placed).y0 < 60)
        with pymupdf.open(out) as doc:
            self.assertEqual(len(doc[0].get_images()), 2)

    def test_chat_commands_for_pictures(self):
        sig, photo = str(self.dir / "signature.jpg"), str(self.dir / "photo.jpg")
        c = pe.place_command("Add signature.jpg at the bottom right of page 2", [sig], 3)
        self.assertEqual((c["page"], c["where"], c["kind"]), (2, "bottom right", "signature"))
        c = pe.place_command("place my photo inside the photo box", [photo], 1)
        self.assertEqual((c["where"], c["kind"]), ("box", "photo"))
        self.assertIsNone(pe.place_command("replace image 1 with this one", [photo], 1))
        self.assertIsNone(pe.place_command("add page numbers", [], 1))
        out, summary = dt.run_document_command(dt.parse_document_command("put the signature on the last page", self.dir / "letter.pdf", 1, [sig]),
                                               self.dir / "letter.pdf", self.dir / "out")
        self.assertIn("signature", summary)
        with pymupdf.open(out) as doc:
            self.assertEqual(len(doc[-1].get_images()), 1)


class FlatForms(Fixtures):
    PROMPT = ("Fill Full Name Priya Verma, Date of Birth 15/08/1995, Address 12 MG Road Pune, mobile 9876543210, "
              "email priya@example.com and tick I agree")

    def check(self, out: Path, scanned: bool):
        with pymupdf.open(out) as doc:
            words = doc[0].get_text("words")
        def at(text):
            return next(w for w in words if w[4] == text)
        name = at("Priya")
        self.assertTrue(135 <= name[0] <= 160 and abs(name[3] - 132) < 6, name)  # on the Full Name rule
        birth = at("15/08/1995")
        self.assertTrue(150 <= birth[0] <= 175 and abs(birth[3] - 167) < 6, birth)
        mobile, email = at("9876543210"), at("priya@example.com")
        self.assertTrue(110 < mobile[0] < 240 and email[0] > 280, (mobile, email))  # each beside its own label
        with pymupdf.open(out) as doc:  # the tick is ink inside the square
            self.assertGreater(pe._ink_share(doc[0], pymupdf.Rect(70, 260, 86, 276), dpi=144), 0.08)

    def test_a_flat_digital_form(self):
        command = dt.parse_document_command(self.PROMPT, self.dir / "form.pdf", 1)
        self.assertEqual(command["command"], "fill_flat")
        out, summary = dt.run_document_command(command, self.dir / "form.pdf", self.dir / "out")
        self.assertIn("Full Name: Priya Verma", summary)
        self.check(Path(out), False)

    @OCR
    def test_a_scanned_form_with_ocr_round_trip(self):
        command = dt.parse_document_command(self.PROMPT, self.dir / "form_scan.pdf", 1)
        self.assertEqual(command["command"], "fill_flat")
        out, summary = dt.run_document_command(command, self.dir / "form_scan.pdf", self.dir / "out")
        self.check(Path(out), True)
        text = _ocr_text(Path(out))
        for value in ("Priya Verma", "15/08/1995", "12 MG Road Pune", "9876543210"):
            self.assertIn(value, text)

    def test_instructions_are_not_read_as_values(self):
        command = dt.parse_document_command("redact the email and phone numbers", self.dir / "form.pdf", 1)
        self.assertNotEqual((command or {}).get("command"), "fill_flat")


class EditorSessions(Fixtures):
    def test_versions_undo_redo_and_the_original_is_never_written(self):
        source = self.copy("letter.pdf")
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        editor = pe.PdfEditor(self.dir / "sessions")
        state = editor.open(source)
        sid = state["id"]
        page = editor.page(sid, 1)
        self.assertTrue(Path(page["image"]).is_file())
        span = next(s for s in page["spans"] if "Rahul" in s["text"])
        state = editor.apply(sid, {"type": "edit_text", "page": 1, "old": "Rahul Sharma", "new": "Priya Verma", "rect": span["rect"]})
        self.assertEqual(state["at"], 1)
        state = editor.apply(sid, {"type": "rotate", "page": 1, "degrees": 90})
        self.assertEqual(state["pages"][0]["rotation"], 90)
        state = editor.apply(sid, {"type": "place_image", "page": 1, "image": str(self.dir / "signature.jpg"), "rect": [400, 600, 560, 660]})
        state = editor.apply(sid, {"type": "merge", "paths": [str(self.dir / "form.pdf")]})
        self.assertEqual(len(state["pages"]), 2)
        state = editor.apply(sid, {"type": "move_page", "page": 2, "to": 1})
        self.assertIn("APPLICATION FORM", _text(editor.current(sid)))
        state = editor.apply(sid, {"type": "delete_pages", "pages": [1]})
        self.assertEqual(len(state["pages"]), 1)
        with self.assertRaises(ValueError):
            editor.apply(sid, {"type": "delete_pages", "pages": [1]})
        self.assertEqual(editor.undo(sid)["at"], 5)
        self.assertEqual(editor.redo(sid)["at"], 6)
        state = editor.restore(sid, 1)
        text = _text(editor.current(sid))
        self.assertIn("Priya Verma", text)
        saved = Path(editor.save(sid, self.dir / "saved"))
        self.assertIn("Priya Verma", _text(saved))
        part = Path(editor.save(sid, self.dir / "saved", pages=[1]))
        with pymupdf.open(part) as doc:
            self.assertEqual(len(doc), 1)
        state = editor.apply(sid, {"type": "delete_text", "page": 1, "old": "Pune", "rect": next(s for s in editor.page(sid, 1)["spans"] if "Pune" in s["text"])["rect"]})
        self.assertEqual(len(state["versions"]), 3)  # editing after a restore drops the undone versions
        self.assertEqual(before, hashlib.sha256(source.read_bytes()).hexdigest())

    @OCR
    def test_a_scanned_page_is_edited_by_clicking_an_ocr_word(self):
        editor = pe.PdfEditor(self.dir / "sessions")
        sid = editor.open(self.copy("letter_scan.pdf"))["id"]
        page = editor.page(sid, 1)
        word = next(s for s in page["spans"] if s["text"] == "Pune")
        self.assertEqual(word["kind"], "ocr")
        editor.apply(sid, {"type": "edit_text", "page": 1, "old": "Pune", "new": "Nagpur", "rect": word["rect"], "kind": "ocr"})
        self.assertIn("Nagpur", _text(editor.current(sid)))

    def test_bridge_slot_runs_off_the_ui_thread_and_answers_by_event(self):
        import app
        events = []
        bridge = SimpleNamespace(event=SimpleNamespace(emit=events.append), window=None)
        started = json.loads(app.DesktopBridge.pdfEditor.__wrapped__(bridge, json.dumps({"op": "open", "req": "r1", "path": str(self.dir / "letter.pdf")})))
        self.assertEqual(started, {"ok": True, "started": "r1"})
        for _ in range(200):
            if events:
                break
            time.sleep(0.05)
        answer = json.loads(events[0])
        self.assertEqual((answer["type"], answer["req"], answer["ok"]), ("pdfEditor", "r1", True))
        self.assertEqual(answer["value"]["name"], "letter.pdf")
        refused = json.loads(app.DesktopBridge.pdfEditor.__wrapped__(bridge, json.dumps(
            {"op": "apply", "req": "r2", "id": answer["value"]["id"], "edit": {"type": "place_image", "image": str(self.dir / "photo.jpg")}})))
        self.assertEqual(refused["ok"], False)  # only a picture chosen in the app's own file chooser
        self.assertFalse(json.loads(app.DesktopBridge.pdfEditor.__wrapped__(bridge, json.dumps({"op": "format"})))["ok"])


@OCR
class Offline(Fixtures):
    def test_every_edit_runs_with_the_network_cut(self):
        def refuse(*args, **kwargs):
            raise AssertionError("network call attempted")
        original = socket.socket.connect, socket.create_connection
        socket.socket.connect, socket.create_connection = refuse, refuse
        try:
            pdf_ocr._CACHE.clear()
            out = self.copy("letter_scan.pdf")
            self.assertEqual(pe.edit_scanned(out, "Rahul Sharma", "Priya Verma"), 1)
            form = self.copy("form_scan.pdf")
            pe.fill_flat(form, [("Full Name", "Priya Verma")])
            pe.place_image(form, self.dir / "photo.jpg", 1, "box", "photo")
        finally:
            socket.socket.connect, socket.create_connection = original


if __name__ == "__main__":
    unittest.main()
