// Small helpers shared by every module.
export const $ = id => document.getElementById(id);

export const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

export const shutter = t => !t ? null : t < 0.5 ? "1/" + Math.round(1 / t) : (+t.toFixed(1)) + "s";
export const fstop = f => f ? "f/" + (+f.toFixed(1)) : null;
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// EXIF orientation -> CSS rotation (embedded thumbnails don't carry it themselves)
export const ROT = {3: 180, 6: 90, 8: -90};
export const rotateStyle = o => ROT[o] ? `transform:rotate(${ROT[o]}deg)${o === 3 ? "" : " scale(1.5)"}` : "";

export async function api(path, body) {
  const opts = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
  return (await fetch(path, opts)).json();
}

// localStorage is a per-viewer convenience only; it may be unavailable.
export const prefs = {
  get(key, fallback) { try { return localStorage.getItem(key) ?? fallback; } catch (e) { return fallback; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch (e) {} },
};

export function fillSelect(sel, values, allLabel = "All") {
  const cur = sel.value;
  sel.innerHTML = `<option value="">${allLabel}</option>` +
    [...new Set(values)].sort().map(v => `<option>${esc(v)}</option>`).join("");
  sel.value = cur;
}
