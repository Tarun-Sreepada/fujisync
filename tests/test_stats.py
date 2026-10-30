"""Stats on a synthetic library."""
import numpy as np
import pandas as pd

from fujisync.library import frame
from fujisync.stats import analysis, charts, summary


def library(n=40, seed=0):
    rng = np.random.default_rng(seed)
    dark = rng.random(n) < 0.5  # dark scenes: high ISO, slow shutter
    df = pd.DataFrame({
        "name": [f"DSCF{i:04d}.JPG" for i in range(n)],
        "date_taken": [f"2026:10:{1 + i % 5:02d} {8 + i % 12:02d}:00:00" for i in range(n)],
        "make": "FUJIFILM", "model": "X-T30 II",
        "lens_make": np.where(rng.random(n) < 0.7, "VILTROX", "FUJIFILM"),
        "lens_model": np.where(rng.random(n) < 0.7, "AF 13/1.4 XF", "XF23mmF2 R"),
        "focal_length": 13.0, "focal_length_35mm": rng.choice([20, 35, 84], n),
        "f_number": rng.choice([1.4, 2.0, 2.8, 5.6], n),
        "exposure_time": np.where(dark, 1 / 30, 1 / 1000), "iso": np.where(dark, 3200, 160),
        "film_simulation": rng.choice(["Classic Chrome", "Provia", "Acros"], n),
        "grain_roughness": "Weak", "color_chrome": "Strong", "color_chrome_blue": "Off",
        "development_dynamic_range": "DR200", "white_balance": "Auto",
        "exposure_program": "Aperture priority", "shutter_type": "Mechanical",
    })
    return frame.derive(df)


def test_lens_names_are_normalized():
    assert frame.lens_name("VILTROX", "AF 56/1.7 XF") == "Viltrox AF 56/1.7 XF"
    assert frame.lens_name("FUJIFILM", "FUJIFILM XF23mmF2 R") == "Fujifilm XF23mmF2 R"
    assert frame.lens_name(None, None) == "Unknown"


def test_counts_fold_tail_into_other():
    s = pd.Series(list("aaabbcdefghij"))
    vc = summary.counts(s, top=4)
    assert len(vc) == 4 and vc.index[-1] == "Other" and vc.sum() == len(s)


def test_shutter_and_iso_snap_to_stops():
    df = library()
    assert set(summary.shutter_counts(df).index) <= {"1/30", "1/1000"}
    assert set(summary.iso_counts(df).index) <= {"160", "3200"}


def test_recipes_and_headline():
    df = library()
    assert summary.recipes(df)["photos"].sum() <= len(df)
    h = summary.headline(df)
    assert h["photos"] == 40 and h["days"] == 5 and isinstance(h["film"][1], float)


def test_insight_detects_low_light_pattern():
    rho, p = analysis.exposure_correlations(library())
    assert rho.loc["ISO", "Shutter speed"] < -0.9 and p.loc["ISO", "Shutter speed"] < 0.05
    assert any("raise ISO and slow the shutter" in s for s in analysis.insights(library()))


def test_small_library_skips_analysis():
    assert analysis.exposure_correlations(library(n=4)) is None


def test_all_charts_build():
    figs = charts.all_charts(library())
    assert all(f is not None for k, _, f in figs if k != "timeline") and len(figs) == 16
