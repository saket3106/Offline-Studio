"""The offline OCR models that pdf_ocr.py reads scanned PDF pages with, for the release.

Usage:  python tools/ocr_models.py install ROOT    put them in ROOT/Models/OCR (the release workflow's build root)
        python tools/ocr_models.py check ROOT      exit 1 unless both are there with the pinned hashes

They come from the rapidocr-onnxruntime 1.4.4 wheel on PyPI (Apache-2.0), the same files the app was tested with.
Only the build downloads anything: the wheel and both models are checked against the hashes below, and the
installed app never fetches them.
"""
import hashlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

WHEEL = 'rapidocr_onnxruntime-1.4.4-py3-none-any.whl'
WHEEL_SHA256 = '971d7d5f223a7a808662229df1ef69893809d8457d834e6373d3854bc1782cbf'
MODELS = {  # file name -> sha256 (pdf_ocr.DET / pdf_ocr.REC)
    'ch_PP-OCRv4_det_infer.onnx': 'd2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9',
    'ch_PP-OCRv4_rec_infer.onnx': '48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b',
}
README = ('PP-OCRv4 text detection and recognition models (ONNX), from RapidOCR 1.4.4 (rapidocr-onnxruntime on PyPI).\n'
          'License: Apache-2.0 (PaddleOCR / RapidOCR). Offline Studio reads scanned PDF pages with them, on this PC.\n')


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def missing(root: Path) -> list:
    """Model names that are absent or differ from the pinned hash in root/Models/OCR."""
    folder = Path(root) / 'Models' / 'OCR'
    return [name for name, want in MODELS.items()
            if not (folder / name).is_file() or digest((folder / name).read_bytes()) != want]


def extract(wheel: Path, root: Path) -> None:
    data = Path(wheel).read_bytes()
    if digest(data) != WHEEL_SHA256:
        raise SystemExit(f'{wheel.name}: sha256 {digest(data)} is not the pinned {WHEEL_SHA256}')
    folder = Path(root) / 'Models' / 'OCR'
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(wheel) as z:
        for name, want in MODELS.items():
            blob = z.read(f'rapidocr_onnxruntime/models/{name}')
            if digest(blob) != want:
                raise SystemExit(f'{name} in {wheel.name} does not match its pinned sha256')
            (folder / name).write_bytes(blob)
    (folder / 'README.txt').write_text(README, encoding='utf-8')


def install(root: Path) -> None:
    if not missing(root):
        print(f'OCR models already in {Path(root) / "Models" / "OCR"}')
        return
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, '-m', 'pip', 'download', '--disable-pip-version-check', '--no-deps',
                        '--only-binary=:all:', 'rapidocr-onnxruntime==1.4.4', '-d', tmp], check=True)
        extract(Path(tmp) / WHEEL, root)
    left = missing(root)
    if left:
        raise SystemExit('OCR models still missing: ' + ', '.join(left))
    print(f'OCR models installed in {Path(root) / "Models" / "OCR"}')


def main(argv) -> int:
    if len(argv) != 2 or argv[0] not in ('install', 'check'):
        print(__doc__)
        return 2
    if argv[0] == 'install':
        install(Path(argv[1]))
        return 0
    left = missing(Path(argv[1]))
    print('OCR models OK' if not left else 'OCR models missing or changed: ' + ', '.join(left))
    return 1 if left else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
