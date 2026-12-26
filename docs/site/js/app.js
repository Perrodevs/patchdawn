/* Addresses, navigation, preferences and shared clicks. */
(function () {
  "use strict";
  var t = PD.t, esc = PD.esc, root = document.documentElement, body = document.body, main = document.getElementById("main"), $ = function (q, el) { return (el || document).querySelector(q); };
  var WORDS = {
    skip: ["Saltar al contenido", "Skip to content"], searchHint: ["Busca o pregunta", "Search or ask"], contents: ["Contenido de la guía", "Guide contents"], language: ["Idioma", "Language"],
    menu: ["Menú", "Menu"], motionOn: ["Pausar las animaciones", "Pause animations"], motionOff: ["Reanudar las animaciones", "Resume animations"], day: ["Usar colores claros", "Use light colors"], night: ["Usar colores oscuros", "Use dark colors"], title: ["Guía de PatchDawn", "PatchDawn guide"]
  };
  var OLD = { inicio: "", instalacion: "start/install", modelo: "start/connect", chat: "start/chat", historial: "goals/recover", perfiles: "customize/profiles", proyectos: "start/project", problemas: "fix", comandos: "commands", simulador: "terminal", novedades: "versions/history" };
  var now = { path: null }, spots = {}, clicked = false, small, first = true;

  PD.say = function (text) { var box = $("#say"); box.textContent = ""; setTimeout(function () { box.textContent = text; }, 40); };

  function read() {
    var hash = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
    if (hash in OLD) hash = PD.lang + "/" + OLD[hash];
    var parts = hash.split("/").filter(Boolean);
    if (parts[0] === "es" || parts[0] === "en") PD.lang = parts.shift();
    return parts;
  }
  function chrome(parts) {
    root.lang = PD.lang; PD.store.set("lang", PD.lang);
    document.querySelectorAll("[data-t]").forEach(function (e) { e.textContent = t(WORDS[e.dataset.t]); });
    document.querySelectorAll("[data-label]").forEach(function (e) { e.setAttribute("aria-label", t(WORDS[e.dataset.label])); });
    document.querySelectorAll("[data-route]").forEach(function (e) { e.href = PD.href(e.dataset.route); });
    document.querySelectorAll("[data-lang]").forEach(function (e) { e.href = PD.href(parts.join("/"), e.dataset.lang); if (e.dataset.lang === PD.lang) e.setAttribute("aria-current", "true"); else e.removeAttribute("aria-current"); e.setAttribute("aria-label", e.dataset.lang === "es" ? "Español" : "English"); });
    var brand = $(".brand"); brand.setAttribute("aria-label", t(["PatchDawn, inicio", "PatchDawn, home"]));
    var ask = $(".ask"), mac = /Mac|iP/.test(navigator.platform); $("kbd", ask).textContent = mac ? "⌘K" : "Ctrl K"; ask.setAttribute("aria-label", t(WORDS.searchHint));
    var menu = $("[data-act=menu]"); menu.innerHTML = PD.icon("menu"); menu.setAttribute("aria-label", t(WORDS.menu));
    prefs(); nav(parts); foot();
  }
  function prefs() {
    var m = $("[data-act=motion]"), th = $("[data-act=theme]"), night = root.dataset.theme !== "day";
    m.innerHTML = PD.icon(PD.motion ? "pause" : "play"); m.title = t(PD.motion ? WORDS.motionOn : WORDS.motionOff); m.setAttribute("aria-label", m.title);
    th.innerHTML = PD.icon(night ? "sun" : "moon"); th.title = t(night ? WORDS.day : WORDS.night); th.setAttribute("aria-label", th.title);
  }
  function nav(parts) {
    var html = "";
    PD.groupsNav.forEach(function (g) {
      html += "<h2>" + esc(t(g[0])) + "</h2><ul>" + g[1].map(function (id) {
        var a = PD.areaById[id], here = parts[0] === id, kids = "";
        if (here && id === "commands") kids = Object.keys(PD.groups).map(function (k) { var c = parts[1] && PD.byName[parts[1]]; return c && c.group === k ? PD.commands.filter(function (x) { return x.group === k; }).map(function (x) { return link("commands/" + x.name, "<code>/" + x.name + "</code>", parts[1] === x.name); }).join("") : ""; }).join("");
        else if (here) kids = a.articles.map(function (x) { return link(id + "/" + x.id, esc(t(x.title)), parts[1] === x.id); }).join("");
        return "<li>" + link(id, esc(t(a.title)), here && !parts[1], true).slice(4, -5) + (kids ? "<ul>" + kids + "</ul>" : "") + "</li>";
      }).join("") + "</ul>";
    });
    var box = $(".side nav"), at = box.scrollTop; box.innerHTML = html; box.scrollTop = at;
    var cur = $("[aria-current=page]", box); if (cur) { var r = cur.getBoundingClientRect(), b = box.getBoundingClientRect(); if (r.top < b.top || r.bottom > b.bottom) box.scrollTop += r.top - b.top - b.height / 3; }
    var p = PD.progress(); $(".dawn span").textContent = p.done ? p.done + t([" de ", " of "]) + p.all + t([" lecciones", " lessons"]) : t(["Tu progreso empieza aquí", "Your progress starts here"]);
    if (!small) small = PD.sky($(".dawn canvas"), "dawn", { x: 0.5, y: 0.5, level: 0.16, cell: 5, fps: 6, progress: p.share }); else small.set({ progress: p.share });
  }
  function link(path, label, here, area) { return '<li><a href="' + PD.href(path) + '"' + (here ? ' aria-current="page"' : "") + (!area && PD.isDone(path) ? ' class="seen"' : "") + ">" + "<span>" + label + "</span></a></li>"; }
  function foot() {
    $(".foot").innerHTML = "<div><p>" + t(["Esta guía funciona sin internet. No usa cookies, analíticas ni rastreadores. Tu progreso se guarda solo en este navegador.", "This guide works offline. It uses no cookies, analytics or trackers. Your progress is stored only in this browser."]) + '</p><a href="' + PD.href("versions/published") + '">' + t(["Guía de la versión ", "Guide for version "]) + PD.current + '</a><a href="' + PD.docHref("../README.md") + '">README</a><a href="' + PD.docHref("../LICENSE") + '">' + t(["Licencia MIT", "MIT License"]) + "</a></div>";
  }

  PD.render = function () {
    var parts = read(), key = parts.join("/"), page = PD.resolve(parts);
    if (!page) {
      page = { title: t(["No encontrada", "Not found"]), path: null, html: '<div class="read"><article class="prose"><h1 tabindex="-1">' + t(["Esta página se cayó en el agujero negro", "This page fell into the black hole"]) + "</h1><p>" + t(["El enlace no lleva a ningún lado. ", "The link leads nowhere. "]) + '<a href="' + PD.href("") + '">' + t(["Vuelve al inicio", "Go back to the start"]) + "</a>" + t([" o busca lo que necesitas.", " or search for what you need."]) + '</p><p><button class="button main" type="button" data-act="search">' + t(["Buscar", "Search"]) + "</button></p></article></div>" };
    }
    var same = !first && page.path !== null && page.path === now.path && PD.lang === now.lang && page.section;
    if (!same) {
      if (now.leave) now.leave();
      main.querySelectorAll('canvas').forEach(function (c) { if (c.stopWorld) c.stopWorld(); });
      body.dataset.page = page.path === "" ? "home" : parts[0] || "none";
      main.innerHTML = page.html; now = { path: page.path, lang: PD.lang, leave: page.leave };
      if (page.mount) page.mount(main);
      if (page.path) PD.shown(page.path);
    }
    chrome(parts); document.title = (page.title ? page.title + " · " : "") + t(WORDS.title); shut();
    var target = page.section && document.getElementById(page.section);
    if (target) { target.scrollIntoView(); if (!first) target.focus({ preventScroll: true }); }
    else if (!same) { scrollTo(0, clicked || first ? 0 : spots[key] || 0); if (!first && !page.keepFocus) { var h = $("h1", main); if (h) h.focus({ preventScroll: true }); } }
    clicked = false; first = false; now.key = key;
  };
  addEventListener("hashchange", function (e) { var old = decodeURIComponent((e.oldURL.split("#/")[1] || "")).split("/").slice(1).join("/"); if (spots.last != null) spots[old] = spots.last; PD.render(); });
  addEventListener("scroll", function () { spots.last = scrollY; }, { passive: true });

  function shut() { body.classList.remove("open"); $("[data-act=menu]").setAttribute("aria-expanded", "false"); }
  var acts = {
    menu: function () { var on = body.classList.toggle("open"); $("[data-act=menu]").setAttribute("aria-expanded", on); if (on) { var a = $(".side a"); if (a) a.focus(); } },
    search: function () { PD.finder.open(""); },
    motion: function () { PD.motion = !PD.motion; PD.store.set("motion", PD.motion); root.dataset.motion = PD.motion ? "on" : "off"; prefs(); PD.skies.wake(); document.dispatchEvent(new Event("pd-motion")); PD.say(t(PD.motion ? ["Animaciones activas", "Animations on"] : ["Animaciones en pausa", "Animations paused"])); },
    theme: function () { var next = root.dataset.theme === "day" ? "night" : "day"; root.dataset.theme = next; PD.store.set("theme", next); prefs(); PD.skies.repaint(); }
  };
  function copied(b, ok) {
    if (!ok) return PD.say(t(["No se pudo copiar. Selecciona el texto.", "Could not copy. Select the text."]));
    b.classList.add("done"); PD.say(t(["Copiado", "Copied"])); clearTimeout(b.timer); b.timer = setTimeout(function () { b.classList.remove("done"); }, 1600);
  }
  PD.copy = function (text, b) {
    function old() { var a = document.createElement("textarea"); a.value = text; a.style.cssText = "position:fixed;opacity:0"; body.appendChild(a); a.select(); var ok = false; try { ok = document.execCommand("copy"); } catch (e) { ok = false; } a.remove(); b.focus(); copied(b, ok); }
    if (navigator.clipboard && isSecureContext) navigator.clipboard.writeText(text).then(function () { copied(b, true); }, old); else old();
  };
  document.addEventListener("click", function (e) {
    var el = e.target.closest("[data-act],[data-copy],[data-star],[data-done],a[href^='#/']");
    if (!el) { if (body.classList.contains("open") && !e.target.closest(".side")) shut(); return; }
    if (el.dataset.act) return acts[el.dataset.act]();
    if (el.dataset.copy != null) return PD.copy(el.dataset.copy, el);
    if (el.dataset.star) { var on = !PD.isStar(el.dataset.star); PD.toggle("stars", el.dataset.star, on); el.setAttribute("aria-pressed", on); el.title = t(on ? ["Quitar de favoritos", "Remove from favorites"] : ["Guardar en favoritos", "Save to favorites"]); el.setAttribute("aria-label", el.title); return PD.say(on ? t(["Guardado en favoritos", "Saved to favorites"]) : t(["Quitado de favoritos", "Removed from favorites"])); }
    if (el.dataset.done) { var d = !PD.isDone(el.dataset.done); PD.toggle("done", el.dataset.done, d); PD.labelDone(main); nav(read()); return PD.say(d ? t(["Lección marcada", "Lesson marked"]) : t(["Marca quitada", "Mark removed"])); }
    clicked = true;
    /* Clicking the current section again still moves there. */
    if (el.getAttribute("href") === location.hash) { e.preventDefault(); PD.render(); }
  });
  PD.finished = function (path) { PD.toggle("done", path, true); nav(read()); };
  document.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") { e.preventDefault(); PD.finder.open(""); }
    else if (e.key === "/" && !e.metaKey && !e.ctrlKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && !document.querySelector("dialog[open]")) { e.preventDefault(); PD.finder.open(""); }
    else if (e.key === "Escape" && body.classList.contains("open")) { shut(); $("[data-act=menu]").focus(); }
  });
  PD.calm.addEventListener("change", function (e) { if (PD.store.get("motion", null) === null) { PD.motion = !e.matches; root.dataset.motion = PD.motion ? "on" : "off"; prefs(); PD.skies.wake(); } });
  history.scrollRestoration = "manual";
  PD.render();
})();
