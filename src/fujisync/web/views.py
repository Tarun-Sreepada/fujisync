"""Data shaped for the UI: the merged library and the stats payload."""
import json
import math

from fujisync.camera import catalog
from fujisync.library import db, frame
from fujisync.stats import analysis, charts, summary

STAT_FILTERS = ("camera", "lens", "film", "year")


def library_rows():
    rows = db.all_rows(db.connect())
    for r in rows:
        r["lens"] = frame.lens_name(r.get("lens_make"), r.get("lens_model"))
    return rows


def library():
    """Camera roll (cached thumbnails) merged with downloaded files.

    Each item: key, name, captured, camera_thumb, local (library row or None).
    Photos downloaded earlier but no longer on the card are included too.
    """
    cat = catalog.load()
    local = {r["name"]: r for r in library_rows()}
    on_camera = {p.name for p in cat.photos}
    items = [{"key": p.key, "name": p.name, "captured": p.captured, "camera_thumb": p.thumb,
              "local": local.get(p.name)} for p in cat.photos]
    items += [{"key": "local:" + r["path"], "name": r["name"], "captured": r["date_taken"],
               "camera_thumb": None, "local": r} for r in local.values() if r["name"] not in on_camera]
    return {"camera": cat.camera, "updated": cat.updated, "items": items}


def library_paths():
    return {r["path"] for r in db.all_rows(db.connect())}


def _filter(df, query):
    df = df.assign(year=df["taken"].dt.year.astype("Int64").astype(str))
    for key in STAT_FILTERS:
        value = query.get(key)
        if value:
            df = df[df[key] == value]
    return df


def _options(df):
    df = df.assign(year=df["taken"].dt.year.astype("Int64").astype(str))
    return {k: sorted(v for v in df[k].dropna().unique() if v not in ("", "<NA>")) for k in STAT_FILTERS}


def _clean(value):
    """NaN -> None so the payload is valid JSON."""
    return None if isinstance(value, float) and math.isnan(value) else value


def stats(query):
    full = frame.load()
    df = _filter(full, query)
    recipes = summary.recipes(df)
    return {
        "options": _options(full),
        "headline": summary.headline(df) if len(df) else {"photos": 0},
        "recipes": [{k: _clean(v) for k, v in r.items()} for r in recipes.to_dict("records")],
        "insights": analysis.insights(df) if len(df) else [],
        "charts": [{"key": k, "title": t, "figure": json.loads(f.to_json())}
                   for k, t, f in charts.all_charts(df) if f is not None] if len(df) else [],
    }
