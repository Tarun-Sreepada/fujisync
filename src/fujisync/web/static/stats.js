// Stats tab: headline tiles, recipes, scipy insights, plotly charts from /api/stats.
import {$, api, esc, fillSelect} from "./util.js";
import {jobJustFinished, onStatus} from "./status.js";

const FILTERS = [["camera", "Camera"], ["lens", "Lens"], ["film", "Film simulation"], ["year", "Year"]];
let visible = false, dirty = true, figures = [];

export function init() {
  $("statfilters").innerHTML = FILTERS.map(([k, label]) =>
    `<label>${label}<select data-k="${k}"><option value="">All</option></select></label>`).join("") +
    `<button class="btn" id="statreset" type="button">Reset</button>`;
  $("statfilters").querySelectorAll("select").forEach(s => s.onchange = load);
  $("statreset").onclick = () => { $("statfilters").querySelectorAll("select").forEach(s => s.value = ""); load(); };
  onStatus((s, prev) => { if (jobJustFinished(s, prev)) dirty = true; });
  new MutationObserver(restyle).observe(document.documentElement, {attributes: true, attributeFilter: ["data-theme"]});
}

export function setVisible(v) { visible = v; if (v && dirty) load(); }

async function load() {
  const q = new URLSearchParams();
  $("statfilters").querySelectorAll("select").forEach(s => s.value && q.set(s.dataset.k, s.value));
  const data = await api("/api/stats?" + q);
  dirty = false;
  $("statfilters").querySelectorAll("select").forEach(s => fillSelect(s, data.options[s.dataset.k] || []));
  renderTiles(data.headline);
  renderRecipes(data.recipes);
  $("insights").innerHTML = data.insights.map(t => `<li>${esc(t)}</li>`).join("") || "<li>No data</li>";
  renderCharts(data.charts);
}

function tile(k, v, d = "") {
  return `<div class="tile"><div class="k">${esc(k)}</div><div class="v">${esc(v ?? "–")}</div>${d ? `<div class="d">${esc(d)}</div>` : ""}</div>`;
}

function renderTiles(h) {
  if (!h.photos) { $("tiles").innerHTML = tile("Photos", 0, "Nothing matches these filters"); return; }
  const pct = share => share ? `${Math.round(share * 100)}% of photos` : "";
  const t = (label, key) => tile(label, h[key][0], pct(h[key][1]));
  $("tiles").innerHTML =
    tile("Photos", h.photos.toLocaleString(), `${h.first} → ${h.last} · ${h.days} day${h.days === 1 ? "" : "s"}`) +
    t("Favorite film sim", "film") + t("Most-used lens", "lens") + t("Go-to focal length", "focal") +
    t("Go-to aperture", "aperture") + t("Go-to shutter", "shutter") + t("Go-to ISO", "iso");
}

function renderRecipes(rows) {
  if (!rows.length) { $("recipes").innerHTML = `<p>No JPEG recipe data.</p>`; return; }
  const chips = r => [`Grain ${r.grain_roughness}`, `Color Chrome ${r.color_chrome}`, `CC FX Blue ${r.color_chrome_blue}`,
    r.development_dynamic_range, `WB ${r.white_balance}`].map(c => `<span class="chip">${esc(c)}</span>`).join("");
  $("recipes").innerHTML = `<table><thead><tr><th>Recipe</th><th class="n">Photos</th><th class="n">Share</th></tr></thead><tbody>` +
    rows.map(r => `<tr><td><b>${esc(r.film)}</b> ${chips(r)}</td><td class="n">${r.photos}</td><td class="n">${Math.round(r.share * 100)}%</td></tr>`).join("") +
    `</tbody></table>`;
}

function renderCharts(charts) {
  figures.forEach(id => Plotly.purge(id));
  $("charts").innerHTML = charts.map(c => `<section class="card"><h2>${esc(c.title)}</h2><div id="chart-${c.key}"></div></section>`).join("");
  figures = charts.map(c => {
    const id = "chart-" + c.key;
    Plotly.newPlot(id, c.figure.data, withTheme(c.figure.layout), {displayModeBar: false, responsive: true});
    return id;
  });
}

// Ink colors come from the page's CSS tokens so charts follow light/dark mode.
function themeColors() {
  const css = getComputedStyle(document.documentElement);
  return {ink: css.getPropertyValue("--text-secondary").trim(), grid: css.getPropertyValue("--border").trim()};
}

// Merge colors into the figure's own axis settings (log scales, categories, ...) without replacing them.
function withTheme(layout) {
  const {ink, grid} = themeColors();
  return {...layout, font: {...layout.font, color: ink},
          xaxis: {...layout.xaxis, gridcolor: grid, linecolor: grid},
          yaxis: {...layout.yaxis, gridcolor: grid, linecolor: grid}};
}

function restyle() {
  const {ink, grid} = themeColors();
  figures.forEach(id => Plotly.relayout(id, {"font.color": ink, "xaxis.gridcolor": grid, "yaxis.gridcolor": grid}));
}
