// Camera tab: pairing status, sync buttons, activity log.
import {$, esc} from "./util.js";
import {onStatus, startJob} from "./status.js";

export function init() {
  $("pairbtn").onclick = () => startJob("/api/pair");
  $("syncbtn").onclick = () => startJob("/api/sync");
  $("indexbtn").onclick = () => startJob("/api/index");
  onStatus(render);
}

function render(s) {
  renderPairing(s.paired);
  $("dest").textContent = s.dest;
  $("stale").classList.toggle("on", !!s.stale);
  renderJob(s.job);
}

function renderPairing(p) {
  $("pairdot").classList.toggle("ok", !!p);
  $("pairtext").textContent = p ? `Paired with ${p.name || "camera"}` : "No camera paired yet";
  $("pairinfo").innerHTML = p ? `<dt>Firmware</dt><dd>${esc(p.firmware || "?")}</dd><dt>Bluetooth</dt><dd>${esc(p.address)}</dd>` : "";
  $("pairbtn").textContent = p ? "Pair again" : "Pair";
}

function renderJob(j) {
  ["pairbtn", "syncbtn", "indexbtn"].forEach(id => $(id).disabled = j.running);
  const line = $("jobline");
  if (j.running) { line.className = "jobline"; line.innerHTML = `<span class="spinner"></span>${esc(j.name)} in progress…`; }
  else if (j.error) { line.className = "jobline err"; line.textContent = `${j.name} failed: ${j.error}`; }
  else if (j.name) { line.className = "jobline ok"; line.textContent = `${j.name} finished.`; }
  else { line.className = "jobline"; line.textContent = "Idle"; }
  const log = $("log");
  const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 4;
  log.textContent = j.log.join("\n");
  if (atBottom) log.scrollTop = log.scrollHeight;
}
