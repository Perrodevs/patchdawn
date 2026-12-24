/* Runs before the first paint. Sets language and theme without a flash. */
var PD = { areas: [], worldFrames: {}, missions: [], commands: [] };

PD.store = (function () {
  var key = "patchdawn-guide", data = {};
  try { data = JSON.parse(localStorage.getItem(key)) || {}; } catch (e) { data = {}; }
  if (typeof data !== "object" || Array.isArray(data)) data = {};
  return {
    get: function (name, fallback) { return name in data ? data[name] : fallback; },
    set: function (name, value) {
      data[name] = value;
      try { localStorage.setItem(key, JSON.stringify(data)); } catch (e) { /* private window */ }
    },
    clear: function () {
      ["done", "stars", "recent"].forEach(function (n) { delete data[n]; });
      try { localStorage.setItem(key, JSON.stringify(data)); } catch (e) { /* private window */ }
    }
  };
})();

(function () {
  var root = document.documentElement, match = /^#\/(es|en)(\/|$)/.exec(location.hash);
  var spoken = (navigator.language || "es").slice(0, 2) === "en" ? "en" : "es";
  PD.lang = match ? match[1] : PD.store.get("lang", spoken);
  PD.calm = matchMedia("(prefers-reduced-motion: reduce)");
  root.lang = PD.lang;
  root.dataset.theme = PD.store.get("theme", "night");
  /* The system setting wins until the reader chooses. */
  PD.motion = PD.store.get("motion", !PD.calm.matches);
  root.dataset.motion = PD.motion ? "on" : "off";
})();

/* A pair is [Spanish, English]. Anything else is shared by both languages. */
PD.t = function (pair) { return Array.isArray(pair) ? pair[PD.lang === "en" ? 1 : 0] : pair; };
PD.esc = function (text) {
  return String(text).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
};
PD.href = function (path, lang) { return "#/" + (lang || PD.lang) + (path ? "/" + path : ""); };
