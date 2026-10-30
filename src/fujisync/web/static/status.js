// Polls /api/status and notifies listeners. Polls fast while a job or live view runs.
import {api} from "./util.js";

const listeners = [];
let timer = null, last = null;

export const onStatus = fn => listeners.push(fn);
export const current = () => last;

export async function refresh() {
  const s = await api("/api/status");
  const prev = last;
  last = s;
  listeners.forEach(fn => fn(s, prev));
  schedule(s);
  return s;
}

function schedule(s) {
  const busy = s.job.running || s.live;
  clearTimeout(timer);
  timer = setTimeout(refresh, s.job.running ? 700 : busy ? 3000 : 15000);
}

// True when a job was running last time and has finished now.
export const jobJustFinished = (s, prev) => prev && prev.job.running && !s.job.running;

export async function startJob(path, body = {}) {
  const r = await api(path, body);
  if (r.error) alert(r.error);
  return refresh();
}
