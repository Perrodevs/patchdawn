/* Things you can move: worlds, banner, profiles, memory, diagrams. */
(function () {
  "use strict";
  var t = PD.t, esc = PD.esc, E = PD.embeds = PD.embeds || {}, A = PD.article, serial = 0;
  function uid(name) { return name + "-" + ++serial; }

  /* ── Worlds, played from frames drawn by the real engine ── */
  PD.worlds = [
    ["Supernova", "supernova", ["Una estrella estalla en filamentos de luz.", "A stellar shell expands into glowing filaments."]],
    ["Binary Black Hole", "binary-black-hole", ["Dos discos se acercan en espiral.", "Two luminous disks spiral together."]],
    ["Solar Storm", "solar-storm", ["Arcos de plasma sobre la superficie solar.", "Plasma arches above solar granules."]],
    ["Wormhole", "wormhole", ["Anillos en perspectiva hacia un horizonte curvo.", "A curved tunnel of receding rings."]],
    ["Eclipse", "eclipse", ["La Luna atraviesa la corona dorada.", "The Moon crosses a golden corona."]],
    ["Alien Planet", "alien-planet", ["Dos lunas sobre un valle luminiscente.", "Two moons above a glowing valley."]],
    ["Cyberpunk Tokyo", "cyberpunk-tokyo", ["Trenes, neón y lluvia en tres planos.", "Trains and neon behind a curtain of rain."]],
    ["Sakura", "sakura", ["Pétalos al viento sobre el valle.", "Wind carries blossoms across the valley."]],
    ["Volcano", "volcano", ["Lava y rocas en trayectorias balísticas.", "Molten rocks follow ballistic arcs."]],
    ["Ancient Ruins", "ancient-ruins", ["Un templo entre niebla y enredaderas.", "Vines and mist surround an ancient temple."]],
    ["Space Station", "space-station", ["Paneles solares sobre el horizonte terrestre.", "Solar wings over the curved Earth."]],
    ["Quantum Core", "quantum-core", ["Órbitas que reaccionan a la actividad.", "Six orbits react to model activity."]],
    ["TON 618", "ton-618", ["El agujero negro inicial. El disco gira más rápido mientras trabaja.", "The default black hole. Its disk spins faster while it works."]],
    ["Winter Wonderland", "winter-wonderland", ["Una cabaña junto al lago, con nieve y un cielo que sigue tu hora.", "A cabin by the lake, with snow and a sky that follows your clock."]],
    ["Milky Way", "milky-way", ["Una franja de estrellas y polvo que se desplaza despacio.", "A band of stars and dust that drifts slowly."]],
    ["WR 124", "wr124-stellar-genesis", ["Una estrella dentro de una nebulosa que respira.", "A star inside a breathing nebula."]],
    ["Incursion", "incursion", ["Dos Tierras se acercan hasta chocar. Tarda unos tres minutos.", "Two Earths drift together until they collide. It takes about three minutes."]],
    ["Saturn", "saturn", ["El gigante con anillos, granos en órbita y tres lunas.", "The ringed giant, with orbiting grains and three moons."]],
    ["Pulsar", "pulsar", ["Una estrella muerta que barre el cielo con dos haces.", "A dead star that sweeps the sky with two beams."]],
    ["Galaxy Collision", "galaxy-collision", ["Dos espirales se deforman con gravedad simulada.", "Two spirals pull each other apart with simulated gravity."]],
    ["Pillars of Creation", "pillars-of-creation", ["Torres de polvo. Cada tarea terminada enciende una estrella.", "Towers of dust. Each finished task lights a star."]],
    ["Aurora", "aurora", ["Luces del norte sobre montañas. Brillan más durante el trabajo.", "Northern lights over mountains. Brighter while working."]],
    ["Deep Ocean", "deep-ocean", ["Medusas, peces y una ballena que pasa de vez en cuando.", "Jellyfish, fish and a whale that comes by now and then."]],
    ["Firefly Forest", "firefly-forest", ["Una noche de verano. Las luciérnagas se sincronizan al trabajar.", "A summer night. Fireflies glow in step during work."]],
    ["Neon City", "neon-city", ["Lluvia, letreros y autos voladores sobre una calle mojada.", "Rain, signs and flying cars above a wet street."]],
    ["Retro Sunset", "retro-sunset", ["Un sol a rayas y una cuadrícula que acelera contigo.", "A striped sun and a grid that speeds up with you."]],
    ["Japanese Garden", "japanese-garden", ["Pagoda, puente y carpas. Sigue la hora y la estación.", "Pagoda, bridge and koi. Follows the hour and the season."]],
    ["Night Train", "night-train", ["Un asiento junto a la ventana, con pueblos, bosques y mar.", "A window seat past towns, forests and the sea."]],
    ["Code Rain", "code-rain", ["Símbolos que caen y dibujan una figura al terminar.", "Falling symbols that draw a figure when work ends."]],
    ["Living Network", "living-network", ["Neuronas de colores. Azul lee, verde escribe, dorado prueba.", "Colored nerve cells. Blue reads, green writes, gold tests."]],
    ["Floating Islands", "floating-islands", ["Un castillo en el cielo, cascadas y dragones a lo lejos.", "A castle in the sky, waterfalls and distant dragons."]],
    ["Pixel Aquarium", "pixel-aquarium", ["Píxeles grandes y peces tranquilos. Es el mundo animado más ligero.", "Large pixels and calm fish. The lightest animated world."]]
  ];
  function loadWorld(slug, done) {
    if (PD.worldFrames[slug]) return done(PD.worldFrames[slug]);
    var s = document.createElement("script"); s.src = "site/worlds/" + slug + ".js";
    s.onload = function () { done(PD.worldFrames[slug]); }; s.onerror = function () { done(null); }; document.head.appendChild(s);
  }
  PD.playWorld = function (canvas, slug) {
    if (canvas.stopWorld) canvas.stopWorld();
    var token = canvas.token = {}, timer;
    loadWorld(slug, function (data) {
      if (canvas.token !== token || !data) return;
      var g = canvas.getContext("2d"), cw = 8, ch = 16, look = {}, n = 0, step = 1; canvas.width = data.width * cw; canvas.height = data.height * ch;
      Array.from(data.keys).forEach(function (k, i) { look[k] = "#" + data.palette[i]; });
      var frames = data.frames.map(function (f) { return [Array.from(f[0]), f[1], f[2]]; });
      function draw() {
        var f = frames[n]; g.fillStyle = "#050308"; g.fillRect(0, 0, canvas.width, canvas.height); g.font = "500 13.3px 'PD Mono', monospace"; g.textBaseline = "middle";
        for (var i = 0; i < f[0].length; i++) {
          var x = (i % data.width) * cw, y = Math.floor(i / data.width) * ch, c = f[0][i], paper = f[2] && f[2][i], ink = look[f[1][i]];
          if (paper && look[paper]) { g.fillStyle = look[paper]; g.fillRect(x, y, cw, ch); }
          if (c === " " || !ink) continue; g.fillStyle = ink;
          if (c === "▀") g.fillRect(x, y, cw, 8); else if (c === "▄") g.fillRect(x, y + 8, cw, 8); else if (c === "█") g.fillRect(x, y, cw, ch); else g.fillText(c, x, y + 8.5);
        }
      }
      function next() {
        clearTimeout(timer); if (!canvas.isConnected || canvas.token !== token) { document.removeEventListener("pd-motion", next); return; }
        draw(); if (!PD.motion) return;
        if (n + step >= frames.length || n + step < 0) step = -step; n += step; timer = setTimeout(next, document.hidden ? 1200 : 220);
      }
      canvas.stopWorld = function () {
        clearTimeout(timer);
        document.removeEventListener("pd-motion", next);
        canvas.token = null;
        canvas.stopWorld = null;
      };
      document.addEventListener("pd-motion", next); next();
    });
  };
  E.worlds = function (box) {
    box.className = "gallery";
    box.innerHTML = '<div class="world"><canvas role="img"></canvas><div><h2></h2><p></p></div><div class="cmd"></div></div><div class="names" role="group" aria-label="' + t(["Elige un mundo", "Choose a world"]) + '">' + PD.worlds.map(function (w) { return '<button type="button" data-w="' + w[1] + '">' + w[0] + "</button>"; }).join("") + "</div>";
    function show(slug, quiet) {
      var w = PD.worlds.find(function (x) { return x[1] === slug; }) || PD.worlds[0];
      box.querySelectorAll("[data-w]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.w === w[1]); });
      box.querySelector(".world h2").textContent = w[0]; box.querySelector("p").textContent = t(w[2]); box.querySelector(".cmd").innerHTML = PD.block("pd", "/theme " + w[0]);
      var c = box.querySelector("canvas"); c.setAttribute("aria-label", w[0] + ". " + t(w[2])); PD.playWorld(c, w[1]); if (!quiet) { PD.store.set("world", w[1]); PD.say(w[0]); }
    }
    box.addEventListener("click", function (e) { var b = e.target.closest("[data-w]"); if (b) show(b.dataset.w); });
    show(PD.store.get("world", "ton-618"), true);
  };

  /* ── Banner, with the data of terminal/banner.py ── */
  var BANNER = {"large": ["██████▄  ▄███▄  ████████  ▄█████ ██   ██ ██████▄   ▄███▄  ██     ██ ██▄  ██", "██   ██ ██▀ ▀██    ██    ██▀     ██   ██ ██   ▀██ ██▀ ▀██ ██  ▄  ██ ███▄ ██", "██████▀ ███████    ██    ██      ███████ ██    ██ ███████ ██ ███ ██ ██▀█▄██", "██      ██   ██    ██    ██▄     ██   ██ ██   ▄██ ██   ██ ███▀ ▀███ ██ ▀███", "██      ██   ██    ██     ▀█████ ██   ██ ██████▀  ██   ██ ██▀   ▀██ ██  ▀██"], "small": ["█▀█ ▄▀▄ ▀█▀ █▀▀ █ █ █▀▄ ▄▀▄ █   █ █▄ █", "█▀▀ █▀█  █  █   █▀█ █ █ █▀█ █ █ █ █ ▀█", "▀   ▀ ▀  ▀  ▀▀▀ ▀ ▀ ▀▀  ▀ ▀ ▀▄▀▄▀ ▀  ▀"], "line": ["∞ PATCHDAWN"], "classic": ["d7afff", "afafff", "87afff", "87d7ff", "afffff"], "palettes": {"dawn": ["ff5f87", "ff875f", "ffaf5f", "ffd787", "ffffaf"], "aurora": ["8787ff", "5fafff", "00d7d7", "5fffd7", "afffaf"], "orchid": ["875fff", "af5fff", "ff5fd7", "ff87af", "ffd7df"], "glacier": ["5f87ff", "5fafff", "87d7ff", "afffff", "ffffff"], "forest": ["00af87", "5fd787", "afff87", "d7ffaf", "ffffd7"], "silver": ["878787", "afafaf", "d7d7d7", "eeeeee", "ffffff"]}, "glyphs": {"blocks": "█▄▀∞", "ascii": "#%*~", "dots": "⣿⣤⠛∞", "shade": "▓▒░∞"}};
  E.banner = function (box) {
    var id = uid("banner"), sizes = [["auto", ["Automático", "Auto"]], ["small", ["Pequeño", "Small"]], ["large", ["Grande", "Large"]], ["line", ["Una línea", "Line"]]];
    function list(name, title, items) { return "<label>" + title + '<select name="' + name + '">' + items.map(function (i) { return '<option value="' + i[0] + '">' + i[1] + "</option>"; }).join("") + "</select></label>"; }
    box.className = "bench";
    box.innerHTML = '<div class="show"><pre role="img" aria-label="PatchDawn"></pre></div><form class="knobs">' +
      list("size", "Banner size", sizes.map(function (s) { return [s[0], s[0]]; })) + list("style", "Lettering", ["classic"].concat(Object.keys(BANNER.glyphs)).map(function (s) { return [s, s]; })) + list("palette", "Gradient", ["classic"].concat(Object.keys(BANNER.palettes)).map(function (s) { return [s, s]; })) +
      '<label class="check"><input type="checkbox" name="reverse"> Reverse gradient</label></form><div class="how"><p class="soft" id="' + id + '" aria-live="polite"></p></div>';
    var form = box.querySelector("form");
    function draw() {
      var size = form.size.value, style = form.style.value, pal = form.palette.value, rows = size === "line" ? BANNER.line : size === "small" ? BANNER.small : BANNER.large;
      var glyphs = Array.from(BANNER.glyphs[style] || BANNER.glyphs.blocks), colors = (BANNER.palettes[pal] || BANNER.classic).slice(); if (form.reverse.checked) colors.reverse();
      var step = pal !== "classic" && rows.length === 3 ? 2 : 1;
      box.querySelector("pre").innerHTML = rows.map(function (r, i) { return '<span style="color:#' + colors[i * step] + '">' + esc(r.replace(/[█▄▀∞]/g, function (c) { return glyphs["█▄▀∞".indexOf(c)]; })) + "</span>"; }).join("\n");
      document.getElementById(id).innerHTML = PD.inline(t(["En PatchDawn abre `/settings Banner` y elige **", "In PatchDawn open `/settings Banner` and choose **"]) + size + "**, **" + style + "**, **" + pal + "**" + (form.reverse.checked ? t([" y **Reverse gradient**.", " and **Reverse gradient**."]) : "."));
    }
    form.oninput = draw; form.onsubmit = function (e) { e.preventDefault(); }; form.palette.value = "dawn"; draw();
  };

  /* ── Profile builder ── */
  var KINDS = {
    tutor: [["Tutor", "Tutor"], 3, ["Physics tutor", "Physics tutor"], ["Enséñame física. Haz una pregunta a la vez. Si me equivoco, da una pista antes de la respuesta. Usa ejemplos cotidianos.", "Teach me physics. Ask one question at a time. If I am wrong, give a hint before the answer. Use everyday examples."]],
    editor: [["Editor de textos", "Text editor"], 3, ["Editor", "Editor"], ["Mejora mis textos sin cambiar lo que quiero decir. Primero muestra el texto corregido y después explica tres cambios importantes.", "Improve my writing without changing what I mean. First show the corrected text, then explain three important changes."]],
    debate: [["Compañero de debate", "Debate partner"], 3, ["Debate", "Debate"], ["Defiende la postura contraria a la mía con respeto. Señala el punto más débil de mi argumento y haz una pregunta al final.", "Respectfully argue the opposite of my view. Point out the weakest part of my argument and end with a question."]],
    reviewer: [["Revisor de código", "Code reviewer"], 1, ["Strict reviewer", "Strict reviewer"], ["Antes de proponer un cambio explica el riesgo principal. Prefiere cambios pequeños. Pide un ejemplo si el resultado esperado no está claro.", "Before proposing a change, explain the main risk. Prefer small changes. Ask for an example if the expected result is unclear."]]
  };
  E.profiles = function (box) {
    box.className = "bench";
    box.innerHTML = '<form class="knobs"><label>' + t(["Punto de partida", "Starting point"]) + '<select name="kind">' + Object.keys(KINDS).map(function (k) { return '<option value="' + k + '">' + t(KINDS[k][0]) + "</option>"; }).join("") + "</select></label><label>" + t(["Nombre", "Name"]) + '<input type="text" name="name" maxlength="40" autocomplete="off"></label><label>' + t(["Base", "Base"]) + '<select name="base"><option value="1">1 · Balanced</option><option value="2">2 · Developer</option><option value="3">3 · Companion</option></select></label><label class="full">' + t(["Instrucciones", "Instructions"]) + '<textarea name="prompt" rows="3"></textarea></label></form><div class="how"></div>';
    var f = box.querySelector("form"), out = box.querySelector(".how");
    function load() { var k = KINDS[f.kind.value]; f.base.value = k[1]; f.name.value = t(k[2]); f.prompt.value = t(k[3]); draw(); }
    function draw() {
      var p = f.prompt.value.replace(/\s+/g, " ").trim();
      out.innerHTML = '<div class="term pd"><div class="where">' + t(["Escribe /profile new y responde esto", "Type /profile new and answer this"]) + "</div>" + [["Profile name [Enter to cancel] ›", f.name.value.trim()], ["Base · 1 Balanced / 2 Developer / 3 Companion [3] ›", f.base.value], ["Instructions [Enter to cancel] ›", p]].map(function (r) { return '<div class="line"><i aria-hidden="true">›</i><code><span class="t-dim">' + esc(r[0]) + "</span><br>" + esc(r[1]) + "</code>" + PD.copyButton(r[1]) + "</div>"; }).join("") + "</div>";
    }
    f.kind.onchange = load; f.oninput = function (e) { if (e.target !== f.kind) draw(); }; f.onsubmit = function (e) { e.preventDefault(); }; load();
  };

  A("customize", "worlds", ["Los 33 mundos", "The 33 worlds"], ["Fondos animados hechos solo con caracteres. Elige uno y míralo moverse.", "Animated backgrounds made only of characters. Choose one and watch it move."], [`
{{worlds}}

Cada vista previa son ocho cuadros que dibujó el motor real de PatchDawn. En tu Terminal se mueven de forma continua, llenan la ventana y reaccionan al trabajo.

## Cambiarlo {#change}

\`/theme\` abre la galería con vista previa en vivo. También puedes escribir el comienzo del nombre, como \`/theme neon\`.

Con \`/theme project Sakura\` guardas el fondo solo para la carpeta abierta. En \`/settings Appearance\` puedes ajustar la rotación en segundos, el clima y el color. Sube la intensidad del color para ver la mezcla de rojo, verde y azul.

El número 33 es *Original PatchDawn*, el símbolo infinito. Es el más ligero.

## Si quieres menos {#less}

- \`/ambient off\` oculta la escena.
- *Conversation Intensity* en \`/settings Appearance\` baja el brillo. Al inicio está en 30 %.
- *Scene Time* y *Scene Season* fijan una hora o estación en los mundos que siguen tu reloj.
- Los mundos necesitan los colores oscuros de la interfaz.
`, `
{{worlds}}

Each preview is eight frames drawn by PatchDawn’s real engine. In your Terminal they move continuously, fill the window and react to the work.

## Change it {#change}

\`/theme\` opens the gallery with a live preview. You can also type the start of a name, such as \`/theme neon\`.

Use \`/theme project Sakura\` to save a world just for the open folder. In \`/settings Appearance\`, choose a rotation interval in seconds, set the weather and raise Color strength to see your RGB mix.

Number 33 is *Original PatchDawn*, the infinity symbol. It is the lightest.

## If you want less {#less}

- \`/ambient off\` hides the scene.
- *Conversation Intensity* in \`/settings Appearance\` lowers the brightness. It starts at 30%.
- *Scene Time* and *Scene Season* fix an hour or season in worlds that follow your clock.
- Worlds need the dark interface colors.
`]);
  A("customize", "banner", ["Diseña el letrero", "Design the banner"], ["Tamaño, estilo de letra y degradado, con las mismas opciones del programa.", "Size, lettering and gradient, with the same options as the program."], [`
{{banner}}

Los nombres de las opciones están en inglés porque así aparecen en la pantalla.

## Dónde se guarda {#scope}

La tecla [[g]] cambia entre ajustes globales y de este proyecto. La pantalla de inicio usa siempre los globales. *Reset banner* regresa al diseño original.

En *auto* el tamaño se adapta a la ventana. El letrero grande necesita al menos 75 columnas y 20 filas.
`, `
{{banner}}

## Where it is saved {#scope}

The [[g]] key switches between global settings and this project’s. The start screen always uses the global ones. *Reset banner* returns to the original design.

In *auto* the size adapts to the window. The large banner needs at least 75 columns and 20 rows.
`]);
  A("customize", "profiles", ["Perfiles de IA", "AI profiles"], ["Cambia cómo te habla, qué puede tocar y dónde guarda los chats.", "Change how it talks to you, what it can touch and where it keeps chats."], [`
| Perfil | Para qué | Abre carpetas |
|---|---|---|
| **Balanced** | Código y conversación | Sí |
| **Developer** | Solo programación | Sí |
| **Companion** | Conversar | No |

Cámbialos con \`/profile\`. Cada uno guarda sus chats por separado.

## Crea el tuyo {#create}

{{profiles}}

Un perfil cambia las instrucciones, no la inteligencia del modelo. Tampoco amplía permisos. Un perfil basado en Companion nunca podrá leer tus archivos.

## Enséñale una preferencia {#learn}

\`\`\`pd
/profile learn
\`\`\`

Escribe algo como «da un ejemplo primero». Muestra cómo quedará y pide confirmación. No aprende por su cuenta. \`/profile forget\` la borra.

## Un modelo para cada perfil {#model}

\`/profile model\` recuerda el modelo actual para ese perfil.
`, `
| Profile | For | Opens folders |
|---|---|---|
| **Balanced** | Code and conversation | Yes |
| **Developer** | Programming only | Yes |
| **Companion** | Chatting | No |

Switch with \`/profile\`. Each one keeps its chats separately.

## Create your own {#create}

{{profiles}}

A profile changes the instructions, not how capable the model is. It does not widen permissions either. A profile based on Companion can never read your files.

## Teach it a preference {#learn}

\`\`\`pd
/profile learn
\`\`\`

Write something like “give an example first”. It shows how it will look and asks for confirmation. It does not learn on its own. \`/profile forget\` erases it.

## One model per profile {#model}

\`/profile model\` remembers the current model for that profile.
`]);
  A("customize", "access", ["Accesibilidad y rendimiento", "Accessibility and performance"], ["Hazlo más legible, más tranquilo o más ligero.", "Make it easier to read, calmer or lighter."], [`
Abre \`/settings Accessibility\`.

| Opción | Qué hace |
|---|---|
| *Interface colors* | *light* usa texto oscuro sobre papel claro. Los mundos necesitan *dark*. |
| *Status colors* | *color-safe* cambia rojo y verde por naranja y azul. Cada estado conserva su palabra. |
| *Screen reader text* | Líneas simples, sin dibujos. *auto* se activa con VoiceOver al abrir \`pd\`. |
| *Vim keys* | [[Esc]] para modo normal, [[i]] para escribir. Solo en el mensaje. |
| *macOS alerts* | Avisa si un trabajo de 10 segundos o más termina y estás en otra app. No muestra tu contenido. |

El texto para lector de pantalla se revisó en su salida, sin una sesión real de VoiceOver.

## Más ligero {#light}

En \`/settings Performance\`, *Low power* reduce el trabajo gráfico y *Maximum FPS* baja los cuadros por segundo. *Freeze during work* detiene la escena mientras el modelo responde.
`, `
Open \`/settings Accessibility\`.

| Option | What it does |
|---|---|
| *Interface colors* | *light* uses dark text on pale paper. Worlds need *dark*. |
| *Status colors* | *color-safe* replaces red and green with orange and blue. Every status keeps its word. |
| *Screen reader text* | Plain lines, no drawings. *auto* turns on with VoiceOver when you open \`pd\`. |
| *Vim keys* | [[Esc]] for normal mode, [[i]] to type. In the message box only. |
| *macOS alerts* | Tells you when work of 10 seconds or more finishes and you are in another app. Never shows your content. |

The screen reader text was checked in its output, without a real VoiceOver session.

## Lighter {#light}

In \`/settings Performance\`, *Low power* reduces graphics work and *Maximum FPS* lowers the frame rate. *Freeze during work* stops the scene while the model replies.
`]);

  /* ── Which model fits ── */
  E.fit = function (box) {
    var id = uid("ram"), steps = [8, 16, 18, 24, 32, 36, 48, 64, 96, 128], start = Math.max(0, steps.indexOf(PD.store.get("ram", 16)));
    box.className = "fit";
    box.innerHTML = '<div class="pick"><label for="' + id + '"><span>' + t(["Memoria de tu Mac", "Memory in your Mac"]) + '</span><output for="' + id + '"></output></label><input type="range" id="' + id + '" min="0" max="' + (steps.length - 1) + '" step="1" value="' + start + '"></div><ul></ul><small>' + t(["Modelos en 4 bits, de la lista incluida en PatchDawn y revisada el 23 de diciembre de 2026. Es una estimación. Para ver tu memoria abre el menú Apple y elige Acerca de esta Mac.", "Models at 4 bits, from the list included in PatchDawn and reviewed on 23 December 2026. This is an estimate. To see your memory, open the Apple menu and choose About This Mac."]) + "</small>";
    var input = box.querySelector("input");
    function draw() {
      var ram = steps[+input.value], limit = ram * 1024 * (ram < 24 ? 0.67 : 0.74); PD.store.set("ram", ram);
      box.querySelector("output").textContent = ram + " GB"; input.setAttribute("aria-valuetext", ram + " GB");
      box.querySelector("ul").innerHTML = PD.catalog.map(function (m) {
        var need = m[1] * 1e9 / 1048576 * 1.1 + 1500, share = need / limit; return [m, need, share, share <= 0.8 ? "ok" : share <= 1 ? "tight" : "no"];
      }).sort(function (a, b) { var o = { ok: 0, tight: 1, no: 2 }; return o[a[3]] - o[b[3]] || (a[3] === "no" ? a[1] - b[1] : b[1] - a[1]); }).map(function (x) {
        var m = x[0], need = x[1], share = x[2], kind = x[3];
        return '<li class="' + kind + '"><b>' + m[0] + '</b><span class="gauge" aria-hidden="true"><i style="width:' + Math.min(100, share * 100).toFixed(0) + '%"></i></span><span class="gb">' + (need / 1024).toFixed(0) + ' GB</span><span class="word">' + t({ ok: ["Cabe", "Fits"], tight: ["Justo", "Tight"], no: ["No cabe", "Too large"] }[kind]) + "</span></li>";
      }).join("");
    }
    input.oninput = draw; draw();
  };
  E.quant = function (box) {
    var rows = [["16 bits", 16], ["8 bits", 8.5], ["5 bits", 5.7], ["4 bits", 4.89]];
    box.className = "sizes"; box.setAttribute("role", "img"); box.setAttribute("aria-label", t(["Tamaño de un modelo de 8 mil millones de parámetros según los bits", "Size of a model with 8 billion parameters by bits"]));
    box.innerHTML = rows.map(function (r) { var gb = 8.03 * r[1] / 8; return "<div><span>" + r[0] + '</span><span><i style="width:' + (r[1] / 16 * 100).toFixed(1) + '%"></i></span><span>' + gb.toFixed(1) + " GB</span></div>"; }).join("") + '<p class="hint">' + t(["Un modelo de 8 mil millones de parámetros, según los bits por parámetro.", "One model with 8 billion parameters, by bits per parameter."]) + "</p>";
  };
  E.context = function (box) {
    var id = uid("win"), sizes = [4096, 8192, 16384, 32768];
    box.className = "fit";
    box.innerHTML = '<div class="pick"><label for="' + id + '"><span>' + t(["Mensajes en el chat", "Messages in the chat"]) + '</span><output for="' + id + '"></output></label><input type="range" id="' + id + '" min="0" max="60" value="14"><label for="' + id + 'w"><span>' + t(["Ventana del modelo, en tokens", "Model window, in tokens"]) + '</span><select id="' + id + 'w">' + sizes.map(function (s) { return "<option" + (s === 8192 ? " selected" : "") + ' value="' + s + '">' + s.toLocaleString(PD.lang) + "</option>"; }).join("") + '</select></label></div><ul></ul><small aria-live="polite"></small>';
    var many = box.querySelector("input"), win = box.querySelector("select");
    function draw() {
      var w = +win.value, reply = Math.min(3000, Math.floor(w * 3 / 8)), margin = Math.min(384, Math.floor(w / 12)), room = w - reply - margin, chat = many.value * 180, rules = 470;
      var fits = Math.max(0, Math.floor((room - rules) / 180)), lost = Math.max(0, many.value - fits);
      function row(name, n, kind) { return '<li class="' + kind + '"><b>' + name + '</b><span class="gauge" aria-hidden="true"><i style="width:' + Math.min(100, n / w * 100).toFixed(1) + '%"></i></span><span class="gb">~' + n.toLocaleString(PD.lang) + '</span><span class="word"></span></li>'; }
      box.querySelector("output").textContent = many.value; many.setAttribute("aria-valuetext", many.value);
      box.querySelector("ul").innerHTML = row(t(["Instrucciones", "Instructions"]), rules, "ok") + row(t(["Conversación", "Conversation"]), Math.min(chat, room - rules), lost ? "no" : "tight") + row(t(["Reservado para responder", "Reserved for the reply"]), reply + margin, "ok");
      box.querySelector("small").textContent = lost ? t(["No caben " + lost + " de los mensajes más viejos. PatchDawn los resume o los deja fuera.", lost + " of the oldest messages do not fit. PatchDawn summarizes them or leaves them out."]) : t(["Todo cabe. Suponemos 180 tokens por mensaje, como una respuesta corta.", "Everything fits. We assume 180 tokens per message, about a short reply."]);
    }
    many.oninput = win.onchange = draw; draw();
  };

  /* ── Lists built from the data ── */
  E.reach = function (box) {
    box.outerHTML = '<dl class="reachlist">' + Object.keys(PD.reaches).map(function (r) { return "<div><dt>" + PD.reach(r) + "</dt><dd>" + t(PD.reaches[r].text) + "</dd></div>"; }).join("") + "</dl>";
  };
  E.newer = function (box) {
    box.outerHTML = '<ol class="cmds">' + PD.commands.filter(function (c) { return c.since; }).map(function (c) { return '<li><a href="' + PD.href("commands/" + c.name) + '"><code>/' + c.name + "</code><span>" + esc(t(c.title)) + '</span><span class="soft">' + c.since + "</span></a></li>"; }).join("") + "</ol>";
  };
  E.releases = function (box) {
    box.outerHTML = '<ol class="releases">' + PD.releases.map(function (r) {
      return '<li class="' + r[1] + '"><span class="num">' + r[0] + "</span><div><h2>" + esc(t(r[2])) + ' <em class="tag">' + (r[1] === "public" ? t(["Publicada", "Published"]) : t(["Incluida en ", "Included in "]) + r[1]) + "</em></h2>" + r[3].map(function (c) { return "<p>" + PD.inline(t(c), new Set()) + "</p>"; }).join("") + "</div></li>";
    }).join("") + "</ol>";
  };
  E.checklist = function (box, name) {
    var items = [["Tengo una copia del proyecto o está en Git", "I have a copy of the project or it is in Git"], ["`/status` dice `isolated` y `ask`", "`/status` says `isolated` and `ask`"], ["`/privacy` muestra un modelo local activo", "`/privacy` shows a local model as active"], ["`/files` no muestra nada privado", "`/files` shows nothing private"], ["Sé que `/undo` y `/rewind` existen", "I know `/undo` and `/rewind` exist"]];
    var on = PD.store.get("check-" + name, []); box.className = "checks";
    box.innerHTML = items.map(function (x, i) { return '<label><input type="checkbox" data-n="' + i + '"' + (on.indexOf(i) >= 0 ? " checked" : "") + "><span>" + PD.inline(t(x)) + "</span></label>"; }).join("");
    box.onchange = function () { PD.store.set("check-" + name, Array.from(box.querySelectorAll("input:checked")).map(function (i) { return +i.dataset.n; })); };
  };

  /* ── Diagrams, drawn with characters like the program ── */
  var DRAW = {
    pieces: [
      ["<b>Tú</b> ──escribes──▶ <s>PatchDawn</s> ──pregunta──▶ <g>Modelo</g>\n              │                        │\n        <d>Terminal, chats,</d>        <d>LM Studio u Ollama</d>\n        <d>archivos permitidos</d>     <d>127.0.0.1:1234</d>\n\n └────────────── <d>tu computadora</d> ──────────────┘",
        "<b>You</b> ──type──▶ <s>PatchDawn</s> ────ask────▶ <g>Model</g>\n             │                      │\n       <d>Terminal, chats,</d>      <d>LM Studio or Ollama</d>\n       <d>allowed files</d>         <d>127.0.0.1:1234</d>\n\n └────────────── <d>your computer</d> ──────────────┘"],
      ["PatchDawn está en medio. El modelo solo recibe texto y devuelve texto.", "PatchDawn sits in the middle. The model only receives text and returns text."]],
    change: [
      ["<b>Pides</b> ─▶ <s>Propuesta</s> ─▶ <s>Revisas</s> ─▶ <s>Pruebas</s> ─▶ <g>Aplicas</g>\n            <d>/diff</d>       <d>/pick</d>      <d>/test</d>      <d>/apply</d>\n              │                                  │\n              └─▶ <r>Descartas</r>  <d>/discard</d>            ├─▶ <r>Deshaces</r> <d>/undo</d>\n                                                 ▼\n                                          <g>tu archivo</g>",
        "<b>Ask</b> ──▶ <s>Proposal</s> ──▶ <s>Review</s> ──▶ <s>Test</s> ──▶ <g>Apply</g>\n            <d>/diff</d>        <d>/pick</d>     <d>/test</d>    <d>/apply</d>\n              │                              │\n              └─▶ <r>Discard</r> <d>/discard</d>           ├─▶ <r>Undo</r> <d>/undo</d>\n                                             ▼\n                                        <g>your file</g>"],
      ["Tu archivo cambia solo en el último paso.", "Your file only changes at the last step."]],
    horizon: [
      ["            <d>·  internet  ·</d>\n                               <r>proveedor externo</r>\n   <d>actualizaciones</d>              <r>otra computadora</r>\n          ▲                         ▲\n ─ ─ ─ ─ ─│─ ─ ─ <s>con tu permiso</s> ─ ─ ─│─ ─ ─ ─ ─\n  ╭───────┴─────────────────────────┴───────╮\n  │  <s>PatchDawn</s> ◀────▶ <g>modelo local</g>          │\n  │      │                                  │\n  │  <b>chats · archivos · ajustes</b>             │\n  ╰──────────── <d>tu computadora</d> ─────────────╯",
        "            <d>·  internet  ·</d>\n                               <r>external provider</r>\n   <d>updates</d>                      <r>another computer</r>\n          ▲                         ▲\n ─ ─ ─ ─ ─│─ ─ <s>with your permission</s> ─│─ ─ ─ ─ ─\n  ╭───────┴─────────────────────────┴───────╮\n  │  <s>PatchDawn</s> ◀────▶ <g>local model</g>           │\n  │      │                                  │\n  │  <b>chats · files · settings</b>               │\n  ╰──────────── <d>your computer</d> ──────────────╯"],
      ["Con /offline on, ninguna flecha cruza la línea.", "With /offline on, no arrow crosses the line."]],
    turn: [
      ["<b>mensaje</b> ─▶ <s>reunir contexto</s> ─▶ <g>modelo</g> ─▶ <s>comprobar</s> ─▶ <b>propuesta</b>\n                  ▲              │          │\n          <d>archivos, reglas,</d>     │   <r>no es válido</r>\n          <d>decisiones</d>            ◀──────────┘\n                              <d>máximo 3 intentos</d>",
        "<b>message</b> ─▶ <s>gather context</s> ─▶ <g>model</g> ─▶ <s>check</s> ─▶ <b>proposal</b>\n                  ▲             │        │\n            <d>files, rules,</d>    │   <r>not valid</r>\n            <d>decisions</d>        ◀────────┘\n                             <d>3 attempts at most</d>"],
      ["Si la respuesta no se puede usar, el modelo recibe la razón y lo intenta otra vez.", "If the reply cannot be used, the model receives the reason and tries again."]]
  };
  E.diagram = function (box, name) {
    var d = DRAW[name]; if (!d) return box.remove();
    box.outerHTML = '<figure class="draw"><pre role="img" aria-label="' + esc(t(d[1])) + '">' + t(d[0]).replace(/<(\/?)([sbgrd])>/g, function (_, close, k) { return close ? "</span>" : '<span class="' + k + '">'; }) + "</pre><figcaption>" + esc(t(d[1])) + "</figcaption></figure>";
  };
})();
