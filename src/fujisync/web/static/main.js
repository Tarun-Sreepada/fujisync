// Entry point: theme toggle, tab routing (#camera, #live, #library, #stats), module wiring.
import {$, prefs} from "./util.js";
import {refresh} from "./status.js";
import * as camera from "./camera.js";
import * as live from "./live.js";
import * as library from "./library.js";
import * as stats from "./stats.js";
import * as viewer from "./viewer.js";

const PAGES = {camera, live, library, stats};

function initTheme() {
  const saved = prefs.get("theme", null);
  if (saved) document.documentElement.dataset.theme = saved;
  $("theme").onclick = () => {
    const dark = document.documentElement.dataset.theme
      ? document.documentElement.dataset.theme === "dark"
      : matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "light" : "dark";
    prefs.set("theme", document.documentElement.dataset.theme);
  };
}

function show(page) {
  if (!PAGES[page]) page = "camera";
  document.querySelectorAll("nav .tab").forEach(t => t.setAttribute("aria-selected", t.dataset.page === page));
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("on", p.id === page));
  Object.entries(PAGES).forEach(([name, mod]) => mod.setVisible?.(name === page));
}

initTheme();
Object.values(PAGES).forEach(m => m.init());
viewer.init();
document.querySelectorAll("nav .tab").forEach(t => t.onclick = () => { location.hash = t.dataset.page; });
addEventListener("hashchange", () => show(location.hash.slice(1)));
show(location.hash.slice(1));
refresh();
