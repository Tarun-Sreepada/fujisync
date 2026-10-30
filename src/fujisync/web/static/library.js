// Library tab: camera roll (cached thumbnails) + downloaded files; select & download.
import {$, api, esc, fillSelect, fstop, rotateStyle, shutter} from "./util.js";
import {jobJustFinished, onStatus, refresh} from "./status.js";
import * as viewer from "./viewer.js";

let items = [], view = [], updated = null, dirty = true, visible = false;
const selected = new Set();

export function init() {
  ["fwhere", "ffilm", "flens"].forEach(id => $(id).onchange = render);
  $("gallery").addEventListener("click", onTileClick);
  $("selall").onclick = () => { view.filter(i => !i.local).forEach(i => selected.add(i.key)); render(); };
  $("selclear").onclick = () => { selected.clear(); render(); };
  $("seldl").onclick = downloadSelected;
  onStatus((s, prev) => { if (jobJustFinished(s, prev)) { dirty = true; if (visible) load(); } });
}

export function setVisible(v) { visible = v; if (v) load(); }

async function load() {
  if (dirty) {
    const data = await api("/api/library");
    items = data.items;
    updated = data.updated;
    dirty = false;
    for (const k of [...selected]) if (!items.some(i => i.key === k && !i.local)) selected.delete(k);
    fillSelect($("ffilm"), items.filter(i => i.local).map(i => i.local.film_simulation || "Unknown"));
    fillSelect($("flens"), items.filter(i => i.local).map(i => i.local.lens));
  }
  render();
}

function matches(i) {
  const where = $("fwhere").value, film = $("ffilm").value, lens = $("flens").value;
  return (!where || (where === "local") === !!i.local) &&
    (!film || (i.local && (i.local.film_simulation || "Unknown") === film)) &&
    (!lens || (i.local && i.local.lens === lens));
}

function render() {
  view = items.filter(matches);
  const onCamOnly = items.filter(i => !i.local).length;
  $("libmeta").textContent = `${view.length} shown · ${items.length - onCamOnly} downloaded · ${onCamOnly} only on camera` +
    (updated ? ` · camera synced ${updated.replace("T", " ").slice(0, 16)}` : "");
  $("gallery").innerHTML = items.length ? view.map(tile).join("")
    : `<p class="empty">Nothing yet. Press Sync on the Camera tab to fetch thumbnails.</p>`;
  renderSelectionBar(onCamOnly);
}

function thumb(i) {
  // Downloaded: the library thumbnail knows the photo's rotation; otherwise the camera's cached one.
  if (i.local && i.local.thumb) return {url: "/thumbs/library/" + encodeURIComponent(i.local.thumb), style: rotateStyle(i.local.orientation)};
  return {url: i.camera_thumb && "/thumbs/camera/" + encodeURIComponent(i.camera_thumb), style: ""};
}

function caption(i) {
  const r = i.local;
  if (r) return [r.film_simulation, fstop(r.f_number), shutter(r.exposure_time), r.iso && "ISO " + r.iso].filter(Boolean).join(" · ");
  const when = (i.captured || "").replace(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2}).*/, "$1-$2-$3 $4:$5");
  return [i.name, when].filter(Boolean).join(" · ");
}

function tile(i, n) {
  const {url, style} = thumb(i), sel = selected.has(i.key);
  return `<button class="ph${sel ? " sel" : ""}" type="button" data-n="${n}" aria-pressed="${sel}">
    <div class="tb">${url ? `<img loading="lazy" src="${url}" style="${style}" alt="${esc(i.name)}">` : ""}</div>
    ${i.local ? `<span class="badge ok">On laptop</span>` : `<span class="badge">On camera</span><span class="check"></span>`}
    <div class="cap">${esc(caption(i))}</div></button>`;
}

function onTileClick(e) {
  const b = e.target.closest(".ph");
  if (!b) return;
  const i = view[+b.dataset.n];
  if (i.local) {
    const downloaded = view.filter(x => x.local);
    return viewer.open(downloaded.map(x => x.local), downloaded.indexOf(i));
  }
  selected.has(i.key) ? selected.delete(i.key) : selected.add(i.key);
  b.classList.toggle("sel", selected.has(i.key));
  b.setAttribute("aria-pressed", selected.has(i.key));
  renderSelectionBar(items.filter(x => !x.local).length);
}

function renderSelectionBar(onCamOnly) {
  const n = selected.size;
  $("selbar").classList.toggle("on", onCamOnly > 0);
  $("selcount").textContent = n ? `${n} selected` : "Click photos on the camera to select them";
  $("seldl").disabled = $("selclear").disabled = !n;
}

async function downloadSelected() {
  const r = await api("/api/download", {keys: [...selected]});
  if (r.error) return alert(r.error);
  selected.clear();
  render();
  location.hash = "camera";
  refresh();
}
