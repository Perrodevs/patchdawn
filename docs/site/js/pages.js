/* What each address shows. Every page is a title, HTML and an optional mount step. */
(function () {
  "use strict";
  var t = PD.t, esc = PD.esc, S = {
    since: ["desde ", "since "], done: ["Entendido", "Understood"], undo: ["Quitar la marca", "Remove the mark"],
    star: ["Guardar en favoritos", "Save to favorites"], unstar: ["Quitar de favoritos", "Remove from favorites"]
  };
  PD.embeds = PD.embeds || {};

  PD.isDone = function (path) { return PD.store.get("done", []).indexOf(path) >= 0; };
  PD.isStar = function (path) { return PD.store.get("stars", []).indexOf(path) >= 0; };
  PD.toggle = function (list, path, on) {
    var all = PD.store.get(list, []).filter(function (p) { return p !== path; });
    if (on) all.push(path);
    PD.store.set(list, all);
  };
  /* Lessons that count toward progress. */
  PD.lessons = function () {
    var out = []; PD.areas.forEach(function (a) { if (a.id !== "versions") a.articles.forEach(function (x) { out.push(a.id + "/" + x.id); }); }); return out;
  };
  PD.progress = function () { var all = PD.lessons(), done = all.filter(PD.isDone).length; return { done: done, all: all.length, share: done / all.length }; };
  /* Turn a stored address into something the search can show. */
  PD.page = function (path) {
    var p = path.split("/"), area = PD.areaById[p[0]]; if (!area) return null;
    if (p[0] === "commands" && p[1]) { var c = PD.byName[p[1]]; return c ? { type: "command", path: path, title: "/" + c.name, sub: t(c.title), command: c } : null; }
    if (!p[1]) return { type: "guide", path: path, title: t(area.title), sub: t(area.short) };
    var a = area.articles.find(function (x) { return x.id === p[1]; });
    return a ? { type: "guide", path: path, title: t(a.title), sub: t(a.summary) } : null;
  };
  PD.shown = function (path) { PD.store.set("recent", [path].concat(PD.store.get("recent", []).filter(function (p) { return p !== path; })).slice(0, 12)); };

  function star(path) {
    var on = PD.isStar(path);
    return '<button class="icon star" type="button" data-star="' + path + '" aria-pressed="' + on + '" aria-label="' + esc(t(on ? S.unstar : S.star)) + '" title="' + esc(t(on ? S.unstar : S.star)) + '">' + PD.icon("star") + "</button>";
  }
  function rows(items) {
    return '<ol class="index">' + items.map(function (x) {
      return '<li><a href="' + PD.href(x.path) + '"' + (PD.isDone(x.path) ? ' class="seen"' : "") + "><b>" + x.title + "</b><span>" + x.sub + "</span>" + (PD.isDone(x.path) ? '<span class="sr">' + t(S.done) + "</span>" : "") + "</a></li>";
    }).join("") + "</ol>";
  }
  function head(area, extra) {
    return '<header class="sky" data-scene="' + area.scene + '"><canvas aria-hidden="true"></canvas><div><h1 class="block" tabindex="-1">' + esc(t(area.title)) + "</h1><p>" + esc(t(area.short)) + "</p>" + (extra || "") + "</div></header>";
  }
  PD.areaHead = head;
  function mountSky(root) {
    var box = root.querySelector(".sky[data-scene]"); if (!box) return;
    var narrow = innerWidth < 760;
    PD.sky(box.querySelector("canvas"), box.dataset.scene, { x: narrow ? 0.8 : 0.76, y: narrow ? 0.34 : 0.5, cell: 8, fps: 14, progress: 0.62, quiet: box });
  }
  PD.mountEmbeds = function (root) {
    root.querySelectorAll("[data-embed]").forEach(function (box) {
      var make = PD.embeds[box.dataset.embed];
      if (make) make(box, box.dataset.arg); else box.remove();
    });
  };

  /* ── Articles ── */
  function article(area, a, section) {
    var path = area.id + "/" + a.id, at = area.articles.indexOf(a), before = area.articles[at - 1], after = area.articles[at + 1];
    var body = PD.md(t(a.body), new Set(a.id ? [] : [])), minutes = Math.max(1, Math.round(PD.plain(t(a.body)).split(" ").length / 190));
    var next = after ? { path: area.id + "/" + after.id, title: t(after.title) } : nextArea(area);
    var html = '<div class="read"><article class="prose"><p class="crumb"><a href="' + PD.href(area.id) + '">' + esc(t(area.title)) + "</a></p><h1 tabindex=\"-1\">" + esc(t(a.title)) + '</h1><p class="lead">' + PD.inline(t(a.summary)) + '</p><p class="meta"><span>' + minutes + t([" min de lectura", " min read"]) + "</span>" + star(path) + "</p>" + body +
      '<footer class="after"><button class="button main" type="button" data-done="' + path + '" aria-pressed="' + PD.isDone(path) + '"></button><nav aria-label="' + t(["Lección anterior y siguiente", "Previous and next lesson"]) + '">' +
      (before ? '<a class="go back" href="' + PD.href(area.id + "/" + before.id) + '"><small>' + t(["Anterior", "Previous"]) + "</small><b>" + esc(t(before.title)) + "</b></a>" : "<span></span>") +
      (next ? '<a class="go" href="' + PD.href(next.path) + '"><small>' + t(["Siguiente", "Next"]) + "</small><b>" + esc(next.title) + "</b></a>" : "") + "</nav></footer></article>" + toc(path, body) + "</div>";
    return { title: t(a.title), html: html, path: path, section: section, mount: function (root) { anchors(root, path); PD.mountEmbeds(root); spy(root); label(root); } };
  }
  function nextArea(area) {
    var n = PD.areas[PD.areas.indexOf(area) + 1]; return n ? { path: n.id, title: t(n.title) } : null;
  }
  function label(root) { var b = root.querySelector("[data-done]"); if (b) { var on = PD.isDone(b.dataset.done); b.setAttribute("aria-pressed", on); b.classList.toggle("main", !on); b.innerHTML = PD.icon("check") + "<span>" + t(on ? S.done : ["Ya lo entendí", "I got it"]) + "</span>"; b.title = on ? t(S.undo) : ""; } }
  PD.labelDone = label;
  function toc(path, html) {
    var list = [], re = /<h2 id="([\w-]+)"[^>]*>(.*?)<\/h2>/g, m;
    while ((m = re.exec(html))) list.push('<li><a href="' + PD.href(path + "/" + m[1]) + '" data-to="' + m[1] + '">' + m[2].replace(/<a [^>]*>|<\/a>/g, "") + "</a></li>");
    if (list.length < 2) return '<div class="toc"></div>';
    return '<nav class="toc" aria-label="' + t(["En esta página", "On this page"]) + '"><h2>' + t(["En esta página", "On this page"]) + "</h2><ol>" + list.join("") + "</ol></nav>";
  }
  function anchors(root, path) {
    root.querySelectorAll("h2[id]").forEach(function (h) {
      var a = document.createElement("a"); a.className = "anchor"; a.href = PD.href(path + "/" + h.id);
      a.setAttribute("aria-label", t(["Enlace a ", "Link to "]) + h.textContent); a.innerHTML = PD.icon("link"); h.appendChild(a);
    });
  }
  function spy(root) {
    var links = Array.from(root.querySelectorAll(".toc a")); if (!links.length) return;
    var heads = links.map(function (a) { return root.querySelector("#" + a.dataset.to); });
    var watch = new IntersectionObserver(update, { rootMargin: "-76px 0px -60% 0px" });
    heads.forEach(function (h) { watch.observe(h); });
    function update() {
      if (!heads[0].isConnected) return watch.disconnect();
      var at = 0; heads.forEach(function (h, i) { if (h.getBoundingClientRect().top < 190) at = i; });
      if (innerHeight + scrollY >= document.body.scrollHeight - 80) at = heads.length - 1;
      links.forEach(function (a, i) { if (i === at) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    }
    update();
  }

  function areaPage(area) {
    var items = area.articles.map(function (a) { return { path: area.id + "/" + a.id, title: esc(t(a.title)), sub: PD.inline(t(a.summary)) }; });
    return { title: t(area.title), path: area.id, html: head(area) + '<div class="wide">' + rows(items) + "</div>", mount: mountSky };
  }
  PD.rows = rows;

  /* ── Troubleshooting ── */
  function fixPage(area) {
    var items = area.articles.map(function (a) { return { path: "fix/" + a.id, title: esc(t(a.title)), sub: PD.inline(t(a.summary)) }; });
    var html = head(area) + '<div class="wide"><form class="paste"><label for="says">' + t(["Pega aquí el mensaje que ves", "Paste the message you see here"]) + '</label><textarea id="says" rows="2" spellcheck="false" placeholder="Local model unavailable. Check /setup or /doctor."></textarea><p class="hint">' + t(["Se busca en esta página. No se envía a ningún lado.", "It is searched inside this page. Nothing is sent anywhere."]) + '</p><div class="answer" aria-live="polite"></div></form><h2 class="line">' + t(["O elige lo que te pasa", "Or choose what is happening"]) + "</h2>" + rows(items) + "</div>";
    return { title: t(area.title), path: "fix", html: html, mount: function (root) {
      mountSky(root);
      var box = root.querySelector("#says"), out = root.querySelector(".answer"), wait;
      root.querySelector(".paste").onsubmit = function (e) { e.preventDefault(); };
      box.oninput = function () {
        clearTimeout(wait); wait = setTimeout(function () {
          if (!box.value.trim()) { out.innerHTML = ""; return; }
          var found = PD.lookup(box.value);
          if (!found.length) found = PD.find(box.value, { limit: 3 }).map(function (d) { return { path: d.path, title: d.title, text: d.sub, guess: true }; });
          out.innerHTML = found.length ? (found[0].guess ? "<p>" + t(["No reconozco ese mensaje exacto. Quizá ayude:", "I do not recognize that exact message. This may help:"]) + "</p>" : "") + found.map(function (f) {
            return '<div class="found"><p>' + (f.guess ? esc(f.text) : PD.inline(f.text)) + '</p><a href="' + PD.href(f.path) + '">' + esc(f.title) + "</a></div>";
          }).join("") : "<p>" + t(["No encontré nada parecido. Elige un síntoma de la lista.", "Nothing similar was found. Choose a symptom from the list."]) + "</p>";
        }, 180);
      };
    } };
  }

  /* ── Commands ── */
  function where(c) { return c.chat ? t(["En cualquier perfil", "In any profile"]) : t(["Con un proyecto abierto", "With a project open"]); }
  function commandRow(c) {
    return '<li><a href="' + PD.href("commands/" + c.name) + '"><code>/' + c.name + "</code><span>" + esc(t(c.title)) + (c.since ? ' <em class="tag">' + t(S.since) + c.since + "</em>" : "") + "</span>" + PD.reach(c.reach, true) + "</a></li>";
  }
  function explorer(area) {
    var html = head(area) + '<div class="wide explorer"><form class="asker" role="search"><span aria-hidden="true">›</span><input type="text" id="find-command" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="' + t(["Busca un comando por lo que quieres hacer", "Search for a command by what you want to do"]) + '" placeholder="' + t(["cómo recuperar una conversación", "how to recover a conversation"]) + '"></form>' +
      '<div class="filters"><label>' + t(["Tema", "Topic"]) + '<select id="by-group"><option value="">' + t(["Todos", "All"]) + "</option>" + Object.keys(PD.groups).map(function (g) { return '<option value="' + g + '">' + esc(t(PD.groups[g])) + "</option>"; }).join("") + "</select></label>" +
      '<label>' + t(["Alcance", "Reach"]) + '<select id="by-reach"><option value="">' + t(["Todos", "All"]) + "</option>" + Object.keys(PD.reaches).map(function (r) { return '<option value="' + r + '">' + esc(t(PD.reaches[r].name)) + "</option>"; }).join("") + "</select></label>" +
      '<label class="check"><input type="checkbox" id="by-chat"> ' + t(["Sin abrir un proyecto", "Without opening a project"]) + '</label><p class="count" role="status"></p></div><div class="list"></div></div>';
    return { title: t(area.title), path: "commands", html: html, mount: function (root) {
      mountSky(root);
      var find = root.querySelector("#find-command"), group = root.querySelector("#by-group"), reach = root.querySelector("#by-reach"), chat = root.querySelector("#by-chat"), list = root.querySelector(".list"), wait;
      var saved = PD.explorer || {}; find.value = saved.q || ""; group.value = saved.g || ""; reach.value = saved.r || ""; chat.checked = !!saved.c;
      function draw() {
        PD.explorer = { q: find.value, g: group.value, r: reach.value, c: chat.checked };
        var q = find.value.trim(), pool = q ? PD.find(q, { type: "command" }).map(function (d) { return d.command; }) : PD.commands;
        pool = pool.filter(function (c) { return (!group.value || c.group === group.value) && (!reach.value || c.reach === reach.value) && (!chat.checked || c.chat); });
        root.querySelector(".count").textContent = pool.length + t([pool.length === 1 ? " comando" : " comandos", pool.length === 1 ? " command" : " commands"]);
        if (!pool.length) list.innerHTML = '<p class="none">' + t(["Ningún comando coincide. ", "No command matches. "]) + '<button type="button" class="chip" data-clear>' + t(["Quitar filtros", "Clear filters"]) + "</button></p>";
        else if (q) list.innerHTML = '<ol class="cmds">' + pool.map(commandRow).join("") + "</ol>";
        else list.innerHTML = Object.keys(PD.groups).map(function (g) {
          var some = pool.filter(function (c) { return c.group === g; });
          return some.length ? '<section><h2 class="line" id="g-' + g + '">' + esc(t(PD.groups[g])) + '</h2><ol class="cmds">' + some.map(commandRow).join("") + "</ol></section>" : "";
        }).join("");
      }
      find.oninput = function () { clearTimeout(wait); wait = setTimeout(draw, 60); };
      group.onchange = reach.onchange = chat.onchange = draw;
      root.querySelector("form").onsubmit = function (e) { e.preventDefault(); draw(); var first = list.querySelector("a"); if (first && find.value.trim()) first.focus(); };
      list.addEventListener("click", function (e) { if (e.target.closest("[data-clear]")) { find.value = group.value = reach.value = ""; chat.checked = false; draw(); find.focus(); } });
      draw();
    } };
  }
  function commandPage(area, c) {
    var path = "commands/" + c.name, linked = new Set([c.name]), at = PD.commands.indexOf(c), before = PD.commands[at - 1], after = PD.commands[at + 1];
    var body = '<h2 id="syntax">' + t(["Cómo se escribe", "How to write it"]) + '</h2><dl class="use">' + c.use.map(function (u) {
      var form = PD.lang === "en" && u[2] ? u[2] : u[0];
      return "<dt><code>" + esc(form).replace(/\b([A-ZÁÉÍÓÚÑ]{2,}(?:[ _][A-ZÁÉÍÓÚÑ]{2,})*)\b/g, "<var>$1</var>") + "</code>" + PD.copyButton(form) + "</dt><dd>" + PD.inline(t(u[1]), linked) + "</dd>";
    }).join("") + "</dl>";
    body += '<h2 id="example">' + t(["Ejemplo", "Example"]) + "</h2>" + (c.ex || []).map(function (e) { return "<p>" + PD.inline(t(e[1]), linked) + "</p>" + PD.block("pd", e[0]); }).join("");
    if (!(c.ex || []).length) body += PD.block("pd", c.use[0][0]);
    if (c.out) body += PD.block(c.sample ? "out" : "real", c.out);
    if (c.then) body += "<p>" + PD.inline(t(c.then), linked) + "</p>";
    if (PD.simulates && PD.simulates(c)) body += '<p><a class="button" href="' + PD.href("terminal/" + c.name) + '">' + t(["Probar en la terminal simulada", "Try in the simulated terminal"]) + "</a></p>";
    if ((c.err || []).length) body += '<h2 id="errors">' + t(["Si algo sale mal", "If something goes wrong"]) + '</h2><dl class="errs">' + c.err.map(function (e) {
      return "<dt>" + (typeof e[0] === "string" ? "<code>" + esc(e[0]) + "</code>" : esc(t(e[0]))) + "</dt><dd>" + PD.inline(t(e[1]), linked) + "</dd>";
    }).join("") + "</dl>";
    if (c.rel.length) body += '<h2 id="related">' + t(["Relacionados", "Related"]) + '</h2><ol class="cmds">' + c.rel.map(function (n) { return commandRow(PD.byName[n]); }).join("") + "</ol>";
    var html = '<div class="read"><article class="prose command"><p class="crumb"><a href="' + PD.href("commands") + '">' + esc(t(area.title)) + "</a> · " + esc(t(PD.groups[c.group])) + '</p><h1 tabindex="-1"><code>/' + c.name + '</code></h1><p class="lead">' + esc(t(c.title)) + '</p><p class="meta">' + PD.reach(c.reach) + "<span>" + where(c) + "</span>" + (c.since ? "<span>" + t(["Llegó en ", "Arrived in "]) + c.since + "</span>" : "") + star(path) + "</p><p>" + PD.inline(t(c.about), linked) + "</p>" + body +
      '<footer class="after"><nav aria-label="' + t(["Comando anterior y siguiente", "Previous and next command"]) + '">' + (before ? '<a class="go back" href="' + PD.href("commands/" + before.name) + '"><small>' + t(["Anterior", "Previous"]) + "</small><b>/" + before.name + "</b></a>" : "<span></span>") + (after ? '<a class="go" href="' + PD.href("commands/" + after.name) + '"><small>' + t(["Siguiente", "Next"]) + "</small><b>/" + after.name + "</b></a>" : "") + "</nav></footer></article>" + toc(path, body) + "</div>";
    return { title: "/" + c.name, path: path, html: html, mount: function (root) { anchors(root, path); spy(root); } };
  }

  /* ── Glossary, progress ── */
  function glossary(area) {
    var n = PD.lang === "en" ? 1 : 0, all = PD.glossary.slice().sort(function (a, b) { return a[1][n].localeCompare(b[1][n], PD.lang); });
    return { title: t(area.title), path: "glossary", html: head(area) + '<div class="wide"><dl class="terms">' + all.map(function (g) {
      return '<div id="' + g[0] + '" tabindex="-1"><dt>' + esc(t(g[1])) + "</dt><dd>" + PD.inline(t(g[2])) + ' <a href="' + PD.href(g[3]) + '">' + t(["Ver más", "Read more"]) + '<span class="sr">' + t([" sobre ", " about "]) + esc(t(g[1])) + "</span></a></dd></div>";
    }).join("") + "</dl></div>", mount: mountSky };
  }
  function progress() {
    var p = PD.progress(), stars = PD.store.get("stars", []).map(PD.page).filter(Boolean), recent = PD.store.get("recent", []).map(PD.page).filter(Boolean).slice(0, 8);
    var next = PD.lessons().find(function (x) { return !PD.isDone(x); });
    function list(items) { return rows(items.map(function (x) { return { path: x.path, title: esc(x.title), sub: esc(x.sub) }; })); }
    var html = '<header class="sky tall" data-scene="dawn"><canvas aria-hidden="true"></canvas><div><h1 class="block" tabindex="-1">' + t(["Tu amanecer", "Your dawn"]) + "</h1><p>" + (p.done ? p.done + t([" de ", " of "]) + p.all + t([" lecciones y misiones. El sol sube con cada una.", " lessons and missions. The sun rises with each one."]) : t(["Todavía es de noche. El sol sube cada vez que marcas una lección o terminas una misión.", "It is still night. The sun rises each time you mark a lesson or finish a mission."])) + "</p>" + (next ? '<a class="button main" href="' + PD.href(next) + '">' + (p.done ? t(["Continuar", "Continue"]) : t(["Empezar", "Start"])) + "<span>" + esc(PD.page(next).title) + "</span></a>" : "") + '</div></header><div class="wide">';
    html += '<h2 class="line">' + t(["Por área", "By area"]) + '</h2><ul class="bars">' + PD.areas.filter(function (a) { return a.articles.length && a.id !== "versions"; }).map(function (a) {
      var n = a.articles.filter(function (x) { return PD.isDone(a.id + "/" + x.id); }).length, all = a.articles.length;
      return '<li><a href="' + PD.href(a.id) + '">' + esc(t(a.title)) + '</a><span class="ticks" aria-hidden="true">' + a.articles.map(function (_, i) { return i < n ? "█" : "░"; }).join("") + "</span><span>" + n + "/" + all + "</span></li>";
    }).join("") + "</ul>";
    html += '<h2 class="line">' + t(["Favoritos", "Favorites"]) + "</h2>" + (stars.length ? list(stars) : '<p class="soft">' + t(["Usa la estrella de una página para guardarla aquí.", "Use the star on any page to keep it here."]) + "</p>");
    html += '<h2 class="line">' + t(["Visto hace poco", "Recently viewed"]) + "</h2>" + (recent.length ? list(recent) : '<p class="soft">' + t(["Aquí aparecerán las páginas que abras.", "Pages you open will appear here."]) + "</p>");
    html += '<p class="soft">' + t(["Todo esto se guarda solo en este navegador.", "All of this is stored only in this browser."]) + ' <button type="button" class="chip" data-reset>' + t(["Borrar mi progreso", "Erase my progress"]) + "</button></p></div>";
    return { title: t(["Tu progreso", "Your progress"]), path: "progress", html: html, mount: function (root) {
      PD.sky(root.querySelector("canvas"), "dawn", { x: 0.7, y: 0.5, cell: 8, fps: 12, progress: p.share, quiet: root.querySelector(".sky") });
      root.querySelector("[data-reset]").onclick = function () {
        var b = this;
        if (b.dataset.sure) { PD.store.clear(); PD.say(t(["Progreso borrado", "Progress erased"])); PD.render(); return; }
        b.dataset.sure = 1; b.textContent = t(["¿Seguro? Pulsa otra vez para borrar", "Sure? Press again to erase"]);
      };
    } };
  }

  /* ── Home ── */
  function home() {
    var h = '<section class="launch"><div class="field"><div class="kicker">PATCHDAWN &nbsp; / &nbsp; ' + t(["GUÍA LOCAL", "LOCAL GUIDE"]) + '</div>' +
      '<h1 tabindex="-1">'+ t(["Tu código.<br>Tu <em>órbita.</em>", "Your code.<br>Your <em>orbit.</em>"]) + '</h1>' +
      '<p>' + t(["Programa con una IA local, revisa cada cambio y retoma tus proyectos desde la terminal.", "Code with a local model, review each change and return to your projects in the terminal."]) + '</p>' +
      '<div class="launch-links"><a class="button main" href="'+PD.href("start/install")+'">'+t(["Instalar PatchDawn","Install PatchDawn"])+'</a><a class="button" href="'+PD.href("terminal")+'">'+t(["Abrir simulador","Try the terminal"])+' ↗</a></div></div>' +
      '<figure class="viewer"><header><span>◉ &nbsp; '+t(["MUNDOS","WORLDS"])+'</span><span class="position"></span></header><canvas role="img"></canvas>' +
      '<figcaption><button class="prev" aria-label="'+t(["Anterior","Previous"])+'">←</button><a href="'+PD.href("customize/worlds")+'"></a><button class="next" aria-label="'+t(["Siguiente","Next"])+'">→</button></figcaption></figure></section>' +
      '<section class="lookup"><form class="asker" role="search"><span aria-hidden="true">›</span><input type="text" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" aria-label="' + t(["¿Qué quieres hacer?", "What do you want to do?"]) + '" placeholder="' + t(["¿Qué quieres hacer?", "What do you want to do?"]) + '"><button class="button main" type="submit">' + t(["Buscar", "Search"]) + '</button></form><ul class="tries">' + [["estudiar para un examen", "study for an exam"], ["corregir un error", "fix a bug"], ["recuperar un chat", "recover a chat"], ["elegir un modelo", "choose a model"]].map(function (x) { return '<li><button type="button" class="chip" data-ask="' + esc(t(x)) + '">' + esc(t(x)) + "</button></li>"; }).join("") + '</ul></section>';
    var p = PD.progress(), last = PD.store.get("recent", []).map(PD.page).filter(Boolean)[0];
    h += '<section class="doors wide"><h2>' + t(["¿Desde dónde empiezas?", "Where are you starting from?"]) + "</h2><ul>" + [
      ["academy/open", ["Nunca abrí una Terminal", "I have never opened a Terminal"], ["Practica en una simulada. No instalas nada.", "Practise in a simulated one. Nothing to install."]],
      ["start/install", ["Quiero instalarlo", "I want to install it"], ["Del ZIP a tu primera respuesta.", "From the ZIP to your first answer."]],
      ["commands", ["Ya lo uso y busco algo", "I already use it and need something"], [PD.commands.length + " comandos explicados.", PD.commands.length + " commands explained."]]
    ].map(function (d) { return '<li><a href="' + PD.href(d[0]) + '"><b>' + t(d[1]) + "</b><span>" + t(d[2]) + "</span></a></li>"; }).join("") + "</ul>" + (p.done || last ? '<p class="resume">' + (last ? t(["La última vez leías ", "Last time you were reading "]) + '<a href="' + PD.href(last.path) + '">' + esc(last.title) + "</a>. " : "") + (p.done ? '<a href="' + PD.href("progress") + '">' + p.done + t([" de ", " of "]) + p.all + t([" lecciones", " lessons"]) + "</a>" : "") + "</p>" : "") + "</section>";
    h += '<section class="tape wide"><div class="told"><h2>' + t(["Un cambio, de principio a fin", "One change, from start to finish"]) + "</h2><p>" + t(["Tres artículos de 15 deberían costar 45. El programa contesta 18. Mira cómo se arregla y en qué momentos te pregunta.", "Three items at 15 should cost 45. The program answers 18. Watch how it is fixed and when it asks you."]) + '</p><ol class="beats"></ol></div><div class="screen"></div></section>';
    h += '<section class="map wide"><h2>' + t(["Todo lo que hay aquí", "Everything here"]) + "</h2>" + rows(PD.areas.map(function (a) { return { path: a.id, title: esc(t(a.title)), sub: esc(t(a.short)) }; })) + "</section>";
    h += '<section class="truth wide"><h2>' + t(["En qué punto está", "Where it stands"]) + '</h2><dl><div><dt>' + PD.current + '</dt><dd><b>' + t(["Publicada", "Published"]) + "</b>" + t(["La que describe esta guía. Mac y Linux.", "The one this guide describes. Mac and Linux."]) + '</dd></div><div><dt>' + PD.commands.length + '</dt><dd><b>' + t(["Comandos", "Commands"]) + "</b>" + PD.commands.filter(function (c) { return c.chat; }).length + t([" funcionan sin abrir un proyecto.", " work without opening a project."]) + '</dd></div><div><dt>?</dt><dd><b>' + t(["Después", "Later"]) + "</b>" + t(["Pruebas con principiantes y menos errores de los modelos locales.", "Trials with beginners and fewer errors from local models."]) + '</dd></div></dl><p><a href="' + PD.href("versions") + '">' + t(["Ver qué trajo cada versión", "See what each version brought"]) + '</a> · <a href="' + PD.href("security/honest") + '">' + t(["Lo que aún no se ha comprobado", "What has not been verified yet"]) + "</a></p></section>";
    return { title: "", path: "", html: h, mount: function (root) {
      var pos = 1, view = root.querySelector(".viewer");
      function select(delta) {
        pos = (pos + delta + PD.worlds.length) % PD.worlds.length;
        var world = PD.worlds[pos], canvas = view.querySelector("canvas");
        view.querySelector(".position").textContent = String(pos + 1).padStart(2,"0") + " / " + PD.worlds.length;
        view.querySelector("a").textContent = world[0];
        canvas.setAttribute("aria-label", t(world[2]));
        PD.playWorld(canvas, world[1]);
      }
      view.querySelector(".next").onclick = function () { select(1); };
      view.querySelector(".prev").onclick = function () { select(-1); };
      select(0);
      root.querySelector(".asker").onsubmit = function (e) { e.preventDefault(); PD.finder.open(root.querySelector(".asker input").value); };
      root.querySelector(".tries").onclick = function (e) { var b = e.target.closest("[data-ask]"); if (b) PD.finder.open(b.dataset.ask); };
      if (PD.player) PD.player(root.querySelector(".tape"));
    } };
  }

  PD.resolve = function (parts) {
    var area = PD.areaById[parts[0]];
    if (!parts[0]) return home();
    if (parts[0] === "progress") return progress();
    if (!area) return null;
    if (area.id === "commands") return parts[1] ? (PD.byName[parts[1]] ? Object.assign(commandPage(area, PD.byName[parts[1]]), { section: parts[2] }) : null) : explorer(area);
    if (area.id === "glossary") return Object.assign(glossary(area), { section: parts[1] });
    if (area.id === "terminal") return PD.terminalPage(area, parts[1]);
    if (area.id === "academy") return parts[1] ? PD.missionPage(area, parts[1]) : PD.academyPage(area);
    if (!parts[1]) return area.id === "fix" ? fixPage(area) : areaPage(area);
    var a = area.articles.find(function (x) { return x.id === parts[1]; });
    return a ? article(area, a, parts[2]) : null;
  };
  PD.mountSky = mountSky;
})();
