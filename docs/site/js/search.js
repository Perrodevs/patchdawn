/* Search by intent, in both languages, without a network. */
(function () {
  "use strict";
  var t = PD.t, esc = PD.esc;
  var STOP = new Set(("vez nada solo pasa quisiera necesito ayuda a al algo algun alguna ante aqui asi aun como con cual cuando cuanto de del desde donde el ella ellos en entre era es esa ese eso esta estan estas este esto estoy fue ha haber hace hacer hacerlo hago hay he la las le les lo los mas me mi mis muy ni no nos o para pero poder por porque puede puedo pues que quien quiero se ser si sin sobre su sus tan te tengo tiene toda todo todos tu tus un una uno unos usar uso y ya yo patchdawn pd " +
    "instead keeps keep about am an and any are as at be been but by can could did do does for from get had has have how i if in into is it its just make me my of on or our please should so some that the their them then there these they this to too use was we what when where which who why will with would you your want need").split(" "));
  var SAME = [
    "conversacion chat charla platica platicar conversar mensaje mensajes message messages conversation session sesion", "recuperar recover encontrar find buscar search volver restore retomar resume hallar", "borrar eliminar quitar delete remove erase forget olvidar",
    "fondo tema mundo background theme world wallpaper apariencia", "error fallo falla bug problema problem issue arreglar corregir fix reparar", "ia ai modelo model llm", "ajuste ajustes configuracion configurar opcion preferencia setting settings configure option",
    "internet conexion red network online conectar connect", "lento tarda demora slow lag rapido velocidad speed fast", "deshacer revertir undo revert regresar", "archivo fichero file documento document",
    "nombre renombrar titulo rename name title", "permiso permisos autorizar aprobar permission approve allow", "estudiar aprender study learn repasar", "examen exam", "privacidad privado privacy private seguridad security seguro safe",
    "prueba pruebas probar test tests testing", "memoria ram memory", "guardar save salvar respaldo backup", "salir cerrar exit quit close", "instalar install instalacion setup descargar download", "actualizar update version upgrade", "letrero banner logo logotipo", "color colores colors", "codigo programar programa code coding app aplicacion", "explicar explain entender understand", "pista pistas hint hints", "web website sitio html", "noche night overnight dormir sleep", "compartir enviar mandar share send exportar export", "tamano espacio size disk disco pesa ocupa", "espera esperando pensando pensar atorado congelado trabado stuck frozen waiting hang thinking", "varios varias several multiple lineas", "carpeta folder directorio directory proyecto project repositorio repo repository", "cambio cambios change changes diff modificacion edit", "computadora ordenador compu mac laptop equipo computer machine"
  ];
  function flat(text) { return String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); }
  var ENDS = "amientos imientos amiento imiento aciones iciones acion icion iendolo andolo iendo ando arlos arlas erlos erlas irlos irlas arlo arla erlo erla irlo irla arme erme irme aron ieron adas idas ados idos ada ida ado ido ations ation ings ing ions ion ers er ed ar ir es as os a e o s".split(" ");
  function stem(word) {
    for (var i = 0; i < ENDS.length; i++) { var e = ENDS[i]; if (word.length - e.length >= 3 && word.slice(-e.length) === e) return word.slice(0, -e.length); }
    return word;
  }
  function words(text) { return flat(text).split(/[^a-z0-9.+]+/).map(function (w) { return w.replace(/^\.+|\.+$/g, ""); }).filter(Boolean); }
  var kin = {};
  SAME.forEach(function (line) { var set = line.split(" ").map(stem); set.forEach(function (w) { kin[w] = (kin[w] || []).concat(set); }); });

  function near(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return false;
    var prev = [], i, j; for (j = 0; j <= b.length; j++) prev[j] = j;
    for (i = 1; i <= a.length; i++) {
      var row = [i], best = i;
      for (j = 1; j <= b.length; j++) {
        row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], prev[j - 1]);
        best = Math.min(best, row[j]);
      }
      if (best > max) return false; prev = row;
    }
    return prev[b.length] <= max;
  }

  var cache = {};
  function build(lang) {
    if (cache[lang]) return cache[lang];
    var n = lang === "en" ? 1 : 0, docs = [];
    function split(text) { return (text || "").split(";").map(function (a) { return a.trim(); }).filter(Boolean); }
    function phrases(asks) { return asks.map(function (a) { return words(a).filter(function (w) { return !STOP.has(w); }).map(stem); }); }
    function pick(p) { return Array.isArray(p) ? p[n] : p; }
    function add(doc, fields) {
      doc.terms = new Map(); doc.phrases = fields.phrases || [];
      fields.list.forEach(function (f) {
        words(f[0]).forEach(function (w) { var s = STOP.has(w) && f[1] < 6 ? null : stem(w); if (s) doc.terms.set(s, Math.max(doc.terms.get(s) || 0, f[1])); });
      });
      doc.names = words(doc.name || ""); docs.push(doc);
    }
    PD.commands.forEach(function (c) {
      var asks = split(c.ask && c.ask.join("; "));
      add({ type: "command", path: "commands/" + c.name, name: c.name, title: "/" + c.name, sub: pick(c.title), command: c }, {
        list: [[c.name, 9], [pick(c.title), 5], [asks.join(" "), 4], [pick(c.about), 1.6], [c.use.map(function (u) { return u[0] + " " + pick(u[1]); }).join(" "), 1.2]],
        phrases: phrases(asks)
      });
    });
    PD.areas.forEach(function (area) {
      area.articles.forEach(function (a) {
        var asks = split(PD.asks[area.id + "/" + a.id]), body = pick(a.body), type = area.id === "fix" ? "fix" : area.id === "academy" ? "mission" : "guide", heads = [];
        body.split(/\n(?=## )/).forEach(function (part, index) {
          var h = /^## (.+?)\s*\{#([\w-]+)\}/.exec(part); if (!h) return;
          heads.push(h[1]);
          add({ type: "section", path: area.id + "/" + a.id + "/" + h[2], title: PD.plain(h[1]), sub: pick(a.title), parent: area.id + "/" + a.id }, { list: [[h[1], 3.4], [pick(a.title), 1.4], [PD.plain(part), 1]] });
        });
        add({ type: type, path: area.id + "/" + a.id, title: pick(a.title), sub: pick(a.summary), area: pick(area.title) }, { list: [[pick(a.title), 5.4], [pick(a.summary), 2.6], [heads.join(" "), 2], [(a.says || []).join(" "), 2], [asks.join(" "), 4], [PD.plain(body), 1]], phrases: phrases(asks) });
      });
      if (!area.articles.length) add({ type: "guide", path: area.id, title: pick(area.title), sub: pick(area.short) }, { list: [[pick(area.title), 5], [pick(area.short), 2.4]] });
    });
    (PD.glossary || []).forEach(function (g) {
      add({ type: "term", path: "glossary/" + g[0], title: pick(g[1]), sub: PD.plain(pick(g[2])) }, { list: [[pick(g[1]), 4], [pick(g[2]), 1.2]] });
    });
    var seen = new Map(); docs.forEach(function (d) { d.terms.forEach(function (_, w) { seen.set(w, (seen.get(w) || 0) + 1); }); });
    return (cache[lang] = { docs: docs, seen: seen, vocabulary: Array.from(seen.keys()) });
  }

  PD.find = function (query, options) {
    options = options || {};
    var index = build(PD.lang), raw = words(query), exact = /^\s*\/([a-z]*)/.exec(flat(query));
    var asked = raw.filter(function (w) { return !STOP.has(w); }); if (!asked.length) asked = raw;
    if (!asked.length) return [];
    var last = raw[raw.length - 1], defines = /^\W*(que es|que son|que significa|what is|what are|what does)\b/.test(flat(query));
    var wants = asked.map(function (w) {
      var s = stem(w), forms = new Map([[s, 1]]);
      (kin[s] || []).forEach(function (k) { if (!forms.has(k)) forms.set(k, 0.62); });
      if (w === last && w.length > 1) index.vocabulary.forEach(function (v) { if (!forms.has(v) && v.indexOf(w) === 0) forms.set(v, 0.72); });
      if (!index.seen.has(s) && w.length > 3) index.vocabulary.forEach(function (v) { if (!forms.has(v) && near(s, v, s.length > 6 ? 2 : 1)) forms.set(v, 0.5); });
      return { word: w, stem: s, forms: forms };
    });
    var total = index.docs.length, hits = [];
    index.docs.forEach(function (d) {
      if (options.type && d.type !== options.type) return;
      var score = 0, covered = 0;
      wants.forEach(function (want) {
        var best = 0;
        want.forms.forEach(function (weight, form) {
          var field = d.terms.get(form); if (!field) return;
          best = Math.max(best, field * weight * Math.log(1 + total / index.seen.get(form)));
        });
        if (best) covered++; score += best;
      });
      if (!score) return;
      var cover = covered / wants.length; score *= 0.25 + 0.75 * cover * cover;
      d.phrases.forEach(function (p) {
        if (!p.length) return;
        var same = wants.filter(function (w) { return p.some(function (x) { return x === w.stem || (kin[w.stem] || []).indexOf(x) >= 0; }); }).length;
        d.bonus = Math.max(d.bonus || 0, same / Math.max(p.length, wants.length));
      });
      if (d.bonus) { score += 26 * d.bonus * d.bonus; d.bonus = 0; }
      if (d.type === "command") {
        if (exact) { if (d.name === exact[1]) score += 400; else if (exact[1] && d.name.indexOf(exact[1]) === 0) score += 200; }
        else if (asked.length === 1 && d.name === asked[0]) score += 60;
      }
      if (d.type === "section") score *= 0.72;
      if (d.type === "term") score *= defines ? 2.6 : asked.length === 1 ? 1.1 : 0.6;
      hits.push({ doc: d, score: score });
    });
    hits.sort(function (a, b) { return b.score - a.score; });
    /* A section stays only when it says more than its own page. */
    var pages = new Map(); hits.forEach(function (h) { pages.set(h.doc.path, h.score); });
    hits = hits.filter(function (h) { return h.doc.type !== "section" || !(pages.get(h.doc.parent) > h.score * 1.5); });
    var floor = hits.length ? hits[0].score * 0.16 : 0;
    return hits.filter(function (h) { return h.score >= floor; }).slice(0, options.limit || 40).map(function (h) { return Object.assign({ score: h.score }, h.doc); });
  };

  /* Look up a pasted message among the real messages of the program. */
  PD.lookup = function (message) {
    var said = words(message).filter(function (w) { return w.length > 2; }); if (!said.length) return [];
    var bag = new Set(said), found = [];
    function test(text, item) {
      var known = words(text).filter(function (w) { return w.length > 2; }); if (!known.length) return;
      var same = known.filter(function (w) { return bag.has(w); }).length, share = same / known.length;
      if (share >= 0.55 && same >= Math.min(2, known.length)) found.push(Object.assign({ says: text, score: share * Math.sqrt(same) }, item));
    }
    PD.areaById.fix.articles.forEach(function (a) { (a.says || []).forEach(function (s) { test(s, { path: "fix/" + a.id, title: t(a.title), text: t(a.summary) }); }); });
    PD.commands.forEach(function (c) { (c.err || []).forEach(function (e) { if (typeof e[0] === "string") test(e[0], { path: "commands/" + c.name, title: "/" + c.name, text: t(e[1]) }); }); });
    found.sort(function (a, b) { return b.score - a.score; });
    var seen = {}; return found.filter(function (f) { var key = f.text; if (seen[key]) return false; return (seen[key] = true); }).slice(0, 3);
  };

  function mark(text, query) {
    var stems = words(query).filter(function (w) { return !STOP.has(w); }).map(stem).filter(function (s) { return s.length > 2; });
    return String(text).split(/(\s+)/).map(function (part) {
      var plain = words(part)[0];
      return plain && stems.some(function (s) { return plain.indexOf(s) === 0; }) ? "<mark>" + esc(part) + "</mark>" : esc(part);
    }).join("");
  }
  PD.hit = function (doc, query, extra) {
    var title = doc.type === "command" ? "<code>" + esc(doc.title) + "</code>" : mark(doc.title, query || "");
    return '<a class="hit" href="' + PD.href(doc.path) + '"' + (extra || "") + "><b>" + title + "</b>" + (doc.type === "command" && doc.command.since ? "<em>" + t(["desde ", "since "]) + doc.command.since + "</em>" : "") + "<small>" + mark(doc.sub, query || "") + "</small></a>";
  };

  /* The dialog. Focus stays in the box while arrows move through the results. */
  var box, GROUPS = [["command", ["Comandos", "Commands"], 5], ["guide", ["Guías", "Guides"], 5], ["fix", ["Problemas", "Problems"], 3], ["mission", ["Misiones", "Missions"], 2], ["section", ["Dentro de una guía", "Inside a guide"], 4], ["term", ["Glosario", "Glossary"], 2]];
  var EXAMPLES = [["cómo recuperar una conversación", "how to recover a conversation"], ["qué modelo cabe en mi computadora", "which model fits my computer"], ["deshacer un cambio", "undo a change"], ["estudiar para un examen", "study for an exam"]];
  function options() { return Array.from(box.querySelectorAll("[role=option]")); }
  function choose(n) {
    var all = options(), input = box.querySelector("input"); if (!all.length) { input.removeAttribute("aria-activedescendant"); return; }
    n = (n + all.length) % all.length;
    all.forEach(function (o, i) { o.setAttribute("aria-selected", i === n); });
    input.setAttribute("aria-activedescendant", all[n].id); all[n].scrollIntoView({ block: "nearest" });
  }
  function current() { return options().findIndex(function (o) { return o.getAttribute("aria-selected") === "true"; }); }
  function render(query) {
    var html = "", id = 0, list = box.querySelector(".hits");
    function option(doc) { return PD.hit(doc, query, ' role="option" id="hit-' + id++ + '" tabindex="-1" aria-selected="false"'); }
    function group(title, inner) { return '<div role="group" aria-label="' + esc(title) + '"><h3 role="presentation">' + esc(title) + "</h3>" + inner + "</div>"; }
    if (!query.trim()) {
      var recent = PD.store.get("recent", []).map(PD.page).filter(Boolean).slice(0, 4);
      if (recent.length) html += group(t(["Visto hace poco", "Recently viewed"]), recent.map(option).join(""));
      html += '<div class="try"><p>' + t(["Pregunta con tus palabras", "Ask in your own words"]) + "</p>" + EXAMPLES.map(function (e) { return '<button type="button" class="chip" data-query="' + esc(t(e)) + '">' + esc(t(e)) + "</button>"; }).join("") + "</div>";
    } else {
      var found = PD.find(query), by = {};
      found.forEach(function (d) { (by[d.type] = by[d.type] || []).push(d); });
      GROUPS.filter(function (g) { return by[g[0]]; }).sort(function (a, b) { return by[b[0]][0].score - by[a[0]][0].score; }).forEach(function (g) { html += group(t(g[1]), by[g[0]].slice(0, g[2]).map(option).join("")); });
      if (!found.length) html = '<p class="none">' + t(["Nada coincide con «", "Nothing matches “"]) + esc(query) + t(["». Prueba con una sola palabra, como «chat», «modelo» o «deshacer».", "”. Try a single word, such as “chat”, “model” or “undo”."]) + "</p>";
      PD.say(found.length ? found.length + t([" resultados", " results"]) : t(["Sin resultados", "No results"]));
    }
    list.innerHTML = html; list.scrollTop = 0; if (query.trim()) choose(0);
  }
  PD.finder = {
    open: function (query) {
      box = document.getElementById("finder");
      if (box.open) return;
      box.setAttribute("aria-label", t(["Buscar en la guía", "Search the guide"]));
      box.innerHTML = '<form method="dialog"><span aria-hidden="true">›</span><input type="text" role="combobox" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go" aria-expanded="true" aria-autocomplete="list" aria-controls="hits" aria-label="' + t(["Busca o pregunta", "Search or ask"]) + '" placeholder="' + t(["¿Qué quieres hacer?", "What do you want to do?"]) + '"><button class="icon" type="submit" aria-label="' + t(["Cerrar", "Close"]) + '">' + PD.icon("close") + '</button></form><div class="hits" id="hits" role="listbox" aria-label="' + t(["Resultados", "Results"]) + '"></div><p class="keys"><span><kbd>↑</kbd> <kbd>↓</kbd> ' + t(["elegir", "choose"]) + "</span><span><kbd>Enter</kbd> " + t(["abrir", "open"]) + "</span><span><kbd>Esc</kbd> " + t(["cerrar", "close"]) + "</span></p>";
      box.showModal();
      var input = box.querySelector("input"), wait;
      input.value = query || ""; render(input.value); input.focus(); input.select();
      input.oninput = function () { clearTimeout(wait); wait = setTimeout(function () { render(input.value); }, 50); };
      input.onkeydown = function (e) {
        if (e.isComposing) return;
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); var at = current(); choose(at < 0 ? (e.key === "ArrowDown" ? 0 : -1) : at + (e.key === "ArrowDown" ? 1 : -1)); }
        else if (e.key === "Enter") { e.preventDefault(); clearTimeout(wait); if (input.value.trim()) render(input.value); var o = options()[Math.max(0, current())]; if (o) { PD.finder.close(); location.hash = o.getAttribute("href"); } }
      };
      box.onclick = function (e) {
        var chip = e.target.closest("[data-query]");
        if (chip) { input.value = chip.dataset.query; render(input.value); input.focus(); }
        else if (e.target === box || e.target.closest(".hit")) PD.finder.close();
      };
    },
    close: function () { if (box && box.open) box.close(); }
  };
})();
