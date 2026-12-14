"""Write the release's file list, OfflineStudio-<version>-files.json, from the finished portable zip.

In-app updates (app_update.py, owner 2026-12-15: "just the update files are downloaded and installed") compare this
list with the files an installed copy has, then download only the files that differ, straight out of the portable zip
with HTTP range requests. So each row carries the file's SHA-256 and where its entry sits in the zip.

    python tools/release_manifest.py <OfflineStudio-<version>-win64.zip> [out_dir]

Rows: every file the installer installs (Application, Models/Engines, Models/OCR, Models/README.txt, START HERE.txt).
Placeholder folders and .keep files are left out. The JSON's own SHA-256 goes into SHA256SUMS.txt with the other assets.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

FORMAT = 1
TOP = 'OfflineStudio/'
UPDATED = ('Application/', 'Models/Engines/', 'Models/OCR/')
UPDATED_FILES = ('Models/README.txt', 'START HERE.txt')
NAME = re.compile(r'^OfflineStudio-(\d+\.\d+\.\d+(?:[.-][0-9A-Za-z.-]+)?)-win64\.zip$')


def updated(path):
    return (path.startswith(UPDATED) or path in UPDATED_FILES) and not path.endswith('/.keep')


def build(zip_path):
    zip_path = Path(zip_path)
    match = NAME.match(zip_path.name)
    if not match:
        raise SystemExit(f'{zip_path.name}: expected OfflineStudio-<version>-win64.zip')
    rows = []
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            if info.is_dir() or not info.filename.startswith(TOP):
                continue
            path = info.filename[len(TOP):]
            if not updated(path):
                continue
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise SystemExit(f'{path}: compression {info.compress_type} cannot be read by the in-app update')
            digest = hashlib.sha256()
            with archive.open(info) as source:
                for block in iter(lambda: source.read(1 << 20), b''):
                    digest.update(block)
            rows.append({'path': path, 'size': info.file_size, 'sha256': digest.hexdigest(), 'offset': info.header_offset,
                         'csize': info.compress_size, 'method': info.compress_type})
    rows.sort(key=lambda row: row['offset'])
    return {'format': FORMAT, 'version': match.group(1), 'zip': zip_path.name, 'zip_size': zip_path.stat().st_size,
            'prefix': TOP, 'files': rows}


def main(argv):
    if not argv:
        raise SystemExit(__doc__)
    manifest = build(argv[0])
    out_dir = Path(argv[1]) if len(argv) > 1 else Path(argv[0]).parent
    target = out_dir / f"OfflineStudio-{manifest['version']}-files.json"
    target.write_text(json.dumps(manifest, separators=(',', ':')), encoding='utf-8')
    total = sum(row['size'] for row in manifest['files'])
    print(f"{len(manifest['files'])} files, {total / 1e9:.2f} GB: {target}")
    return target


if __name__ == '__main__':
    main(sys.argv[1:])
