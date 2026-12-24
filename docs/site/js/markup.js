/* A small Markdown reader for the lessons, plus shared interface pieces. */
(function () {
  "use strict";
  var esc = PD.esc, t = PD.t;
  var ICONS = {
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>', close: '<path d="m6 6 12 12M18 6 6 18"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/>',
    moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/>',
    pause: '<path d="M8.5 5v14M15.5 5v14"/>', play: '<path d="M8 5.2v13.6L19 12Z"/>',
    copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5v-2a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>', right: '<path d="M5 12h14M13 6l6 6-6 6"/>', left: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    star: '<path d="m12 4 2.4 5.1 5.6.7-4.1 3.8 1.1 5.5L12 16.4 7 19.1l1.1-5.5L4 9.8l5.6-.7Z"/>',
    out: '<path d="M9 6h9v9M18 6 7 17"/>', undo: '<path d="M4 9h10a5 5 0 0 1 0 10h-4M8 5 4 9l4 4"/>', link: '<path d="M10 14a4 4 0 0 0 6 .4l2.5-2.5a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-6-.4l-2.5 2.5a4 4 0 0 0 5.7 5.7l1-1"/>'
  };
  PD.icon = function (name) { return '<svg class="i" viewBox="0 0 24 24" aria-hidden="true">' + ICONS[name] + "</svg>"; };

  PD.reaches = {
    look: { name: ["Solo mira", "Only looks"], text: ["Lee y muestra. No guarda ni cambia nada.", "Reads and shows. Saves and changes nothing."], waves: 6 },
    keep: { name: ["Guarda en PatchDawn", "Saves in PatchDawn"], text: ["Cambia tus chats, ajustes o permisos dentro de PatchDawn. Tus archivos siguen igual.", "Changes your chats, settings or permissions inside PatchDawn. Your files stay the same."], waves: 4 },
    edit: { name: ["Cambia tu proyecto", "Changes your project"], text: ["Puede escribir en los archivos de tu carpeta. Antes te muestra qué va a pasar.", "Can write to files in your folder. It shows you what will happen first."], waves: 2.5 },
    leave: { name: ["Puede salir de tu computadora", "Can leave your computer"], text: ["Puede contactar otro servidor. Siempre pregunta antes de enviar.", "Can contact another server. It always asks before sending."], waves: 1.5 }
  };
  PD.wave = function (waves) {
    var d = "M0 7", n = 44 / waves / 2, up = true;
    for (var x = 0; x < 43.9; x += n) { d += "Q" + (x + n / 2).toFixed(1) + " " + (up ? -2 : 16) + " " + (x + n).toFixed(1) + " 7"; up = !up; }
    return '<svg viewBox="0 0 44 14" aria-hidden="true"><path d="' + d + '"/></svg>';
  };
  PD.reach = function (id, short) {
    var r = PD.reaches[id];
    return '<span class="reach ' + id + '">' + PD.wave(r.waves) + (short ? '<span class="sr">' + esc(t(r.name)) + "</span>" : esc(t(r.name))) + "</span>";
  };

  PD.copyButton = function (text) {
    return '<button class="copy" type="button" data-copy="' + esc(text) + '" aria-label="' + esc(t(["Copiar ", "Copy "]) + text) + '"><svg class="i a" viewBox="0 0 24 24" aria-hidden="true">' + ICONS.copy + '</svg><svg class="i b" viewBox="0 0 24 24" aria-hidden="true">' + ICONS.check + "</svg></button>";
  };

  var PLACES = {
    term: [["En la Terminal", "In Terminal"], "%"], pd: [["Dentro de PatchDawn", "Inside PatchDawn"], "›"],
    out: [["Verás algo parecido a esto", "You will see something like this"]], file: [["Archivo", "File"]], real: [["Salida real de PatchDawn 10.0.0", "Real output from PatchDawn 10.0.0"]], text: [["Texto", "Text"]]
  };
  PD.paint = function (text) {
    return text.split("\n").map(function (line) {
      var safe = esc(line), kind = "";
      if (/^\+(?!\+\+)/.test(line)) kind = "add"; else if (/^-(?!--|-)/.test(line) && !/^- /.test(line)) kind = "del";
      else if (/^@@/.test(line) || /^(---|\+\+\+) /.test(line)) kind = "hunk";
      else if (/^\s+✓/.test(line) || /^OK$/.test(line)) kind = "ok"; else if (/^\s+×/.test(line) || /^(FAIL|FAILED|AssertionError)/.test(line)) kind = "bad";
      else if (/^› /.test(line)) kind = "you";
      return kind ? '<span class="t-' + kind + '">' + safe + "</span>" : safe;
    }).join("\n");
  };
  PD.block = function (kind, body, label) {
    var place = PLACES[kind] || PLACES.text, head = '<div class="where">' + esc(label || t(place[0])) + "</div>";
    if (!place[1]) return '<div class="term out">' + head + '<pre tabindex="0">' + PD.paint(body) + "</pre></div>";
    return '<div class="term ' + kind + '">' + head + body.split("\n").filter(Boolean).map(function (line) {
      return '<div class="line"><i aria-hidden="true">' + place[1] + "</i><code>" + esc(line) + "</code>" + PD.copyButton(line) + "</div>";
    }).join("") + "</div>";
  };

  // Pages serves docs/ as the site root. Parent paths would land on the user's site.
  PD.docHref = function (path) {
    if (location.protocol === "file:") return path;
    return new URL(path, "https://github.com/Perrodevs/patchdawn/blob/main/docs/").href;
  };

  function inline(text, linked) {
    var held = [];
    function hold(html) { held.push(html); return "\u0001" + (held.length - 1) + "\u0002"; }
    text = text.replace(/`([^`]+)`/g, function (_, code) {
      var name = /^\/([a-z]+)\b/.exec(code), html = "<code>" + esc(code) + "</code>";
      if (name && linked && !linked.has(name[1]) && PD.byName[name[1]]) {
        linked.add(name[1]);
        html = '<a class="cmd" href="' + PD.href("commands/" + name[1]) + '">' + html + "</a>";
      }
      return hold(html);
    });
    text = text.replace(/\[\[([^\]]+)\]\]/g, function (_, keys) { return hold(keys.split("+").map(function (k) { return "<kbd>" + esc(k) + "</kbd>"; }).join(" ")); });
    text = esc(text).replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, function (_, label, to) {
      if (/^https?:/.test(to)) return '<a href="' + to + '" target="_blank" rel="noopener noreferrer">' + label + '<span class="sr">' + t([" (abre otra pestaña)", " (opens a new tab)"]) + "</span></a>";
      if (/^doc:/.test(to)) return '<a href="' + PD.docHref(to.slice(4)) + '">' + label + "</a>";
      return '<a href="' + PD.href(to) + '">' + label + "</a>";
    }).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[\s(«“])\*([^*\n]+)\*/g, "$1<em>$2</em>");
    return text.replace(/\u0001(\d+)\u0002/g, function (_, n) { return held[+n]; });
  }
  PD.inline = inline;

  PD.md = function (source, linked) {
    linked = linked || new Set();
    var lines = source.replace(/^\n+|\s+$/g, "").split("\n"), html = "", i = 0, m;
    function until(test) { var out = []; while (i < lines.length && !test(lines[i])) out.push(lines[i++]); return out; }
    while (i < lines.length) {
      var line = lines[i];
      if (!line.trim()) { i++; continue; }
      if ((m = /^```(\w+)?\s*(.*)$/.exec(line))) {
        i++; var body = until(function (l) { return /^```/.test(l); }).join("\n"); i++;
        html += PD.block(m[1] || "text", body, m[2]);
      } else if ((m = /^(##+) (.+?)(?:\s*\{#([\w-]+)\})?$/.exec(line))) {
        i++; var tag = "h" + m[1].length;
        html += "<" + tag + (m[3] ? ' id="' + m[3] + '" tabindex="-1"' : "") + ">" + inline(m[2], linked) + "</" + tag + ">";
      } else if ((m = /^:::(\w+)\s*(.*)$/.exec(line))) {
        i++; var inside = until(function (l) { return /^:::$/.test(l); }).join("\n"); i++;
        html += '<div class="note ' + m[1] + '">' + (m[2] ? "<strong>" + inline(m[2], linked) + "</strong>" : "") + PD.md(inside, linked) + "</div>";
      } else if ((m = /^\{\{(\w+)(?:\s+(.+))?\}\}$/.exec(line))) {
        i++; html += '<div class="embed" data-embed="' + m[1] + '" data-arg="' + esc(m[2] || "") + '"></div>';
      } else if (/^\|/.test(line)) {
        var rows = until(function (l) { return !/^\|/.test(l); }).map(function (r) { return r.replace(/^\||\|$/g, "").replace(/\\\|/g, "\u0003").split("|").map(function (c) { return c.trim().replace(/\u0003/g, "|"); }); });
        var head = rows.shift(); if (/^-+$/.test((rows[0] || [""])[0])) rows.shift();
        html += '<div class="table" tabindex="0" role="group" aria-label="' + t(["Tabla", "Table"]) + '"><table><thead><tr>' + head.map(function (c) { return '<th scope="col">' + inline(c, linked) + "</th>"; }).join("") + "</tr></thead><tbody>" +
          rows.map(function (r) { return "<tr>" + r.map(function (c, n) { return n ? "<td>" + inline(c, linked) + "</td>" : '<th scope="row">' + inline(c, linked) + "</th>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>";
      } else if (/^(-|\d+\.) /.test(line)) {
        var ordered = /^\d/.test(line), items = [];
        while (i < lines.length && (ordered ? /^\d+\. /.test(lines[i]) : /^- /.test(lines[i]))) {
          var item = [lines[i++].replace(/^(-|\d+\.) /, "")];
          while (i < lines.length && (/^ {3}/.test(lines[i]) || (!lines[i].trim() && /^ {3}/.test(lines[i + 1] || "")))) item.push(lines[i++].slice(3));
          while (i < lines.length && !lines[i].trim() && (ordered ? /^\d+\. /.test(lines[i + 1] || "") : /^- /.test(lines[i + 1] || ""))) i++;
          items.push(item.length > 1 ? PD.md(item.join("\n"), linked) : "<p>" + inline(item[0], linked) + "</p>");
        }
        html += (ordered ? '<ol class="steps">' : '<ul class="dots">') + items.map(function (x) { return "<li>" + x + "</li>"; }).join("") + (ordered ? "</ol>" : "</ul>");
      } else {
        html += "<p>" + inline(until(function (l) { return !l.trim() || /^(```|:::|##|\{\{|\||- |\d+\. )/.test(l); }).join(" "), linked) + "</p>";
      }
    }
    return html;
  };
  /* Plain text for search, without markup. */
  PD.plain = function (source) {
    return source.replace(/\{\{.*?\}\}|\{#[\w-]+\}|```\w*.*|:::\w*/g, " ").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/[`*#|]/g, " ").replace(/\s+/g, " ").trim();
  };
})();
