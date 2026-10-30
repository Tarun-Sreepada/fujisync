"""Shareable exports: a static seaborn PNG and a self-contained plotly HTML page."""
import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt  # noqa: E402
import seaborn as sns  # noqa: E402

from fujisync.config import REPORT_DIR  # noqa: E402
from fujisync.stats import charts, summary  # noqa: E402

BLUE = charts.BLUE


def png(df, path=None):
    """A one-page overview: film, lens, aperture, shutter, ISO, focal length."""
    path = path or REPORT_DIR / "stats.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", font_scale=0.9)
    panels = [("Film simulation", summary.counts(df["film"]), "h"),
              ("Lens", summary.counts(df["lens"]), "h"),
              ("Focal length (35mm)", summary.focal_counts(df), "v"),
              ("Aperture", summary.aperture_counts(df), "v"),
              ("Shutter speed", summary.shutter_counts(df), "v"),
              ("ISO", summary.iso_counts(df), "v")]
    fig, axes = plt.subplots(3, 2, figsize=(11, 11))
    for ax, (title, counts, orient) in zip(axes.flat, panels):
        _bar(ax, counts, orient)
        ax.set_title(title, loc="left", fontweight="bold")
    h = summary.headline(df)
    fig.suptitle(f"{h['photos']} photos · {h['first']} → {h['last']}", x=0.01, ha="left", fontsize=14)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _bar(ax, counts, orient):
    if counts.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return
    labels, values = [str(i) for i in counts.index], counts.values
    if orient == "h":
        sns.barplot(x=values, y=labels, color=BLUE, ax=ax, orient="h")
        ax.bar_label(ax.containers[0], padding=3)
    else:
        sns.barplot(x=labels, y=values, color=BLUE, ax=ax)
        ax.tick_params(axis="x", rotation=45)
    ax.set_xlabel("")
    ax.set_ylabel("")


def html(df, path=None):
    """All interactive charts in one self-contained file (plotly.js inlined, works offline)."""
    path = path or REPORT_DIR / "stats.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = [f"<h1 style='font-family:system-ui'>Shooting stats · {len(df)} photos</h1>"]
    first = True
    for _key, title, fig in charts.all_charts(df):
        if fig is None:
            continue
        parts.append(f"<h2 style='font-family:system-ui;font-size:16px'>{title}</h2>")
        parts.append(fig.to_html(full_html=False, include_plotlyjs=first))
        first = False
    path.write_text(f"<!doctype html><meta charset='utf-8'><title>Shooting Stats</title>"
                    f"<body style='max-width:900px;margin:auto;padding:16px'>{''.join(parts)}</body>")
    return path
