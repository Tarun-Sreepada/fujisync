"""Plotly figures for the Stats tab. Colors follow the dataviz palette: one series, one hue.

Figures are theme-neutral (transparent background); the page applies light/dark ink.
"""
import plotly.graph_objects as go

from fujisync.stats import analysis, summary

BLUE = "#2a78d6"
DIVERGING = [[0, "#e34948"], [0.5, "#f0efec"], [1, BLUE]]  # red - gray - blue
BASE_LAYOUT = dict(
    margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="system-ui, sans-serif", size=12), showlegend=False, bargap=0.25,
    hoverlabel=dict(font_size=12),
)


def _layout(fig, **kw):
    fig.update_layout(**BASE_LAYOUT, **kw)
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(showgrid=True, gridwidth=1, zeroline=False)
    return fig


def _share(values, n):
    return [f"{v} photo{'s' if v != 1 else ''} · {v / n:.0%}" for v in values]


def hbar(counts, n):
    """Horizontal bars, biggest first (categories: film, lens, ...)."""
    counts = counts.iloc[::-1]
    fig = go.Figure(go.Bar(x=counts.values, y=[str(i) for i in counts.index], orientation="h",
                           marker=dict(color=BLUE, cornerradius=4), text=counts.values,
                           textposition="outside", cliponaxis=False, customdata=_share(counts.values, n),
                           hovertemplate="%{y}<br>%{customdata}<extra></extra>"))
    return _layout(fig, height=max(120, 34 * len(counts) + 30), yaxis=dict(showgrid=False),
                   xaxis=dict(range=[0, counts.max() * 1.12]))  # headroom for the value labels


def columns(counts, n, height=220):
    """Vertical bars in natural order (aperture, shutter, ISO, focal length)."""
    fig = go.Figure(go.Bar(x=[str(i) for i in counts.index], y=counts.values,
                           marker=dict(color=BLUE, cornerradius=4), customdata=_share(counts.values, n),
                           hovertemplate="%{x}<br>%{customdata}<extra></extra>"))
    return _layout(fig, height=height, xaxis=dict(type="category"))


def focal_density(df):
    d = analysis.focal_density(df)
    if d is None:
        return None
    fig = go.Figure(go.Scatter(x=d["focal"], y=d["density"], mode="lines", fill="tozeroy",
                               line=dict(color=BLUE, width=2), fillcolor="rgba(42,120,214,0.15)",
                               hovertemplate="%{x:.0f}mm<extra></extra>"))
    return _layout(fig, height=220, xaxis=dict(type="log", title="Focal length (35mm equiv.)"),
                   yaxis=dict(showticklabels=False, title="How often"))


def timeline(df):
    days = summary.per_day(df)
    if len(days) < 2:
        return None
    fig = go.Figure(go.Bar(x=[str(d) for d in days.index], y=days.values,
                           marker=dict(color=BLUE, cornerradius=4),
                           hovertemplate="%{x}<br>%{y} photos<extra></extra>"))
    return _layout(fig, height=220)


def hours(df):
    h = summary.per_hour(df)
    if not h.any():
        return None
    fig = go.Figure(go.Bar(x=[f"{i:02d}:00" for i in h.index], y=h.values,
                           marker=dict(color=BLUE, cornerradius=4),
                           hovertemplate="%{x}<br>%{y} photos<extra></extra>"))
    return _layout(fig, height=220, xaxis=dict(type="category", nticks=8))


def correlations(df):
    result = analysis.exposure_correlations(df)
    if result is None:
        return None
    rho, p = result
    text = [[f"{rho.iat[i, j]:+.2f}" for j in range(3)] for i in range(3)]
    fig = go.Figure(go.Heatmap(z=rho.values, x=list(rho.columns), y=list(rho.index), zmin=-1, zmax=1,
                               colorscale=DIVERGING, text=text, texttemplate="%{text}",
                               customdata=p.values, colorbar=dict(thickness=10, len=0.8),
                               hovertemplate="%{y} vs %{x}<br>ρ = %{z:+.2f}<br>p = %{customdata:.3f}<extra></extra>"))
    return _layout(fig, height=260, yaxis=dict(autorange="reversed", showgrid=False))


def all_charts(df):
    """Every chart for the Stats tab, as (key, title, figure) - figures may be None."""
    n = len(df)
    return [
        ("film", "Film simulation", hbar(summary.counts(df["film"]), n)),
        ("lens", "Lens", hbar(summary.counts(df["lens"]), n)),
        ("focal", "Focal length (35mm equiv.)", columns(summary.focal_counts(df), n)),
        ("focal_kde", "Focal length, smoothed", focal_density(df)),
        ("aperture", "Aperture", columns(summary.aperture_counts(df), n)),
        ("shutter", "Shutter speed", columns(summary.shutter_counts(df), n)),
        ("iso", "ISO", columns(summary.iso_counts(df), n)),
        ("corr", "How ISO, shutter and aperture move together", correlations(df)),
        ("program", "Exposure mode", hbar(summary.counts(df["exposure_program"]), n)),
        ("wb", "White balance", hbar(summary.counts(df["white_balance"]), n)),
        ("dr", "Dynamic range", hbar(summary.counts(df["development_dynamic_range"]), n)),
        ("grain", "Grain effect", hbar(summary.counts(df["grain_roughness"]), n)),
        ("cc", "Color Chrome effect", hbar(summary.counts(df["color_chrome"]), n)),
        ("shutter_type", "Shutter type", hbar(summary.counts(df["shutter_type"]), n)),
        ("hours", "Time of day", hours(df)),
        ("timeline", "Photos per shooting day", timeline(df)),
    ]
