"""F3: library and chat integrity checker. Read-only; prints counts and ids only, never prompts or message text.

Checks
  * missing files: a live library_images row whose image file is gone;
  * missing thumbnails: a live row whose recorded thumbnail is gone;
  * orphan files: an image file in a folder the library uses that no row points at;
  * broken parent links: image_versions.parent_id naming an image that does not exist;
  * orphan versions: image_versions rows for an image that does not exist;
  * orphan messages: messages whose chat no longer exists;
  * image rows pointing at a chat that does not exist (chat_id set, chat gone).

    python tools/qa/integrity.py [--db PATH] [--json]      # exit 1 when any issue is found
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from workspace_services import library_integrity  # noqa: E402  (the same check the app runs from Settings)


def check(db_path):
    db_path = Path(db_path)
    if not db_path.is_file():
        raise SystemExit(f'No database at {db_path}; pass --db.')
    con = sqlite3.connect(f'file:{db_path.as_posix()}?mode=ro', uri=True)
    try:
        report = library_integrity(con, db_path.parent)
    finally:
        con.close()
    return {'db': str(db_path), **report}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    if args.db is None:
        from app import DB_PATH  # noqa: E402  (imports the app's path resolution only)
        # Run from Source, the app resolves its data folder next to Source; the installed app keeps it in ../UserData.
        shared = Path(__file__).resolve().parents[3] / 'UserData' / 'offline_gpt.sqlite3'
        args.db = DB_PATH if Path(DB_PATH).is_file() else shared
    r = check(args.db)
    if args.json:
        print(json.dumps(r, indent=1))
    else:
        print(f"{r['images']} library images checked: {r['issues']} issue(s)")
        for k in ('missing_files', 'missing_thumbnails', 'orphan_files', 'broken_parent_links', 'orphan_versions', 'images_with_missing_chat'):
            print(f'  {k}: {len(r[k])}')
        print(f"  orphan_messages: {r['orphan_messages']}")
    return 1 if r['issues'] else 0


if __name__ == '__main__':
    sys.exit(main())
