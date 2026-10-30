"""SQLite storage for the library index."""
import sqlite3

from fujisync.config import LIBRARY_DB

COLUMNS = {
    "path": "TEXT PRIMARY KEY", "mtime": "REAL", "size": "INTEGER", "name": "TEXT",
    "date_taken": "TEXT", "make": "TEXT", "model": "TEXT", "lens_make": "TEXT",
    "lens_model": "TEXT", "focal_length": "REAL", "focal_length_35mm": "INTEGER",
    "f_number": "REAL", "exposure_time": "REAL", "iso": "INTEGER", "exposure_comp": "REAL",
    "exposure_program": "TEXT", "film_simulation": "TEXT", "grain_roughness": "TEXT",
    "grain_size": "TEXT", "color_chrome": "TEXT", "color_chrome_blue": "TEXT",
    "development_dynamic_range": "TEXT", "white_balance": "TEXT", "shutter_type": "TEXT",
    "width": "INTEGER", "height": "INTEGER", "orientation": "INTEGER", "thumb": "TEXT",
}
FIELDS = list(COLUMNS)


def connect():
    LIBRARY_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(LIBRARY_DB)
    con.row_factory = sqlite3.Row
    con.execute(f"CREATE TABLE IF NOT EXISTS photos ({', '.join(f'{k} {v}' for k, v in COLUMNS.items())})")
    _migrate(con)
    return con


def _migrate(con):
    """Add columns introduced after a library was created, and force a re-read to fill them."""
    have = {r[1] for r in con.execute("PRAGMA table_info(photos)")}
    for name, typ in COLUMNS.items():
        if name not in have:
            con.execute(f"ALTER TABLE photos ADD COLUMN {name} {typ}")
            con.execute("UPDATE photos SET mtime = 0")


def known_mtimes(con):
    return {r["path"]: r["mtime"] for r in con.execute("SELECT path, mtime FROM photos")}


def upsert(con, row):
    con.execute(f"INSERT OR REPLACE INTO photos ({','.join(FIELDS)}) VALUES ({','.join('?' * len(FIELDS))})",
                [row.get(k) for k in FIELDS])


def delete(con, paths):
    con.executemany("DELETE FROM photos WHERE path = ?", [(p,) for p in paths])


def all_rows(con):
    return [dict(r) for r in con.execute("SELECT * FROM photos ORDER BY date_taken DESC")]
