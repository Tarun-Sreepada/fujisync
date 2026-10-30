"""Statistical analysis with scipy: smooth distributions and how settings move together."""
import numpy as np
import pandas as pd
from scipy import stats

EXPOSURE_AXES = {"ev_iso": "ISO", "ev_shutter": "Shutter speed", "ev_aperture": "Aperture"}
MIN_SAMPLES = 8  # below this, correlations and densities are noise


def focal_density(df, points=200):
    """Kernel density of focal length (35mm equiv.) on a log axis, as lens zoom feels."""
    f = df["focal35"].dropna()
    f = f[f > 0]
    if len(f) < MIN_SAMPLES or f.nunique() < 2:
        return None
    logf = np.log(f.to_numpy(dtype=float))
    kde = stats.gaussian_kde(logf)
    grid = np.linspace(logf.min() - 0.3, logf.max() + 0.3, points)
    return pd.DataFrame({"focal": np.exp(grid), "density": kde(grid)})


def exposure_correlations(df):
    """Spearman rank correlation between ISO, shutter and aperture (in stops)."""
    data = df[list(EXPOSURE_AXES)].dropna()
    if len(data) < MIN_SAMPLES:
        return None
    rho, p = stats.spearmanr(data)
    names = list(EXPOSURE_AXES.values())
    return (pd.DataFrame(rho, index=names, columns=names),
            pd.DataFrame(p, index=names, columns=names))


def insights(df):
    """Plain-language findings, only when the data supports them (p < 0.05)."""
    result = exposure_correlations(df)
    if result is None:
        return [f"Need at least {MIN_SAMPLES} photos with full exposure data for trends."]
    rho, p = result
    out = []
    # ev_* grow with: higher ISO, faster shutter, smaller aperture (larger f-number)
    pairs = [("ISO", "Shutter speed", "you raise ISO to keep shutter speeds fast",
              "in low light you both raise ISO and slow the shutter"),
             ("ISO", "Aperture", "you stop down and compensate with ISO",
              "in low light you both open the aperture and raise ISO"),
             ("Shutter speed", "Aperture", "faster shutters go with smaller apertures",
              "you open up as shutter speeds rise")]
    for a, b, pos, neg in pairs:
        r, pv = rho.loc[a, b], p.loc[a, b]
        if pv < 0.05 and abs(r) >= 0.3:
            text = pos if r > 0 else neg
            out.append(f"{text[0].upper()}{text[1:]} (ρ = {r:+.2f}, p = {pv:.3f}).")
    return out or ["No strong relationships between ISO, shutter and aperture yet."]
