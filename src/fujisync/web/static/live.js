// Live tab: MJPEG stream, shutter, and the post-shot review overlay.
import {$, api, plural, prefs} from "./util.js";
import {onStatus, refresh, startJob} from "./status.js";

let liveOn = false, shots = 0, streaming = false, visible = false, reviewTimer = null, controlsTimer = null;
let usb = false;  // over the USB cable (X WEBCAM mode): no shutter or exposure controls

export function init() {
  $("livestart").onclick = () => startJob("/api/live/start");
  $("livestop").onclick = async () => { await api("/api/live/stop", {}); refresh(); };
  $("shoot").onclick = shoot;
  $("liveimg").onerror = () => { streaming = false; refresh(); };
  document.addEventListener("keydown", e => {
    if (e.code === "Space" && visible && liveOn && !usb && e.target === document.body) { e.preventDefault(); shoot(); }
  });
  $("reviewsecs").value = prefs.get("review", "hold");
  $("reviewsecs").onchange = e => prefs.set("review", e.target.value);
  $("controls").addEventListener("change", onChoose);
  $("reviewimg").onclick = endReview;
  $("usbsize").onchange = $("usbquality").onchange = setUsbSettings;
  onStatus(render);
}

export function setVisible(v) { visible = v; syncStream(); }

function render(s) {
  usb = s.transport === "usb";
  $("liveidlehint").textContent = usb
    ? "Camera found on USB. Set its Connection Mode to X WEBCAM, then start (~2 s)."
    : "Camera on, Bluetooth on, normal shooting screen. Start connects over Bluetooth and Wi-Fi (~20 s). For USB, plug the cable in.";
  liveOn = s.live;
  shots = s.shots;
  $("livestart").disabled = s.job.running;
  syncStream();
  if (s.job.name === "Live view") renderJobMessage(s.job);
}

function syncStream() {
  const want = liveOn && visible;
  if (want && !streaming) { $("liveimg").src = "/api/live.mjpg?" + Date.now(); streaming = true; }
  if (!want && streaming) { $("liveimg").src = ""; streaming = false; }
  $("stagebox").classList.toggle("on", liveOn);
  $("shoot").disabled = !liveOn || usb;
  $("shoot").style.display = usb ? "none" : "";
  $("livestop").disabled = !liveOn;
  $("livestart").style.display = liveOn ? "none" : "";
  $("controls").classList.toggle("on", liveOn && !usb);
  $("usbctl").classList.toggle("on", usb);
  pollControls(liveOn && visible && !usb);
  pollUsb(usb && visible);
}

// ---- USB live-view settings ----
let usbTimer = null;

function pollUsb(on) {
  if (on && !usbTimer) { loadUsb(); usbTimer = setInterval(loadUsb, 30000); }
  if (!on && usbTimer) { clearInterval(usbTimer); usbTimer = null; }
}

async function loadUsb() {
  const r = await api("/api/live/usb");
  if (!r.error) showUsb(r);
}

function showUsb(r) {
  $("usbsize").value = r.size;
  $("usbquality").value = r.quality;
  $("usbbattery").textContent = r.battery == null ? "–" : r.battery + "%";
}

async function setUsbSettings() {
  $("usbsize").disabled = $("usbquality").disabled = true;
  const r = await api("/api/live/usb", {size: $("usbsize").value, quality: $("usbquality").value});
  $("usbsize").disabled = $("usbquality").disabled = false;
  if (r.error) message(r.error, true);
  else showUsb(r);
}

// ---- shooting settings ----
let choosing = false;

function pollControls(on) {
  if (on && !controlsTimer) { loadControls(); controlsTimer = setInterval(loadControls, 2000); }
  if (!on && controlsTimer) { clearInterval(controlsTimer); controlsTimer = null; }
}

const menus = () => document.querySelectorAll("#controls select");

async function loadControls() {
  if (choosing) return;
  const r = await api("/api/live/controls");
  if (!r.error && !choosing) showControls(r);
}

function showControls(r) {
  menus().forEach(sel => {
    const {value, label, options} = r[sel.dataset.setting];
    if (sel === document.activeElement && !sel.disabled) return;  // don't disturb an open menu
    const key = JSON.stringify([label, options]);
    if (sel.dataset.key !== key) {
      const items = options.map(([v, text]) => new Option(v === value && label ? label : text, v));
      sel.replaceChildren(new Option(value == null && label ? label : "Set by camera", ""), ...items);
      sel.options[0].disabled = sel.options[0].hidden = true;
      sel.dataset.key = key;
    }
    sel.value = value ?? "";
    sel.disabled = !options.length;
  });
}

async function onChoose(e) {
  const sel = e.target;
  choosing = true;
  menus().forEach(m => m.disabled = true);
  sel.blur();
  const r = await api("/api/live/choose", {setting: sel.dataset.setting, value: +sel.value});
  choosing = false;
  if (r.error) { message(r.error, true); await loadControls(); }
  else { message(""); showControls(r); }
}

const ERROR_SHOWS_MS = 15000;
let errorUntil = 0;  // the status line, refreshed every few seconds, leaves an error up until then

function message(text, isError = false) {
  errorUntil = isError ? Date.now() + ERROR_SHOWS_MS : 0;
  $("livemsg").className = isError ? "livemsg err" : "livemsg";
  $("livemsg").textContent = text;
}

function renderJobMessage(job) {
  if (liveOn && Date.now() < errorUntil) return;
  if (job.running) message(job.log[job.log.length - 1] || "Connecting…");
  else if (job.error) message("Couldn't start live view: " + job.error, true);
  else if (liveOn && usb) message("Live over USB. Size and quality apply right away.");
  else if (liveOn) message(shots ? `${plural(shots, "shot")} this session · Space to shoot` : "Live. Press Space or the red button to shoot.");
}

async function shoot() {
  if ($("shoot").disabled) return;
  $("shoot").disabled = true;
  flash();
  const r = await api("/api/live/shoot", {});
  if (r.error) message("Shot failed: " + r.error, true);
  else { shots = r.shots; message(`${plural(shots, "shot")} this session · Space to shoot`); review(); }
  $("shoot").disabled = !liveOn;
}

function flash() {
  const box = $("stagebox");
  box.classList.remove("flash");
  void box.offsetWidth;  // restart the animation
  box.classList.add("flash");
}

function endReview() {
  clearTimeout(reviewTimer);
  $("stagebox").classList.remove("reviewing");
}

// Show the frame from the shutter press at once, then the real photo when the camera has it.
// It stays for the chosen time, or until clicked, and the next shot replaces it.
let shotNo = 0;

async function review() {
  const secs = $("reviewsecs").value, img = $("reviewimg"), mine = ++shotNo;
  if (secs === "0") return;
  endReview();
  img.src = "/api/live/last-shot.jpg?" + Date.now();
  $("stagebox").classList.add("reviewing");
  const r = await fetch("/api/live/preview.jpg?" + Date.now(), {cache: "no-store"});
  if (mine !== shotNo) return;
  if (!r.ok) { endReview(); message((await r.json()).error, true); return; }
  const url = URL.createObjectURL(await r.blob());
  if (mine !== shotNo) return URL.revokeObjectURL(url);
  img.onload = () => URL.revokeObjectURL(url);
  img.src = url;
  if (secs !== "hold") reviewTimer = setTimeout(endReview, +secs * 1000);
}
