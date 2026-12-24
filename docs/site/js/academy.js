/* The Academy pages and the recorded session on the home page. */
(function () {
  "use strict";
  var t = PD.t, esc = PD.esc;
  function two(n) { return (n < 10 ? "0" : "") + n; }

  PD.academyPage = function (area) {
    var next = PD.missions.find(function (m) { return !PD.isDone("academy/" + m.id); }), n = 0;
    var html = PD.areaHead(area, next ? '<a class="button main" href="' + PD.href("academy/" + next.id) + '">' + (next === PD.missions[0] ? t(["Empezar la primera", "Start the first one"]) : t(["Seguir con ", "Continue with "]) + "«" + esc(t(next.title)) + "»") + "</a>" : "<p>" + t(["Terminaste las 18. Repite la que quieras.", "You finished all 18. Repeat any of them."]) + "</p>") + '<div class="wide">';
    html += PD.levels.map(function (l, i) {
      return '<section class="level"><h2>' + esc(t(l.title)) + "</h2><p>" + esc(t(l.text)) + '</p><ol class="missions">' + PD.missions.filter(function (m) { return m.level === i; }).map(function (m) {
        var done = PD.isDone("academy/" + m.id); n++;
        return '<li><a href="' + PD.href("academy/" + m.id) + '"' + (done ? ' class="seen"' : "") + '><i aria-hidden="true">' + two(n) + "</i><span><b>" + esc(t(m.title)) + "</b>" + PD.inline(t(m.summary), new Set(Object.keys(PD.byName))) + "</span><em>" + (done ? t(["Hecha", "Done"]) : m.min + " min") + "</em></a></li>";
      }).join("") + "</ol></section>";
    }).join("") + "</div>";
    return { title: t(area.title), path: "academy", html: html, mount: PD.mountSky };
  };

  PD.missionPage = function (area, id) {
    var at = PD.missions.findIndex(function (m) { return m.id === id; }), m = PD.missions[at], next = PD.missions[at + 1], path = "academy/" + id; if (!m) return null;
    var html = '<div class="mission"><section class="brief"><p class="crumb"><a href="' + PD.href("academy") + '">' + esc(t(area.title)) + "</a> · " + esc(t(PD.levels[m.level].title)) + " · " + (at + 1) + "/" + PD.missions.length + '</p><h1 tabindex="-1">' + esc(t(m.title)) + "</h1><p>" + PD.inline(t(m.intro)) + '</p><ol class="goals"></ol><div class="won" hidden></div></section><div class="stage"></div></div>';
    return { title: t(m.title), path: path, html: html, mount: function (root) {
      var list = root.querySelector(".goals"), won = root.querySelector(".won"), stage = root.querySelector(".stage"), step = 0, tty, done = false;
      function draw() {
        list.innerHTML = m.goals.map(function (g, i) {
          var clue = Array.isArray(g.clue) ? t(g.clue) : g.clue;
          return '<li class="' + (i < step ? "ok" : i === step ? "now" : "") + '"' + (i === step ? ' aria-current="step"' : "") + "><div>" + (i < step ? '<span class="sr">' + t(["Hecho. ", "Done. "]) + "</span>" : "") + esc(t(g.text)) + '<p class="how">' + PD.inline(t(g.how), new Set(Object.keys(PD.byName))) + '</p><details class="clue"><summary>' + t(["Dame una pista", "Give me a hint"]) + "</summary><p><code>" + esc(clue) + "</code></p></details></div></li>";
        }).join("");
      }
      function finish() {
        done = true; PD.finished(path); won.hidden = false;
        won.innerHTML = '<h2 tabindex="-1">' + t(["Misión cumplida", "Mission complete"]) + '</h2><div class="quiz"><p>' + PD.inline(t(m.quiz.q)) + "</p>" + m.quiz.a.map(function (a, i) { return '<button type="button" data-a="' + i + '">' + PD.inline(t(a), new Set(Object.keys(PD.byName))) + "</button>"; }).join("") + '<div class="why" role="status"></div></div><div class="real-life"><h3>' + t(["Ahora en tu Mac", "Now on your Mac"]) + "</h3><p>" + PD.inline(t(m.real)) + '</p></div><a class="button main" href="' + PD.href(next ? "academy/" + next.id : "progress") + '">' + (next ? t(["Siguiente: ", "Next: "]) + esc(t(next.title)) : t(["Ver tu progreso", "See your progress"])) + "</a>";
        won.querySelector(".quiz").onclick = function (e) {
          var b = e.target.closest("[data-a]"); if (!b) return; var right = +b.dataset.a === m.quiz.right;
          won.querySelectorAll("[data-a]").forEach(function (x) { x.classList.remove("no"); if (right && x === b) x.classList.add("yes"); }); if (!right) b.classList.add("no");
          won.querySelector(".why").innerHTML = (right ? t(["Correcto. ", "Correct. "]) + PD.inline(t(m.quiz.why)) : t(["Todavía no. Prueba otra.", "Not yet. Try another."]));
        };
      }
      function check(s) {
        var before = step; while (step < m.goals.length && m.goals[step].ok(s)) step++;
        if (step === before) return; draw(); if (step >= m.goals.length) { if (!done) finish(); PD.say(t(["Misión cumplida", "Mission complete"])); (innerWidth < 1000 ? won : list.lastElementChild).scrollIntoView({ block: "nearest", behavior: PD.motion ? "smooth" : "auto" }); }
        else PD.say(t(["Paso cumplido. Ahora: ", "Step complete. Now: "]) + t(m.goals[step].text));
      }
      var world = document.createElement("canvas"); world.className = "behind"; world.setAttribute("aria-hidden", "true");
      tty = PD.tty(stage, { after: check, world: function (name) { var w = PD.worlds.find(function (x) { return x[0] === name; }); if (!w) { world.remove(); return; } stage.prepend(world); PD.playWorld(world, w[1]); }, start: function (s) { step = 0; draw(); world.remove(); if (m.start) m.start(s); else s.note(["Escribe abajo y pulsa Enter.", "Type below and press Enter."]); } });
    } };
  };

  /* The home page plays a real session, shortened but not rewritten. */
  PD.player = function (root) {
    var beats = root.querySelector(".beats"), box = root.querySelector(".screen"), R = PD.recording, at = 0, playing = false, timer, seen;
    beats.innerHTML = R.beats.map(function (b, i) { return '<li><button type="button" data-n="' + i + '"><i aria-hidden="true">' + (i + 1) + "</i><span>" + esc(t(b[0])) + "<small>" + PD.inline(t(b[1]), new Set(Object.keys(PD.byName))) + "</small></span></button></li>"; }).join("");
    box.innerHTML = '<div class="tty"><div class="tty-top"><strong>' + t(["Grabación", "Recording"]) + "</strong><span>PatchDawn 10.0.0 · qwen3.5-9b · " + t(["24 dic 2026", "24 Dec 2026"]) + '</span><button type="button" data-play></button></div><div class="tty-out" tabindex="0" role="region" aria-label="' + t(["Sesión grabada", "Recorded session"]) + '"></div></div><p class="hint">' + t(["Salida real del programa, resumida. Las partes omitidas se marcan con «…».", "Real output from the program, shortened. Omitted parts are marked with “…”."]) + "</p>";
    var out = box.querySelector(".tty-out"), play = box.querySelector("[data-play]");
    function button() { play.textContent = playing ? t(["Pausar", "Pause"]) : at === R.beats.length - 1 ? t(["Repetir", "Replay"]) : t(["Reproducir", "Play"]); }
    function show(n, slow) {
      clearTimeout(timer); at = n; beats.querySelectorAll("button").forEach(function (b, i) { if (i === n) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current"); });
      var lines = R.beats[n][2].split("\n"), i = 0; out.innerHTML = ""; button();
      function put(l) { var p = document.createElement("p"); if (/^› /.test(l)) { p.className = "t-you"; p.textContent = l; } else p.innerHTML = PD.paint(l) || "&nbsp;"; if (/^[=-]{20,}$/.test(l)) { p.className = "rule"; if (out.clientWidth < 520) p.textContent = l.slice(0, 32); } out.appendChild(p); }
      if (!slow) { lines.forEach(put); return; }
      (function next() {
        if (!out.isConnected) return; if (!playing) { while (i < lines.length) put(lines[i++]); return; }
        if (i < lines.length) { put(lines[i++]); timer = setTimeout(next, i === 1 ? 700 : 55); return; }
        timer = setTimeout(function () { if (!playing || !out.isConnected) return; if (at + 1 < R.beats.length) show(at + 1, true); else { playing = false; button(); } }, 3600);
      })();
    }
    beats.onclick = function (e) { var b = e.target.closest("button"); if (b) { seen.disconnect(); playing = false; show(+b.dataset.n); } };
    play.onclick = function () { seen.disconnect(); playing = !playing; if (playing) show(at === R.beats.length - 1 ? 0 : at, true); else show(at); };
    show(0);
    seen = new IntersectionObserver(function (e) { if (!e[0].isIntersecting) return; seen.disconnect(); if (PD.motion) { playing = true; show(0, true); } }, { threshold: 0.5 }); seen.observe(box);
  };
})();
