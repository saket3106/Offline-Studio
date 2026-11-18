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

IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp'}
THUMB_MARKERS = ('thumb', '.cache', 'thumbnails')


def table_exists(con, name):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def check(db_path):
    db_path = Path(db_path)
    con = sqlite3.connect(f'file:{db_path.as_posix()}?mode=ro', uri=True)
    report = {'db': str(db_path), 'missing_files': [], 'missing_thumbnails': [], 'orphan_files': [], 'broken_parent_links': [],
              'orphan_versions': [], 'orphan_messages': 0, 'images_with_missing_chat': []}
    try:
        rows = con.execute('SELECT id,path,thumbnail_path,chat_id,deleted FROM library_images').fetchall() if table_exists(con, 'library_images') else []
        ids = {r[0] for r in rows}
        known = set()
        folders = set()
        def resolve(value):
            # The app stores paths under its data folder relative to that folder (next to the database).
            q = Path(value or '')
            return q if q.is_absolute() else db_path.parent / q

        for iid, path, thumb, _chat, deleted in rows:
            p = resolve(path)
            known.add(str(p).lower())
            if p.parent and str(p.parent) not in ('', '.'):
                folders.add(p.parent)
            if not deleted and path and not p.exists():
                report['missing_files'].append(iid)
            if not deleted and thumb and not resolve(thumb).exists():
                report['missing_thumbnails'].append(iid)
        for folder in sorted(folders):
            if not folder.is_dir() or any(m in str(folder).lower() for m in THUMB_MARKERS):
                continue
            for f in folder.iterdir():
                if f.is_file() and f.suffix.lower() in IMAGE_SUFFIXES and str(f).lower() not in known:
                    report['orphan_files'].append(f.name)
        if table_exists(con, 'image_versions'):
            for image_id, parent in con.execute('SELECT image_id,parent_id FROM image_versions'):
                if image_id not in ids:
                    report['orphan_versions'].append(image_id)
                if parent and parent not in ids:
                    report['broken_parent_links'].append(image_id)
        if table_exists(con, 'messages') and table_exists(con, 'chats'):
            report['orphan_messages'] = con.execute('SELECT COUNT(*) FROM messages WHERE chat_id NOT IN (SELECT id FROM chats)').fetchone()[0]
            chats = {r[0] for r in con.execute('SELECT id FROM chats')}
            report['images_with_missing_chat'] = [iid for iid, _p, _t, chat, deleted in rows if chat and not deleted and chat not in chats]
    finally:
        con.close()
    report['issues'] = sum(len(v) if isinstance(v, list) else int(v) for k, v in report.items() if k not in ('db',))
    report['images'] = len(rows)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    if args.db is None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from app import DB_PATH  # noqa: E402  (imports the app's path resolution only)
        args.db = DB_PATH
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
