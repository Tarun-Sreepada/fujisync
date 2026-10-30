"""Aggregations over the library DataFrame (pandas/numpy)."""
import numpy as np
import pandas as pd

from fujisync.metadata import shutter_str

ISO_STOPS = np.array([100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000,
                      2500, 3200, 4000, 5000, 6400, 12800, 25600, 51200])
SHUTTER_STOPS = np.array([1 / 8000, 1 / 4000, 1 / 2000, 1 / 1000, 1 / 500, 1 / 250, 1 / 125,
                          1 / 60, 1 / 30, 1 / 15, 1 / 8, 1 / 4, 1 / 2, 1, 2, 4, 8, 15, 30])
FOCAL_EDGES = [0, 14, 18, 24, 28, 35, 50, 70, 85, 105, 135, 200, 300, np.inf]
RECIPE_FIELDS = ["film", "grain_roughness", "color_chrome", "color_chrome_blue",
                 "development_dynamic_range", "white_balance"]


def nearest_stop(values, stops, log=True):
    """Snap each value to the nearest standard stop (in log space for exposure values)."""
    v = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float)
    a, s = (np.log2(v), np.log2(stops)) if log else (v, stops)
    idx = np.nanargmin(np.abs(a[:, None] - s[None, :]), axis=1) if len(v) else np.array([], int)
    return pd.Series(np.where(np.isnan(v), np.nan, stops[idx]), index=values.index)


def counts(series, top=8):
    """Value counts with the tail folded into 'Other' (never more than `top` bars)."""
    vc = series.dropna().value_counts()
    if len(vc) > top:
        vc = pd.concat([vc.iloc[:top - 1], pd.Series({"Other": vc.iloc[top - 1:].sum()})])
    return vc


def aperture_counts(df):
    return df["f_number"].dropna().round(1).value_counts().sort_index().rename(lambda f: f"f/{f:g}")


def shutter_counts(df):
    snapped = nearest_stop(df["shutter_s"], SHUTTER_STOPS).dropna()
    vc = snapped.value_counts().sort_index()
    return vc.rename(lambda t: shutter_str(t))


def iso_counts(df):
    snapped = nearest_stop(df["iso"], ISO_STOPS).dropna().astype(int)
    return snapped.value_counts().sort_index().rename(str)


def focal_counts(df):
    labels = [f"≤{int(e)}mm" if np.isfinite(e) else ">300mm" for e in FOCAL_EDGES[1:]]
    binned = pd.cut(df["focal35"], FOCAL_EDGES, labels=labels)
    return binned.value_counts().reindex(labels).loc[lambda s: s > 0]


def per_day(df):
    return df.dropna(subset=["day"]).groupby("day").size()


def per_hour(df):
    return df["hour"].dropna().astype(int).value_counts().reindex(range(24), fill_value=0)


def recipes(df, top=5):
    """Most-used in-camera looks: film simulation + tone settings (JPEGs only)."""
    jpg = df.loc[~df["is_raw"], RECIPE_FIELDS].fillna("?")
    if jpg.empty:
        return pd.DataFrame(columns=RECIPE_FIELDS + ["photos", "share"])
    out = jpg.value_counts().head(top).rename("photos").reset_index()
    out["share"] = out["photos"] / len(jpg)
    return out


def headline(df):
    """Single-number facts for the stat tiles."""
    n = len(df)

    def mode(col, fmt=str):
        vc = df[col].dropna().value_counts()
        return (fmt(vc.index[0]), float(vc.iloc[0] / n)) if len(vc) else (None, 0.0)

    return {
        "photos": n,
        "days": int(df["day"].nunique()),
        "first": str(df["taken"].min().date()) if df["taken"].notna().any() else None,
        "last": str(df["taken"].max().date()) if df["taken"].notna().any() else None,
        "film": mode("film"),
        "lens": mode("lens"),
        "focal": mode("focal35", lambda f: f"{f:g}mm"),
        "aperture": mode("f_number", lambda f: f"f/{f:g}"),
        "shutter": mode("shutter_s", shutter_str),
        "iso": mode("iso", lambda i: f"ISO {int(i)}"),
    }
