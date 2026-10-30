"""Scan photo folders into the library (incremental: unchanged files are skipped)."""
import hashlib
import os
from pathlib import Path

from fujisync import metadata, ui
from fujisync.config import LIBRARY_THUMBS, PHOTO_DIR, PHOTO_EXTS
from fujisync.library import db


def index(dirs=(PHOTO_DIR,)):
    con = db.connect()
    LIBRARY_THUMBS.mkdir(parents=True, exist_ok=True)
    known = db.known_mtimes(con)
    changed = 0
    for path in _photo_files(dirs):
        mtime = path.stat().st_mtime
        if known.get(str(path)) == mtime and _thumb_ok(con, path):
            continue
        row = _read_row(path, mtime)
        if row:
            db.upsert(con, row)
            changed += 1
    db.delete(con, [p for p in known if not os.path.exists(p)])
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
    ui.say(f"Indexed {changed} new/changed file(s); library has {total} photo(s).")
    return total


def _photo_files(dirs):
    for d in dirs:
        for root, _, files in os.walk(Path(d).expanduser()):
            for fn in sorted(files):
                if fn.lower().endswith(PHOTO_EXTS):
                    yield Path(root) / fn


def _thumb_ok(con, path):
    r = con.execute("SELECT thumb FROM photos WHERE path = ?", (str(path),)).fetchone()
    return r is not None and (not r["thumb"] or (LIBRARY_THUMBS / r["thumb"]).exists())


def _read_row(path, mtime):
    try:
        meta = metadata.read(path)
    except Exception as e:
        ui.say(f"  skip {path.name}: {e}")
        return None
    row = {k: meta.get(k) for k in db.FIELDS}
    row.update(path=str(path), mtime=mtime, size=path.stat().st_size, name=path.name,
               thumb=_save_thumb(path, meta.get("thumbnail")))
    return row


def _save_thumb(path, data):
    if not data:
        return None
    name = f"{hashlib.sha1(str(path).encode()).hexdigest()[:10]}_{path.stem}.jpg"
    (LIBRARY_THUMBS / name).write_bytes(data)
    return name
