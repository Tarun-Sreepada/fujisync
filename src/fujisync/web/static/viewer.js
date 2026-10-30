// Full-size photo viewer with settings sidebar (browser applies EXIF orientation itself).
import {$, esc, fstop, shutter} from "./util.js";

let photos = [], index = 0;

export function init() {
  $("vclose").onclick = close;
  $("vprev").onclick = () => show(index - 1);
  $("vnext").onclick = () => show(index + 1);
  document.addEventListener("keydown", e => {
    if (!$("viewer").classList.contains("on")) return;
    if (e.key === "Escape") close();
    if (e.key === "ArrowLeft") show(index - 1);
    if (e.key === "ArrowRight") show(index + 1);
  });
}

// rows: library rows (downloaded photos); start: index into rows
export function open(rows, start) {
  photos = rows;
  show(start);
}

function show(i) {
  if (!photos.length) return;
  index = (i + photos.length) % photos.length;
  const p = photos[index];
  $("viewer").classList.add("on");
  $("vload").style.display = "block";
  $("vimg").style.visibility = "hidden";
  $("vimg").onload = () => { $("vload").style.display = "none"; $("vimg").style.visibility = "visible"; };
  $("vimg").src = "/api/file?path=" + encodeURIComponent(p.path);
  $("vname").textContent = p.name;
  $("vkv").innerHTML = details(p).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
}

function close() {
  $("viewer").classList.remove("on");
  $("vimg").src = "";
}

function details(p) {
  const ev = p.exposure_comp;
  return [
    ["Taken", (p.date_taken || "").replace(/^(\d+):(\d+):(\d+)/, "$1-$2-$3")],
    ["Camera", [p.make, p.model].filter(Boolean).join(" ")],
    ["Lens", p.lens],
    ["Focal length", p.focal_length && `${+p.focal_length.toFixed(1)}mm${p.focal_length_35mm ? ` (${p.focal_length_35mm}mm equiv.)` : ""}`],
    ["Exposure", [fstop(p.f_number), shutter(p.exposure_time), p.iso && "ISO " + p.iso].filter(Boolean).join(" · ")],
    ["Exposure comp.", ev != null ? (ev > 0 ? "+" : "") + (+ev.toFixed(1)) + " EV" : null],
    ["Mode", p.exposure_program],
    ["Film simulation", p.film_simulation],
    ["Grain", [p.grain_roughness, p.grain_size && p.grain_size !== "Off" && p.grain_size].filter(Boolean).join(", ")],
    ["Color Chrome", p.color_chrome],
    ["Color Chrome FX Blue", p.color_chrome_blue],
    ["Dynamic range", p.development_dynamic_range],
    ["White balance", p.white_balance],
    ["Shutter", p.shutter_type],
    ["Size", p.width && `${p.width}×${p.height} · ${(p.size / 1048576).toFixed(1)} MB`],
    ["File", p.path],
  ].filter(([, v]) => v);
}
