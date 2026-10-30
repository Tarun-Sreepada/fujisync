"""The library as a pandas DataFrame, with tidy derived columns for analysis."""
import numpy as np
import pandas as pd

from fujisync.library import db


def lens_name(make, model):
    """'VILTROX' + 'AF 56/1.7 XF' -> 'Viltrox AF 56/1.7 XF' (consistent across lenses)."""
    make, model = (make or "").strip(), (model or "").strip()
    if make.isupper() and len(make) > 3:
        make = make.title()
    if make and model.lower().startswith(make.lower()):
        model = model[len(make):].strip()
    return " ".join(x for x in (make, model) if x) or "Unknown"


def load() -> pd.DataFrame:
    con = db.connect()
    df = pd.DataFrame(db.all_rows(con), columns=db.FIELDS)
    return derive(df)


def derive(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["taken"] = pd.to_datetime(df["date_taken"], format="%Y:%m:%d %H:%M:%S", errors="coerce")
    df["day"] = df["taken"].dt.date
    df["hour"] = df["taken"].dt.hour
    df["camera"] = (df["make"].fillna("") + " " + df["model"].fillna("")).str.strip().replace("", "Unknown")
    df["lens"] = [lens_name(a, b) for a, b in zip(df["lens_make"], df["lens_model"])]
    df["film"] = df["film_simulation"].fillna("Unknown")
    df["is_raw"] = df["name"].str.lower().str.endswith(".raf")
    df["shutter_s"] = pd.to_numeric(df["exposure_time"], errors="coerce")
    # Photographers think in stops: log2 scales make apertures/shutters/ISOs evenly spaced
    df["ev_shutter"] = -np.log2(df["shutter_s"])
    df["ev_aperture"] = 2 * np.log2(pd.to_numeric(df["f_number"], errors="coerce"))
    df["ev_iso"] = np.log2(pd.to_numeric(df["iso"], errors="coerce") / 100)
    df["focal35"] = pd.to_numeric(df["focal_length_35mm"], errors="coerce").fillna(
        pd.to_numeric(df["focal_length"], errors="coerce"))
    return df
