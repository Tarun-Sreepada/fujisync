// Live tab: MJPEG stream, shutter, and the post-shot review overlay.
import {$, api, plural, prefs} from "./util.js";
import {onStatus, refresh, startJob} from "./status.js";

let liveOn = false, shots = 0, streaming = false, visible = false, reviewTimer = null, exposureTimer = null;
let usb = false;  // live view over the USB cable (X WEBCAM mode): no shutter or exposure controls

export function init() {
  $("livestart").onclick = () => startJob("/api/live/start");
  $("livestop").onclick = async () => { await api("/api/live/stop", {}); refresh(); };
  $("shoot").onclick = shoot;
  $("liveimg").onerror = () => { streaming = false; refresh(); };
  document.addEventListener("keydown", e => {
    if (e.code === "Space" && visible && liveOn && !usb && e.target === document.body) { e.preventDefault(); shoot(); }
  });
  $("reviewsecs").value = prefs.get("reviewSecs", "1");
  $("reviewsecs").onchange = e => prefs.set("reviewSecs", e.target.value);
  $("exposure").addEventListener("click", onStepClick);
  $("usbsize").onchange = $("usbquality").onchange = setUsbSettings;
  onStatus(render);
}

export function setVisible(v) { visible = v; syncStream(); }

function render(s) {
  if (s.transport === "usb" && !usb) {
    usb = true;
    $("liveidlehint").textContent = "Camera on, Connection Mode set to X WEBCAM, cable plugged in. Start connects over USB (~2 s).";
  }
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
  $("exposure").classList.toggle("on", liveOn && !usb);
  $("usbctl").classList.toggle("on", usb);
  pollExposure(liveOn && visible && !usb);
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

// ---- exposure controls ----
function pollExposure(on) {
  if (on && !exposureTimer) { loadExposure(); exposureTimer = setInterval(loadExposure, 2000); }
  if (!on && exposureTimer) { clearInterval(exposureTimer); exposureTimer = null; }
}

async function loadExposure() {
  const r = await api("/api/live/exposure");
  if (!r.error) showExposure(r);
}

function showExposure(e) {
  document.querySelectorAll("#exposure .ctl[data-setting]").forEach(ctl => {
    ctl.querySelector(".val").textContent = e[ctl.dataset.setting] ?? "–";
  });
  $("isoval").textContent = e.iso ?? "–";
}

async function onStepClick(e) {
  const btn = e.target.closest(".step");
  if (!btn) return;
  const setting = btn.closest(".ctl").dataset.setting;
  btn.disabled = true;
  const r = await api("/api/live/step", {setting, delta: +btn.dataset.delta});
  btn.disabled = false;
  if (r.error) message(r.error, true);
  else showExposure(r);
}

function message(text, isError = false) {
  $("livemsg").className = isError ? "livemsg err" : "livemsg";
  $("livemsg").textContent = text;
}

function renderJobMessage(job) {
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

// Freeze on the frame from the shutter press for N seconds, then back to live.
function review() {
  const secs = +$("reviewsecs").value;
  if (!secs) return;
  const box = $("stagebox"), img = $("reviewimg");
  img.onload = () => {
    box.classList.add("reviewing");
    clearTimeout(reviewTimer);
    reviewTimer = setTimeout(() => box.classList.remove("reviewing"), secs * 1000);
  };
  img.src = "/api/live/last-shot.jpg?" + Date.now();
}
