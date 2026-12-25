/* A pretend Terminal. It runs nothing: replies are recordings of PatchDawn 10.0.0
   with qwen3.5-9b, and files live in this object. */
(function () {
  "use strict";
  var t = PD.t, esc = PD.esc;
  var STORE = 'def total(price, quantity):\n    """Calculate the purchase total in whole units of currency."""\n    if price < 0 or quantity < 0:\n        raise ValueError("Price and quantity must be nonnegative")\n    return price + quantity\n';
  var FIXED = STORE.replace("price + quantity", "price * quantity");
  var DISCOUNT = '\n\ndef discounted(total, percent):\n    """Calculate the total minus the given percentage."""\n    if total < 0 or percent < 0 or percent > 100:\n        raise ValueError("Total and percent must be between 0 and 100")\n    return total - (total * percent / 100)\n';
  var CART = 'from store import total\n\n\ndef receipt(price, quantity):\n    """Return the text printed on the receipt."""\n    return "Total: " + str(total(price, quantity))\n';
  var TESTS = "import unittest\n\nfrom store import total\n\n\nclass StoreTests(unittest.TestCase):\n    def test_multiple_items(self):\n        self.assertEqual(total(15, 3), 45)\n\n    def test_zero_items(self):\n        self.assertEqual(total(15, 0), 0)\n\n    def test_negative_price(self):\n        with self.assertRaises(ValueError):\n            total(-1, 3)\n";
  var RULES = "# Practice store\n\nMultiply the unit price by the quantity to compute the purchase total. Both inputs must be nonnegative integers. Preserve validation. Edit only store.py and use the supplied tests to verify the change.\n";
  PD.practice = { store: STORE, fixed: FIXED, cart: CART };
  var SATURN = "Saturn has the most visible rings because its icy composition reflects sunlight more effectively than the darker, dustier rings of Jupiter, Uranus, or Neptune.";
  var LOGO = "█▀█ ▄▀▄ ▀█▀ █▀▀ █ █ █▀▄ ▄▀▄ █   █ █▄ █\n█▀▀ █▀█  █  █   █▀█ █ █ █▀█ █ █ █ █ ▀█\n▀   ▀ ▀  ▀  ▀▀▀ ▀ ▀ ▀▀  ▀ ▀ ▀▄▀▄▀ ▀  ▀";
  var LINE = "----------------------------------------------------------------------", BAR = "======================================================================";
  var MODELS = ["qwen/qwen3.5-9b", "qwen2.5-coder-7b-instruct"];

  /* Unified diff with three lines of context. */
  function diff(name, a, b) {
    if (a === b) return "";
    var x = a.replace(/\n$/, "").split("\n"), y = b.replace(/\n$/, "").split("\n"), n = x.length, m = y.length, d = [], i, j, ops = [];
    for (i = n; i >= 0; i--) { d[i] = []; for (j = m; j >= 0; j--) d[i][j] = i === n || j === m ? 0 : x[i] === y[j] ? d[i + 1][j + 1] + 1 : Math.max(d[i + 1][j], d[i][j + 1]); }
    for (i = j = 0; i < n || j < m;) { if (i < n && j < m && x[i] === y[j]) { ops.push([" ", x[i++], i, ++j]); } else if (j >= m || (i < n && d[i + 1][j] >= d[i][j + 1])) ops.push(["-", x[i++], i, j]); else ops.push(["+", y[j++], i, j]); }
    var hot = ops.map(function (o, k) { return o[0] !== " " ? k : -1; }).filter(function (k) { return k >= 0; }), from = Math.max(0, hot[0] - 3), to = Math.min(ops.length, hot[hot.length - 1] + 4), part = ops.slice(from, to);
    var la = part.filter(function (o) { return o[0] !== "+"; }).length, lb = part.filter(function (o) { return o[0] !== "-"; }).length;
    return "--- " + name + "\n+++ " + name + "\n@@ -" + (from + 1) + "," + la + " +" + (from + 1) + "," + lb + " @@\n" + part.map(function (o) { return o[0] + o[1]; }).join("\n");
  }

  PD.Sim = function (print) {
    var s = this;
    Object.assign(s, { print: print, place: "shell", dir: "~", profile: "Balanced", model: MODELS[0], server: true, files: null, folder: null, project: null, mode: "isolated", perm: "ask", rules: null, pending: null, state: "", writes: [], memory: [], goals: [], away: [], offline: false, hints: false, theme: "TON 618", chats: [], chat: null, custom: [], pref: {}, history: [], q: null, did: [] });
    s.fresh();
  };
  var P = PD.Sim.prototype;
  P.fresh = function () { this.files = { "AGENTS.md": RULES, "store.py": STORE, "test_store.py": TESTS }; };
  P.out = function (text, kind) { this.print(text, kind || "out"); };
  P.bad = function (text) { this.out("  × " + text); };
  P.note = function (pair) { this.print(t(pair), "note"); };
  P.ask = function (text, then) { this.q = { text: text, then: then }; };
  P.prompt = function () { return this.q ? this.q.text : this.place === "shell" ? this.dir + " %" : this.place === "picker" ? "Project ›" : "›"; };
  P.chatOnly = function () { var c = this.custom.find(function (x) { return x.name === this.profile; }, this); return this.profile === "Companion" || (c && c.base === "Companion"); };
  P.scope = function () { return this.profile + "|" + (this.chatOnly() ? "" : this.project); };
  P.saved = function () { var k = this.scope(); return this.chats.filter(function (c) { return c.scope === k && c.log.length; }); };
  P.log = function (role, text) {
    if (!this.chat) { var n = this.chats.filter(function (c) { return c.scope === this.scope(); }, this).length + 1; this.chat = { id: n, scope: this.scope(), name: "", log: [] }; this.chats.push(this.chat); }
    this.chat.log.push([role, text]);
  };
  P.run = function (line) {
    var s = this, q = s.q; line = line.replace(/\s+$/, "");
    s.print((q ? q.text : s.prompt()) + " " + line, q ? "answer" : "you");
    if (q) { s.q = null; q.then(line.trim()); s.did.push({ answer: line.trim(), to: q.text }); return; }
    if (!line.trim()) { if (s.place === "picker") s.pick(""); return; }
    if (s.place !== "picker") s.history.push(line);
    if (s.place === "shell") s.shell(line.trim()); else if (s.place === "picker") s.pick(line.trim().toLowerCase()); else s.app(line.trim());
  };

  /* ── The shell ── */
  P.shell = function (line) {
    var s = this, w = line.split(/\s+/), c = w[0]; s.did.push({ shell: line });
    if (/^(pd|patchdawn)$/.test(c)) {
      if (w[1] === "--version") return s.out("PatchDawn " + PD.current);
      if (w[1]) return s.note(["Aquí solo puedes usar «pd» y «pd --version».", "Here you can only use “pd” and “pd --version”."]);
      s.place = "picker"; s.out(LOGO, "logo");
      return s.out("\n∞  PatchDawn ───────────────────────────────── " + PD.current + "\n  [C]      Chat, study or research · no folder needed\n  [Enter]  Work on code · choose a folder\n" + (s.dir !== "~" ? "  [2]      Work on code in " + s.dir.split("/").pop() + "\n" : "") + "  [P]      Change how the AI behaves\n  [q]      Quit");
    }
    if (c === "pwd") return s.out("/Users/you" + s.dir.slice(1));
    if (c === "ls") return s.out(s.dir === "~" ? "Desktop     Documents   Downloads   store" : Object.keys(s.files).join("   "));
    if (c === "cd") { var to = (w[1] || "~").replace(/\/$/, ""); if (/^(~|\.\.|\/Users\/you)$/.test(to)) s.dir = "~"; else if (/^(~\/)?store$/.test(to)) s.dir = "~/store"; else s.out("cd: no such file or directory: " + to); return; }
    if (c === "cat") { var f = s.dir !== "~" && s.files[w[1]]; return s.out(f || "cat: " + (w[1] || "") + ": No such file or directory"); }
    if (c === "clear") return s.print("", "clear");
    if (c === "python3" && w[1] === "--version") return s.out("Python 3.14.0");
    if (c === "echo") return s.out(line.slice(5));
    if (c[0] === "/") { s.out("zsh: no such file or directory: " + c); return s.note(["Los comandos con / son de PatchDawn. Ábrelo primero con «pd».", "Commands with / belong to PatchDawn. Open it first with “pd”."]); }
    s.out("zsh: command not found: " + c);
    s.note(["Esta Terminal es simulada y conoce pocos comandos. Prueba «pd», «ls», «cd store» o «pwd».", "This Terminal is simulated and knows few commands. Try “pd”, “ls”, “cd store” or “pwd”."]);
  };

  /* ── Start menu ── */
  P.pick = function (key) {
    var s = this; s.did.push({ pick: key });
    if (key === "q") { s.place = "shell"; return; }
    if (key === "c") { s.profile = "Companion"; return s.enter(); }
    if (key === "p") return s.profiles();
    if (key === "" || key === "f" || key === "1" || (key === "2" && s.dir !== "~")) {
      if (key !== "2") s.note(["En tu Mac se abre Finder. Aquí eliges la tienda de práctica.", "On your Mac this opens Finder. Here the practice store is chosen."]);
      if (s.chatOnly()) s.profile = "Balanced";
      s.project = "store"; return s.enter();
    }
    s.out("  Choose Enter" + (s.dir !== "~" ? ", 2" : "") + ", C, P or q.");
  };
  P.enter = function () {
    var s = this; s.place = "app"; s.chat = null; s.perm = "ask";
    if (s.chatOnly()) return s.welcome();
    s.modes(function () { s.welcome(); });
  };
  P.welcome = function () {
    var s = this, chat = s.chatOnly();
    s.out("\n∞  PatchDawn ──────────────────────────── LM Studio · " + PD.current + "\n  Project    " + (chat ? "Companion" : s.project) + "\n  Model      " + s.model + "\n  Contents   " + (chat ? 0 : Object.keys(s.files).length) + " text files\n\n" + (chat ? "  /profile   How the AI acts    /chats     Open saved chats\n  /doctor    Check it all       /help      First steps" : "  /chats     Open saved chats   /history   Read this chat\n  /setup     Choose your AI     /doctor    Check it all\n  /theme     Choose background  /help      First steps") + (s.saved().length ? "\n  /resume    Resume the last session · /chats to browse" : ""));
  };
  P.modes = function (then) {
    var s = this;
    s.out("\n◇ How should the AI work? ──────────────\n  [1] I review each change first · Isolated  [Enter]\n  [2] The AI writes in my folder · Local\n  [3] Only read, change nothing · Plan");
    s.ask("  Mode ›", function (a) { s.mode = a === "2" ? "direct" : a === "3" ? "plan" : "isolated"; if (then) then(); });
  };

  /* ── Inside PatchDawn ── */
  P.app = function (line) {
    var s = this;
    if (line[0] !== "/") { s.did.push({ say: line }); return s.say(line); }
    var m = /^\/(\S*)\s*(.*)$/.exec(line), name = m[1].toLowerCase(), arg = m[2].trim(), c = PD.byName[name];
    s.did.push({ cmd: name, arg: arg });
    if (!c) {
      var near = name && PD.find(name, { type: "command", limit: 1 })[0];
      if (near && near.score > 12) return s.out("  Did you mean one of these? Type the full command to run it.\n  " + near.title.padEnd(14) + near.command.title[1]);
      return s.out("  No matching command. Try other words, /help chats or /help all.");
    }
    if (s.chatOnly() && !c.chat) return s.bad("Chat only · Switch to Balanced or Developer with /profile to use project tools.");
    if (DO[name]) return DO[name](s, arg);
    if (c.out) s.out(c.out);
    s.note(["Es una muestra grabada. La explicación completa está en la página de /" + name + ".", "This is a recorded sample. The full explanation is on the /" + name + " page."]);
    if (!c.out) s.note(c.then || c.title);
  };
  P.think = function () {
    var s = this; if (!s.server) { s.bad("Local model unavailable. Check /setup or /doctor."); return false; }
    s.out("  ◇ Querying " + s.model + " …", "dim"); return true;
  };
  P.say = function (text) {
    var s = this, low = text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    if (s.chatOnly()) {
      if (!s.think()) return; var reply;
      if (/planet|ring|anillo|saturn/.test(low)) reply = SATURN;
      else if (/unit test|prueba unitaria/.test(low)) reply = "A unit test verifies that a specific, isolated piece of code behaves as expected under defined conditions.";
      if (reply) { s.log("user", text); s.log("assistant", reply); return s.out("  " + reply); }
      s.log("user", text); s.log("assistant", t(["(respuesta del modelo)", "(model reply)"]));
      return s.note(["Aquí respondería tu modelo. El simulador no tiene una IA, así que guardó tu mensaje y sigue. Para ver una respuesta real grabada, pregunta por los anillos de los planetas.", "Your model would reply here. The simulator has no AI, so it saved your message and moves on. To see a real recorded answer, ask about planetary rings."]);
    }
    if (s.pending) return s.note(["Ya hay un cambio esperando. En el simulador decide primero con /diff, /test, /apply o /discard.", "A change is already waiting. In the simulator decide first with /diff, /test, /apply or /discard."]);
    var wantsCart = /cart|amount|recibo|receipt/.test(low) && s.files["cart.py"], fix = /total|multipl|store|quantity|cantidad|arregl|corrig|fix/.test(low), asks = /\?|^(where|how|what|why|donde|como|que|por que)\b/.test(low);
    if (s.mode === "plan" || s.hints || (asks && fix)) return s.rule(s.mode === "plan" || s.hints ? "read-only" : s.mode, function () {
      if (!s.think()) return; s.log("user", text);
      var r = s.hints ? "1. In `store.py`, the `total` function adds price and quantity directly. Check if you need to multiply price by quantity instead.\n2. In `test_store.py`, the test `test_multiple_items` expects 45 for inputs 15 and 3, which implies multiplication (15 * 3 = 45), not addition.\nDo you want to try updating the function now?" : "The total is calculated in the `total` function defined in `store.py`. The function adds the `price` and `quantity` parameters together (`return price + quantity`), which appears to be a simple summation.";
      s.log("assistant", r); s.out("  " + r);
    });
    if (!fix && !wantsCart) { s.log("user", text); return s.note(["Tu modelo prepararía un cambio con ese mensaje. El simulador solo sabe arreglar la tienda. Prueba: Fix total in store.py. It must multiply price by quantity.", "Your model would prepare a change from that message. The simulator only knows how to fix the store. Try: Fix total in store.py. It must multiply price by quantity."]); }
    if (s.files["store.py"].indexOf("price * quantity") > 0 && !wantsCart) return s.note(["La tienda ya está corregida. Usa /undo store.py si quieres repetir el ejercicio.", "The store is already fixed. Use /undo store.py to repeat the exercise."]);
    s.rule(s.mode, function () {
      if (!s.think()) return; s.log("user", text);
      var next = { "store.py": s.files["store.py"].replace("price + quantity", "price * quantity") }, reply = "Fixing total() in store.py to multiply price by quantity instead of adding them, while preserving the negative number validation.";
      if (wantsCart) { next["cart.py"] = s.files["cart.py"].replace("Total: ", "Amount due: "); reply = "I will edit store.py to multiply price by quantity and edit cart.py to change 'Total' to 'Amount due'."; }
      s.propose(next, reply); s.request = text;
      if (s.perm !== "ask" || s.mode === "direct") return s.test(true, function (ok) { if (ok) s.write(); });
      s.ask("Run unittest (1 file test*.py, including subfolders) in a restricted copy up to 3 times for this task? [y/N]", function (a) {
        if (!yes(a)) return s.out("  Verification pending. Use /test or /web.");
        s.test(true, function (ok) { if (ok) s.ask("Apply this change to the original? [y/N]", function (b) { if (yes(b)) s.write(); else s.out("  Original unchanged · /diff, /apply or /discard [file]"); }); });
      });
    });
  };
  function yes(a) { return /^(y|yes|s|si|sí)$/i.test(a); }
  P.rule = function (mode, then) {
    var s = this; s.out("  Attempt 1/3 · " + mode);
    if (s.rules) { s.out("  Project rules · AGENTS.md\n  Local read · " + s.reads()); return then(); }
    if (s.rules === false) { s.out("  Project rules not used · AGENTS.md · not accepted · /rules review\n  Local read · " + s.reads()); return then(); }
    s.out("  Project rules · AGENTS.md · 220 bytes · all files\n  │ # Practice store\n  │ Multiply the unit price by the quantity to compute the purchase total. Both inputs must be nonnegative integers. Preserve validation. Edit only store.py and use…");
    s.ask("Use these rules from AGENTS.md as guidance for all files? [y/N]", function (a) {
      s.rules = yes(a); s.out((s.rules ? "  Project rules · AGENTS.md" : "  Project rules not used · AGENTS.md · not accepted · /rules review") + "\n  Local read · " + s.reads()); then();
    });
  };
  P.reads = function () { return Object.keys(this.files).filter(function (f) { return /\.py$/.test(f); }).join(", "); };
  P.propose = function (next, reply) { this.pending = next; this.state = "new"; this.log("assistant", reply); this.out("  " + reply + "\n  Proposal · " + Object.keys(next).sort().join(", ") + " · /diff"); };
  P.verdict = function () { return this.state === "pass" ? "  Passed for this exact proposal · unittest · 0 new lines never ran" : this.state === "fail" ? "  Tests failed or incomplete for this proposal" : "  Not tested yet · /test runs this exact proposal"; };
  P.diffs = function (only) { var s = this; return Object.keys(s.pending).sort().filter(function (f) { return !only || f === only; }).map(function (f) { return diff(f, s.files[f] || "", s.pending[f]); }).join("\n"); };
  P.test = function (sure, then) {
    var s = this, code = (s.pending && s.pending["store.py"]) || s.files["store.py"], ok = code.indexOf("price * quantity") > 0;
    function go() {
      s.out("  › unittest · restricted temporary copy");
      if (ok) s.out("...\n" + LINE + "\nRan 3 tests in 0.000s\n\nOK\n\n  ✓ Tests passed");
      else s.out("F.F\n" + BAR + "\nFAIL: test_multiple_items (test_store.StoreTests.test_multiple_items)\n" + LINE + "\n    self.assertEqual(total(15, 3), 45)\nAssertionError: 18 != 45\n\n" + BAR + "\nFAIL: test_zero_items (test_store.StoreTests.test_zero_items)\n" + LINE + "\n    self.assertEqual(total(15, 0), 0)\nAssertionError: 15 != 0\n\n" + LINE + "\nRan 3 tests in 0.000s\n\nFAILED (failures=2)\n\n  × Verification failed or incomplete");
      if (s.pending) s.state = ok ? "pass" : "fail"; s.last = ok ? "pass" : "fail"; s.did.push({ tested: ok, proposal: !!s.pending }); if (then) then(ok);
    }
    if (sure || s.perm !== "ask") return go();
    s.ask("Run unittest (1 file test*.py, including subfolders) in a restricted copy up to 3 times for this task? [y/N]", function (a) { if (yes(a)) go(); else s.out("  Verification pending. Use /test or /web."); });
  };
  P.write = function (only) {
    var s = this;
    Object.keys(s.pending).sort().filter(function (f) { return !only || f === only; }).forEach(function (f) { s.writes.push({ file: f, before: s.files[f], after: s.pending[f], said: s.request, state: s.state }); s.files[f] = s.pending[f]; delete s.pending[f]; s.out("  ✓ Applied " + f); s.did.push({ applied: f, tested: s.state }); });
    if (!Object.keys(s.pending).length) s.pending = null; s.log("assistant", "Applied to original");
  };
  P.profiles = function (key) {
    var s = this, all = [["Balanced", "Code and everyday conversation"], ["Developer", "Software development only"], ["Companion", "Chat without a project or tools"]].concat(s.custom.map(function (c) { return [c.name, c.base]; }));
    function choose(a) {
      var low = a.toLowerCase(); if (!a) { return; }
      if (low === "new") return s.newProfile();
      if (low === "show") { var c = s.custom.find(function (x) { return x.name === s.profile; }); var row = all.find(function (x) { return x[0] === s.profile; }); s.out("  " + s.profile + " · " + row[1] + (c ? "\n  " + c.text : "") + (s.pref[s.profile] ? "\n  " + s.pref[s.profile] : "")); return; }
      if (low === "learn" || low === "forget") return s.learn(low);
      if (low === "model" || low === "reset") return s.out("  Active profile · " + s.profile + " · " + s.model);
      var hit = all.find(function (x, i) { return x[0].toLowerCase() === low || String(i + 1) === low; });
      if (!hit) return s.bad("Unknown profile. Open /profile to list profiles.");
      if (s.pending) return s.bad("Use /pause, /apply or /discard before switching profiles.");
      s.profile = hit[0]; s.did.push({ profile: hit[0] });
      if (!s.chatOnly() && !s.project) { s.note(["En tu Mac se abre Finder. Aquí eliges la tienda de práctica.", "On your Mac this opens Finder. Here the practice store is chosen."]); s.project = "store"; }
      s.place = "app"; s.chat = null; s.mode = "isolated"; s.perm = "ask"; s.welcome();
    }
    if (key) return choose(key);
    s.out("  ∞  AI Profiles\n" + all.map(function (p, i) { return "  " + (p[0] === s.profile ? "●" : " ") + "  " + (i + 1) + "  " + p[0] + "  ·  " + p[1]; }).join("\n") + "\n  new · Create custom profile\n  learn · Save a preference   forget · Clear preference");
    s.ask("Profile [number or name, Enter to cancel] ›", choose);
  };
  P.newProfile = function () {
    var s = this;
    s.ask("Profile name [Enter to cancel] ›", function (name) {
      if (!name) return;
      s.ask("Base · 1 Balanced / 2 Developer / 3 Companion [3] ›", function (b) {
        if (b && !/^[123]$/.test(b)) return s.bad("Choose 1, 2 or 3.");
        s.ask("Instructions [Enter to cancel] ›", function (text) {
          if (!text) return; var base = ["Balanced", "Developer", "Companion"][(b || 3) - 1];
          s.custom.push({ name: name, base: base, text: text }); s.did.push({ created: name, base: base }); s.profiles(name);
        });
      });
    });
  };
  P.learn = function (kind) {
    var s = this;
    function sure(value) {
      s.out("  Profile · " + s.profile + "\n  Current · " + (s.pref[s.profile] || "(none)") + "\n  New · " + (value || "(none)"));
      s.ask("Replace this preference in future prompts? [y/N]", function (a) { if (yes(a)) { s.pref[s.profile] = value; s.did.push({ learned: value }); s.out("  Active profile · " + s.profile + " · " + s.model); } });
    }
    if (kind === "forget") return sure("");
    s.ask("Remember for this profile [Enter to cancel] ›", function (v) { if (v) sure(v); });
  };
  P.open = function (chat) {
    var s = this; s.chat = chat; s.did.push({ opened: chat.id, name: chat.name }); s.welcome();
    var last = chat.log.filter(function (l) { return l[0] === "assistant"; }).slice(-1)[0];
    s.out("  Session " + chat.id + " · " + chat.log.length + " entries · /history" + (chat.name ? "\n  Name · " + chat.name : "\n  This chat has no name · /rename makes it easier to find") + (last ? "\n  Last result · " + last[1] : ""));
  };
  P.list = function (chats) { var s = this; return chats.slice().reverse().map(function (c) { var first = c.log.find(function (l) { return l[0] === "user"; }); return (s.chat === c ? "› " : "  ") + "/resume " + c.id + (c.when ? " · " + c.when : "") + " · " + (c.name || "Untitled") + (first ? " · " + first[1].slice(0, 74) : ""); }).join("\n"); };
  P.showGoal = function (g) {
    var s = this, done = g.steps.every(function (x) { return x.done; });
    s.out("Goal " + g.id + " · " + (done ? "done" : g.active ? "active" : "draft") + " · " + g.name + "\nNo standing permissions · calls " + g.calls + "/12\n" + g.steps.map(function (x, i) { var open = !x.after || (g.steps[x.after - 1] || {}).done; return "  " + (i + 1) + ". [" + (x.done ? "done" : open ? "ready" : "blocked") + "] " + x.text + (x.files ? "\n     Files · " + x.files : "") + (x.after ? "\n     Depends on · " + x.after : ""); }).join("\n"));
  };
  function plain(text) { return String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); }

  // Practice the guide's examples locally. Only the CLI has the full phrase matcher.
  function practiceHelp(phrase) {
    var chat = /^(?:buscar (?:un )?chat(?: de (.+))?|find (?:a )?chat(?: about (.+))?)$/i.exec(phrase.trim());
    if (chat) return "/chats" + (chat[1] || chat[2] ? " " + (chat[1] || chat[2]) : "");
    if (/^(?:cambiar (?:el )?fondo|change (?:the )?background)$/i.test(phrase.trim())) return "/theme";
    return "";
  }

  var DO = {
    help: function (s, a) {
      if (a === "all") return s.out(Object.keys(PD.groups).map(function (g) { var some = PD.commands.filter(function (c) { return c.group === g && (c.chat || !s.chatOnly()); }); return some.length ? "\n  " + PD.groups[g][1] + "\n" + some.map(function (c) { return "    /" + c.name.padEnd(13) + c.title[1]; }).join("\n") : ""; }).filter(Boolean).join("\n"));
      if (a === "chats") return s.out("Find an old chat\n  1. Run /chats.\n  2. Type a word you remember writing.\n  3. Choose with the arrows and press Enter.\n  Name the open chat with /rename Study notes.");
      if (a) {
        var suggestion = practiceHelp(a);
        if (suggestion) return s.out("  " + suggestion);
        return s.note(["Aquí puedes probar /help buscar chat de pizza o /help cambiar el fondo. La aplicación instalada reconoce más frases.", "Try /help find a chat about pizza or /help change the background here. The installed app recognizes more phrases."]);
      }
      s.out("Getting started · type a message or / for commands\n  /chats     Find chats by words you wrote\n  /history   Read this chat\n  /new       Start another chat\n  /rename    Give this chat a name\n  /setup     Connect LM Studio or Ollama\n  /theme     Preview backgrounds\n" + (s.chatOnly() ? "" : "  /files     See project files\n  /diff      Review suggested edits\n") + "  /profile   Switch profiles\n  /exit      Save and quit\n\n  /help chats   Find and name chats\n  /help all     All commands");
    },
    status: function (s) {
      var head = "  AI Profile · " + s.profile + "\n  " + (s.chat ? "Session " + s.chat.id + " · /resume " + s.chat.id + " to resume" + (s.chat.name ? "\n  Name · " + s.chat.name : "") : "New chat · /chats to open a saved conversation");
      if (s.chatOnly()) return s.out(head + "\n  Conversation only · no project access · " + s.model);
      s.out(head + "\n  " + (s.pending ? Object.keys(s.pending).length : 0) + " proposed · /diff · " + s.writes.length + " reversible in project · /backups · /undo\n  " + s.theme + "\n~/store\n" + (s.perm === "full" ? "direct / full project" : s.mode) + " LM Studio " + s.model + "\n  /permissions · " + s.perm + " · this chat only\n" + Object.keys(s.files).length + " text files · " + (s.pending ? Object.keys(s.pending).length : 0) + " pending");
    },
    setup: function (s) {
      if (!s.server) s.note(["En esta misión el servidor de LM Studio está apagado. Se enciende solo al ejecutar /setup.", "In this mission the LM Studio server is off. Running /setup turns it on by itself."]); s.server = true;
      s.out("  [1] LM Studio     [2] Ollama (experimental)");
      s.ask("Local server [Enter to cancel] ›", function (a) {
        if (!a) return; if (a === "2") return s.bad("Local server busy or unavailable. Try again in a few seconds."); if (a !== "1") return s.out("  Choose 1 or 2.");
        s.out("  1  " + MODELS[0] + "\n     about 7.2 GB at 4-bit, fits\n  2  " + MODELS[1] + "\n     about 5.9 GB at 4-bit, fits");
        s.ask("Model [Enter to cancel] ›", function (b) { if (!MODELS[b - 1]) return; s.model = MODELS[b - 1]; s.did.push({ setup: s.model }); s.out("  ✓ Local model saved · LM Studio " + s.model); });
      });
    },
    model: function (s) { s.out("  1  " + MODELS[0] + "\n  2  " + MODELS[1]); s.ask("Model [Enter to cancel] ›", function (b) { if (MODELS[b - 1]) { s.model = MODELS[b - 1]; s.did.push({ model: s.model }); s.out("  Active model · LM Studio " + s.model); } }); },
    doctor: function (s) { s.out("  Doctor mode · checks everything and changes nothing of yours\n  ✓ Program · PatchDawn " + PD.current + " is complete.\n  ✓ Your data · " + s.saved().length + " chats and your settings are fine.\n" + (s.server ? "  ✓ AI · " + s.model + " answered in 0.3 seconds." : "  × AI · LM Studio does not answer.") + "\n  ✓ Privacy · Your AI is open only to this computer.\n  ✓ Safe tests · Your code can be tested in a separate copy.\n  · Internet · Not checked.\n  ✓ Chats · 15 checked, all fine.\n\n" + (s.server ? "  ✓ Everything works." : "  1 thing to look at\n  1  AI · LM Studio does not answer.\n     Open LM Studio and start its server. Then choose an AI.\n     /setup")); },
    chats: function (s, a) {
      var all = s.saved();
      s.out("  Profile " + s.profile + (s.chatOnly() ? "" : " · Project " + s.project));
      if (!all.length && !a) return s.out("  No saved chats here yet. Send a message or switch with /profile.");
      if (a) all = all.filter(function (c) { return plain(c.name + " " + c.log.filter(function (l) { return l[0] === "user"; }).map(function (l) { return l[1]; }).join(" ")).indexOf(plain(a)) >= 0; });
      s.did.push({ found: all.length, word: a });
      if (!all.length) {
        s.out("  No matches in titles or your own messages here.");
        return s.note(["En el simulador usa /chats para quitar el filtro o cambia con /profile y repite la búsqueda.", "In the simulator, use /chats to clear the filter or switch with /profile and repeat the search."]);
      }
      s.out(s.list(all)); s.note(["En tu Mac es una lista con flechas. Aquí abre uno con /resume y su número.", "On your Mac this is a list you move through with arrows. Here open one with /resume and its number."]);
    },
    sessions: function (s) { var all = s.saved(); s.out(all.length ? s.list(all) : "  No saved chats here yet."); },
    resume: function (s, a) {
      var all = s.saved(); if (s.pending) return s.bad("Use /pause to keep pending proposals before resuming.");
      var hit = !a ? all.filter(function (c) { return c !== s.chat; }).slice(-1)[0] || all.slice(-1)[0] : all.find(function (c) { return String(c.id) === a || plain(c.name) === plain(a); });
      if (!hit) return s.bad("Session not found here. Use /chats to choose a saved chat."); s.open(hit);
      if (hit.paused) { s.pending = hit.paused; s.state = "new"; delete hit.paused; }
    },
    history: function (s, a) {
      if (!s.chat || !s.chat.log.length) return s.out("  This chat has no messages yet.\n" + (s.saved().length ? "  Recent chats · " + s.profile + " · /chats to search by title or words you wrote\n" + s.list(s.saved().slice(-3)) : ""));
      var log = s.chat.log, m = /^search\s+(.+)/.exec(a);
      if (m) { var found = log.map(function (l, i) { return [i + 1, l]; }).filter(function (x) { return plain(x[1][1]).indexOf(plain(m[1])) >= 0; }).reverse(); return s.out(found.map(function (x) { return "  /history " + x[0] + " · " + x[1][0] + " · " + x[1][1].slice(0, 100); }).join("\n") + "\n  Matching entries · " + found.length); }
      if (a) return log[a - 1] ? s.out(a + " " + log[a - 1][0] + " " + log[a - 1][1]) : s.bad("Choose a message from 1 to " + log.length + ". Try /history 1 for the first message or /chats for saved chats.");
      s.out("  Messages in this chat · /history 1 opens the first message\n" + log.map(function (l, i) { return (i + 1) + " " + l[0] + " " + l[1].slice(0, 110); }).join("\n"));
    },
    "new": function (s) { if (s.pending) return s.bad("Use /pause to save the proposal, /apply or /discard."); s.chat = null; s.perm = "ask"; if (s.chatOnly()) return s.welcome(); s.welcome(); s.modes(); },
    rename: function (s, a) {
      if (!s.chat) return s.bad("Send a message first. Then try /rename Study notes.");
      function set(n) { if (!n) return; s.chat.name = n; s.did.push({ renamed: n }); s.out("  Session " + s.chat.id + " · " + n); }
      if (a) return set(a); s.ask("Chat name [Enter to cancel] ›", set);
    },
    btw: function (s, a) { if (!a) return s.bad("Ask without saving. Try /btw How do rainbows form?"); if (s.think()) { if (/unit test/i.test(a)) s.out("  A unit test verifies that a specific, isolated piece of code behaves as expected under defined conditions."); else s.note(["Aquí respondería tu modelo, sin guardar la pregunta en el chat.", "Your model would reply here, without saving the question in the chat."]); } },
    copy: function (s) { var l = s.chat && s.chat.log.filter(function (x) { return x[0] === "assistant"; }).slice(-1)[0]; if (!l) return s.bad("No saved reply to copy."); s.out("  ✓ Copied the last reply"); s.note(["El simulador no toca tu portapapeles.", "The simulator does not touch your clipboard."]); },
    exit: function (s) { if (s.pending) { s.log("assistant", "Proposal"); s.chat.paused = s.pending; s.pending = null; } s.place = "shell"; s.out("  Tokens · total 170 · input 111 · output 59"); if (s.chat) s.out("  /resume " + s.chat.id + " to return"); s.did.push({ exited: true }); s.chat = null; },
    profile: function (s, a) { s.profiles(a); },
    theme: function (s, a) {
      if (!a) { s.out("  Settings / PATCHDAWN WORLDS / global\n" + PD.worlds.map(function (w, i) { return "  " + String(i + 1).padStart(2) + "  " + w[0] + (w[0] === s.theme ? "  active" : ""); }).join("\n") + "\n  21  Original PatchDawn"); return s.ask("  Number, Enter >", function (b) { var w = PD.worlds[b - 1]; if (w) DO.theme(s, w[0]); else if (b === "21") DO.theme(s, "Original"); }); }
      var names = PD.worlds.map(function (w) { return w[0]; }).concat("Original"), hit = names.find(function (n) { return n.toLowerCase().indexOf(a.toLowerCase()) === 0; });
      if (!hit) return s.bad("Use /theme with one of these. " + names.join(", "));
      s.theme = hit; s.did.push({ theme: hit }); s.out("  global / theme = " + hit); s.print(hit, "world");
    },
    ambient: function (s, a) { s.out("  global / ambient = " + (a === "off" ? "False" : "True")); s.print(a === "off" ? "" : s.theme, "world"); },
    effects: function (s, a) { s.out("  global / reactive = " + (a === "off" ? "False" : "True")); },
    offline: function (s, a) {
      if (a === "on") { s.offline = true; s.did.push({ offline: true }); return s.out("  ✓ Offline in every PatchDawn window, also after a restart.\n  Remote models, nodes and browser checks are unavailable. See /doctor."); }
      if (a === "off") return s.ask("Allow outside connections again? Each one still asks first. [y/N]", function (b) { if (yes(b)) { s.offline = false; s.did.push({ offline: false }); s.out("  Offline mode off."); } });
      s.did.push({ offlineCheck: s.offline });
      s.out(s.offline ? "  Offline mode · on · tried just now\n    ✓ Connection to an outside address · refused\n    ✓ Name lookup · refused\n    ✓ Program outside a sandbox · refused\n    Allowed · 127.0.0.1 ports 1234 and 11434\n    LM Studio and Ollama are separate programs with their own settings." : "  Offline mode · off · /offline on refuses every outside connection");
    },
    privacy: function (s) { s.out("  Model connections · offline mode " + (s.offline ? "on" : "off") + "\n  Active · LM Studio · " + s.model + "\n  Local models receive the prompt, preferences and chat history.\n  LM Studio · 127.0.0.1:1234 · visible listeners on loopback only\n  External requests require approval. Review the actual message preview."); },
    files: function (s) { s.out(Object.keys(s.files).sort().join("\n")); },
    read: function (s, a) { var f = s.files[a.split(" ")[0]]; if (!f) return s.bad("Choose a name from /files. For example, /read README.md or /read README.md 10."); s.log("user", "Excerpt from " + a); s.out("Excerpt from " + a.split(" ")[0] + " starting at line 1\n" + f); },
    index: function (s, a) { if (!a) return s.out("  Local index · 2 files · 2 parsed · 0 incomplete\n  /index SYMBOL · /refs SYMBOL · /deps [file] · name matches, not resolved calls"); s.refs(a, true); },
    refs: function (s, a) { if (!a) return s.bad("Use /refs NAME."); s.refs(a, false); },
    deps: function (s) { s.out("  test_store.py:1 · disk · import · unittest\n  test_store.py:3 · disk · import · store\n  2 matches"); },
    plan: function (s) { s.mode = "plan"; s.did.push({ mode: "plan" }); s.out("  Read-only"); },
    workspace: function (s, a) { if (a) return s.out(PD.byName.workspace.out); s.modes(function () { s.did.push({ mode: s.mode }); }); },
    permissions: function (s, a) {
      function set(k) {
        if (k === "ask") { s.perm = "ask"; s.did.push({ perm: "ask" }); return s.out("  Permissions · Ask for approval · this chat only\n  External transfers and new repair files still require approval."); }
        s.out((k === "auto" ? "Allow direct file edits after passing tests, new files without tests and automatic built-in tests in restricted copies." : "Full project access: allow direct edits including unverified changes to existing files and automatic runs of approved tests and checks in restricted copies.") + "\nProject: ~/store");
        s.ask("Allow for this chat only? [y/N]", function (b) { if (yes(b)) { s.perm = k; s.did.push({ perm: k }); s.out("  Permissions · " + (k === "auto" ? "Approve for me" : "Full access · project only") + " · this chat only\n  External transfers and new repair files still require approval."); } });
      }
      if (/^(ask|auto|full)$/.test(a)) return set(a);
      s.out("  Permissions / this chat only / " + s.perm + "\n    1  Ask for approval\n       Review tests and writes before they run.\n    2  Approve for me\n       Run built-in tests. Apply passing edits and new files.\n    3  Full access · project only\n       Also edit untested files and run approved checks.\n  Network approval stays on. Enter cancels.");
      s.ask("  Mode ›", function (b) { var k = ["ask", "auto", "full"][b - 1]; if (k) set(k); });
    },
    diff: function (s, a) { if (!s.pending) return s.out("  No pending proposals."); if (a && !s.pending[a]) return s.bad("No pending proposal for this file."); s.did.push({ saw: true }); s.out(s.diffs(a) + "\n" + s.verdict()); },
    test: function (s, a) { if (a === "show") return s.out("  No approved test command. Use /test setup."); if (a) return s.note(["El simulador solo usa las pruebas incluidas. Escribe /test.", "The simulator only uses the built-in tests. Type /test."]); s.test(false); },
    pick: function (s) {
      if (!s.pending) return s.out("  No pending proposals."); var parts = Object.keys(s.pending).sort(), keep = [], at = 0; s.out(s.verdict());
      (function next() {
        if (at === parts.length) {
          if (keep.length === parts.length) return s.out("  Every part kept. Proposal unchanged · /test or /apply");
          s.out("  Keep " + keep.length + " · reject " + (parts.length - keep.length) + " · comment 0");
          return s.ask("Drop the rejected parts from this proposal? [y/N]", function (b) { if (!yes(b)) return s.out("  Proposal unchanged."); parts.forEach(function (f) { if (keep.indexOf(f) < 0) delete s.pending[f]; }); if (!keep.length) s.pending = null; s.state = "new"; s.did.push({ picked: keep.slice() }); s.out("  ✓ Kept " + keep.length + " of " + parts.length + " parts" + (keep.length ? "\n  Not tested yet · /test runs this exact proposal" : "")); });
        }
        s.out("  Part " + (at + 1) + " of " + parts.length + " · " + parts[at] + "\n" + s.diffs(parts[at]).split("\n").slice(2).join("\n"));
        s.ask("  [y] keep  [n] reject ›", function (b) { if (!/^[yn]$/i.test(b)) { s.note(["Contesta y o n. En PatchDawn también puedes comentar con c.", "Answer y or n. In PatchDawn you can also comment with c."]); return next(); } if (/y/i.test(b)) keep.push(parts[at]); at++; next(); });
      })();
    },
    apply: function (s, a) {
      if (s.mode === "plan") return s.bad("Plan mode. Use /workspace to edit."); if (!s.pending) return s.out("  No pending proposals."); if (a && !s.pending[a]) return s.bad("No pending proposal for this file.");
      s.out(s.diffs(a) + "\n" + s.verdict());
      s.ask(s.state === "pass" ? "Apply to original? [y/N]" : s.state === "fail" ? "Tests failed or incomplete. Apply to original anyway? [y/N]" : "Apply to original? [y/N]", function (b) { if (yes(b)) s.write(a); else s.out("  Original unchanged · /diff, /apply or /discard [file]"); });
    },
    discard: function (s, a) { if (!s.pending) return s.out("  No pending proposals."); s.ask("Discard selected proposals? [y/N]", function (b) { if (yes(b)) { if (a && s.pending[a]) delete s.pending[a]; else s.pending = null; if (s.pending && !Object.keys(s.pending).length) s.pending = null; s.did.push({ discarded: true }); } }); },
    pause: function (s) { s.log("assistant", "Proposal"); var c = s.chat, n = s.pending ? Object.keys(s.pending).length : 0; if (s.pending) c.paused = s.pending; s.pending = null; s.chat = null; s.welcome(); s.did.push({ paused: true }); s.out("  Session paused · " + n + " pending · /resume " + c.id + " · New isolated chat"); },
    undo: function (s, a) {
      var i = s.writes.length - 1; if (a) while (i >= 0 && s.writes[i].file !== a) i--; var w = s.writes[i]; if (!w) return s.out("  Nothing to undo.");
      if (s.mode === "plan") return s.bad("Undo is unavailable in plan mode."); s.out(diff(w.file, s.files[w.file], w.before));
      s.ask("Undo the last change to " + w.file + "? [y/N]", function (b) { if (yes(b)) { s.files[w.file] = w.before; s.writes.splice(i, 1); s.did.push({ undone: w.file }); s.out("  ✓ Undone " + w.file); } });
    },
    backups: function (s) { s.out(s.writes.map(function (w, i) { return (i + 1) + " " + w.file; }).join("\n") || "  "); },
    rewind: function (s, a) {
      var asks = s.chat ? s.chat.log.filter(function (l) { return l[0] === "user"; }) : [], m = /^(\d+)\s+(chat|files|both)$/.exec(a);
      if (!m) return s.out("  Restore to just before a request · active files per turn\n" + asks.map(function (l, i) { return "  " + (i + 1) + " · " + l[1].slice(0, 90); }).join("\n") + "\n  /rewind [N chat|files|both] or /rewind undo");
      if (s.pending) return s.bad("Finish or cancel pending work first."); if (!asks[m[1] - 1]) return s.bad("Choose a request from the list.");
      var text = asks[m[1] - 1][1], back = m[2] === "chat" ? [] : s.writes.slice(); s.out("  Before · " + text.slice(0, 90) + "\n" + (m[2] === "files" ? "  Keep this chat unchanged." : "  New chat · keep 0 of " + s.chat.log.length + " entries. Original stays at /resume " + s.chat.id + ".") + (back.length ? "\n" + back.map(function (w) { return "  File · " + w.file + "\n" + diff(w.file, s.files[w.file], w.before); }).join("\n") : ""));
      s.ask("Rewind as shown? [y/N]", function (b) { if (!yes(b)) return s.out("  Cancelled."); back.reverse().forEach(function (w) { s.files[w.file] = w.before; }); if (back.length) s.writes = []; if (m[2] !== "files") s.chat = null; s.did.push({ rewound: m[2] }); s.out("  Restored · /rewind undo"); });
    },
    hints: function (s, a) { if (a === "on" || a === "off") { s.hints = a === "on"; s.did.push({ hints: s.hints }); } s.out(s.hints ? "  Hints · on in this project. PatchDawn guides and you write the code.\n  Ask again after you edit a file. /hints off to let it propose changes." : "  Hints · off · /hints on to get guidance instead of edits"); },
    memory: function (s, a) {
      var m = /^remember\s+([^=]+)=\s*(.+)$/.exec(a), tail = "\n  /memory remember topic [scope] = value · /memory recall question · /memory retract ID · /memory forget ID · /memory off";
      function show() { var clash = s.memory.some(function (x, i) { return s.memory.some(function (y, j) { return i !== j && x[1] === y[1]; }); }); s.out("  Project memory · " + s.memory.length + " decisions · local only" + (clash ? "\n  Conflicting decisions · /memory conflicts · /memory resolve ID to keep one" : "") + s.memory.slice().reverse().map(function (x) { return "\n  #" + x[0] + " · " + x[1] + " = " + x[2] + " · manual"; }).join("") + tail); }
      if (m) { s.serial = (s.serial || 0) + 1; s.memory.push([s.serial, m[1].trim(), m[2].trim()]); s.did.push({ remembered: m[1].trim() }); return show(); }
      if (/^remember/.test(a)) return s.bad("Use /memory remember topic [scope] = value. Keep it short and exclude credentials.");
      m = /^(resolve|forget)\s+#?(\d+)/.exec(a);
      if (m) { var it = s.memory.find(function (x) { return x[0] === +m[2]; }); if (!it) return s.bad("Decision not found in this project."); s.memory = s.memory.filter(function (x) { return m[1] === "forget" ? x !== it : x === it || x[1] !== it[1]; }); s.did.push({ resolved: m[1] }); return s.out(m[1] === "forget" ? "  Forgot #" + it[0] : "  Kept #" + it[0] + " · original chats unchanged"); }
      if (/^(project|conflicts|recall)/.test(a)) return show();
      s.out("  /memory project · /memory remember topic [scope] = value · /memory conflicts · /memory retract ID · /memory history");
    },
    goal: function (s, a) {
      var m = /^(new|draft)\s*(.*)$/.exec(a), id = /^(\w+)\s+(\d+)/.exec(a), g = id && s.goals[id[2] - 1];
      if (m && m[1] === "new") {
        if (!m[2]) return s.bad("Use /goal new OBJECTIVE."); var steps = [];
        return (function step() {
          s.ask("Step " + (steps.length + 1) + " [Enter to finish] ›", function (text) {
            if (!text) {
              if (!steps.length) return s.out("  Cancelled."); g = { id: s.goals.length + 1, name: m[2], steps: steps, calls: 0 }; s.goals.push(g); s.did.push({ goal: steps.length }); s.showGoal(g);
              return s.ask("Accept this plan without executing steps or granting permissions? [y/N]", function (b) { if (yes(b)) { g.active = true; s.did.push({ accepted: g.id }); s.out("  Goal " + g.id + " active. No steps executed."); } else s.out("  Saved as draft · /goal accept " + g.id); });
            }
            s.ask("Files [optional, comma-separated] ›", function (files) {
              if (/test_/.test(files)) return s.bad("Invalid, protected or excluded plan path.");
              s.ask("Depends on [optional, step numbers separated by commas] ›", function (d) { steps.push({ text: text, files: files, after: +d || 0 }); step(); });
            });
          });
        })();
      }
      if (m) { s.note(["El borrador lo escribe tu modelo. En el simulador usa /goal new y escribe tú los pasos.", "Your model writes the draft. In the simulator use /goal new and write the steps yourself."]); return; }
      if (!a) return s.out(s.goals.map(function (x) { return "  " + x.id + " · " + (x.active ? "active" : "draft") + " · " + x.name; }).join("\n") || "  No goals on this page.");
      if (!g) return s.bad("Goal not found in this project.");
      if (id[1] === "show") return s.showGoal(g);
      if (id[1] === "accept") { if (g.active) return s.bad("Only drafts can be accepted."); s.showGoal(g); return s.ask("Accept this plan without executing steps or granting permissions? [y/N]", function (b) { if (yes(b)) { g.active = true; s.did.push({ accepted: g.id }); s.out("  Goal " + g.id + " active. No steps executed."); } }); }
      if (id[1] === "next") {
        if (!g.active) return s.bad("Plan is not active. Review /goal show " + g.id + "."); if (s.pending) return s.bad("Use /pause to save the proposal, /apply or /discard.");
        var n = g.steps.findIndex(function (x) { return !x.done; }), st = g.steps[n]; if (!st) return s.out("  Every step is done."); s.showGoal(g);
        return s.ask("Run only step " + (n + 1) + " in isolated mode with local model " + s.model + "? [y/N]", function (b) {
          if (!yes(b)) return; s.out("  Goal " + g.id + " · step " + (n + 1) + " · task " + (n + 1));
          s.rule("isolated", function () {
            if (!s.think()) return; g.calls++; s.request = st.text; s.log("user", st.text); var code = s.files["store.py"];
            if (/discount|descuento/.test(plain(st.text)) && code.indexOf("discounted") < 0) {
              s.propose({ "store.py": code + DISCOUNT }, "Added discounted(total, percent) function to store.py that calculates the total minus the given percentage, preserving existing validation logic.");
              if (code.indexOf("price * quantity") < 0) return s.ask("Run unittest (1 file test*.py, including subfolders) in a restricted copy up to 3 times for this task? [y/N]", function (y1) {
                if (!yes(y1)) return s.out("  Verification pending. Use /test or /web.");
                s.test(true, function () {
                  s.out("  Checking the proposal again. Project failures may be unrelated.\n  Attempt 2/3 · isolated"); s.think(); g.calls++;
                  s.propose({ "store.py": FIXED + DISCOUNT }, "The tests expect total(price, quantity) to be price * quantity, but the current implementation adds them. I will fix the total function to multiply price by quantity."); s.test(true, finish);
                });
              });
            } else { s.propose({ "store.py": code.indexOf("price * quantity") < 0 ? code.replace("price + quantity", "price * quantity") : code + "\n# " + st.text + "\n" }, "Prepared the change for this step."); s.note(["Este cambio es un ejemplo escrito para el simulador.", "This change is an example written for the simulator."]); }
            s.test(true, finish);
            function finish(ok) { if (!ok) return; s.ask("Apply this change to the original? [y/N]", function (y2) { if (!yes(y2)) return s.out("  Original unchanged · /diff, /apply or /discard [file]"); s.write(); st.done = true; s.did.push({ step: n + 1 }); s.showGoal(g); }); }
          });
        });
      }
      s.out(PD.byName.goal.out || "");
    },
    why: function (s, a) {
      var file = a.split(":")[0]; if (!file) return s.bad("Use /why FILE, /why FILE:LINE or /replay [CHAT]."); if (!s.files[file]) return s.bad("File not found.");
      var w = s.writes.filter(function (x) { return x.file === file; }).slice(-1)[0], rows = s.files[file].trim().split("\n"); s.did.push({ why: file });
      if (!w) return s.out(file + " · " + rows.length + " lines\n  Lines 1-" + rows.length + " · already there"); var old = w.before.split("\n"), first = rows.findIndex(function (r, i) { return r !== old[i]; }) + 1;
      s.out(file + " · " + rows.length + " lines\n  Lines 1-" + (first - 1) + " · already there\n\n  Lines " + first + (rows.length > first ? "-" + rows.length : "") + " · change 1 · chat " + (s.chat ? s.chat.id : 1) + "\n    You asked · " + w.said + "\n    Written by · LM Studio " + s.model + "\n    Tests · " + (w.state === "pass" ? "OK · tests in a copy · unittest" : "not run") + "\n    Approval · You approved this change");
    },
    replay: function (s) { if (!s.chat) return s.bad("This chat has no messages yet. Use /chats to open a saved chat."); var log = s.chat.log, i = 0; s.did.push({ replay: true }); s.out("  Replay of chat " + s.chat.id + " · " + log.length + " steps · nothing runs again"); (function next() { s.out("  " + (i + 1) + "/" + log.length + " · " + (log[i][0] === "user" ? "You" : "Answer") + "\n  " + log[i][1]); if (++i < log.length) s.ask("  Enter for the next step · q to stop ›", function (a) { if (a !== "q") next(); }); else s.out("  End of the replay"); })(); },
    explain: function (s) { if (!s.pending && !s.writes.length) return s.bad("No change to explain. Use /explain [FILE] or /explain quiz [FILE]."); if (s.think()) { s.did.push({ explained: true }); s.out(PD.byName.explain.out); } },
    context: function (s) { var n = s.chat ? s.chat.log.length * 28 : 0; s.out("  Context used ~" + Math.round((470 + n) / 48.08) + "% · ~" + (470 + n) + " of 4808 input tokens · ~" + (4338 - n) + " free\n  Window 8192 (detected) · response 3000 · reserve 384\n  Saved summaries 0 · /history keeps the originals"); },
    compact: function (s) { s.out("  This conversation is already short. Keeping it in full."); },
    rules: function (s, a) { if (a === "review") { s.rules = null; return s.out("  AGENTS.md · 220 bytes · all files · not used until accepted"); } s.out("  AGENTS.md · 220 bytes · all files · " + (s.rules ? "accepted" : "not used until accepted") + "\n  Guidance for local models only. Rules never grant permissions."); },
    git: function (s) { s.out("Git unavailable in this project."); },
    tasks: function (s) { s.out(s.writes.length ? s.writes.map(function (w, i) { return "  " + (i + 1) + " · completed · applied · chat 1 · " + String(w.said).slice(0, 70); }).join("\n") : "  No tasks on this page."); }
  };
  P.refs = function (name, defs) {
    var s = this, hits = []; name = name.split(/\s/)[0].replace(/\W/g, "");
    if (!name) return s.bad("Use /refs NAME.");
    Object.keys(s.files).filter(function (f) { return /\.py$/.test(f); }).sort().forEach(function (f) { s.files[f].split("\n").forEach(function (l, i) { if (new RegExp("\\b" + name + "\\b").test(l.replace(/"[^"]*"/g, ""))) { var d = new RegExp("def " + name).test(l); if (defs || !d) hits.push("  " + f + ":" + (i + 1) + " · disk · " + (d ? "definition" : "reference") + " · " + name); } }); });
    s.out(hits.join("\n") + (hits.length ? "\n" : "") + "  " + hits.length + " matches");
  };
  PD.simulates = function (c) { return !!(DO[c.name] || c.out); };

  /* ── The window ── */
  PD.tty = function (box, options) {
    options = options || {};
    box.innerHTML = '<div class="tty"><div class="tty-top"><strong>' + t(["Simulación", "Simulation"]) + "</strong><span>" + t(["Nada se ejecuta en tu computadora", "Nothing runs on your computer"]) + '</span><button type="button" data-restart>' + t(["Reiniciar", "Restart"]) + '</button></div><div class="tty-out" tabindex="0" role="log" aria-label="' + t(["Salida de la terminal simulada", "Output of the simulated terminal"]) + '"></div><div class="tty-menu" role="listbox" id="tty-menu" hidden></div><form class="tty-in"><b></b><input type="text" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="send" aria-label="' + t(["Escribe en la terminal simulada", "Type in the simulated terminal"]) + '"><button type="submit" aria-label="' + t(["Enviar", "Send"]) + '">↵</button></form></div>';
    var out = box.querySelector(".tty-out"), form = box.querySelector("form"), input = box.querySelector("input"), ps = box.querySelector(".tty-in b"), menu = box.querySelector(".tty-menu"), sim, back = -1, items = [], at = -1, wide = 0;
    /* A phone fits about 45 characters. Shorten rules and stack side-by-side columns. */
    function fit(text) {
      if (!text || !out.clientWidth) return text;
      if (!wide) { var ruler = document.createElement("span"); ruler.textContent = "0000000000"; out.appendChild(ruler); wide = Math.floor((out.clientWidth - 32) / (ruler.getBoundingClientRect().width / 10)); ruler.remove(); }
      return text.split("\n").map(function (l) {
        if (l.length <= wide) return l;
        if (/─{8,}/.test(l)) return l.replace(/─{8,}/, function (r) { return "─".repeat(Math.max(3, r.length - (l.length - wide))); });
        if (/^([=-])\1{19,}$/.test(l)) return l.slice(0, wide);
        var two = /^( +\/\S+ +\S.*?\S) {2,}(\/\S+ +.*)$/.exec(l); return two ? two[1] + "\n  " + two[2] : l;
      }).join("\n");
    }
    function print(text, kind) {
      if (kind === "clear") { out.innerHTML = ""; return; }
      if (kind === "world") { if (options.world) options.world(text); return; }
      var p = document.createElement("p"); if (!text) return;
      if (kind === "logo") { p.innerHTML = text.split("\n").map(function (l, i) { return '<span style="color:' + ["#d7afff", "#87afff", "#afffff"][i] + '">' + esc(l) + "</span>"; }).join("\n"); p.setAttribute("aria-label", "PatchDawn"); }
      else if (kind === "you") { p.className = "t-you"; p.textContent = text; } else if (kind === "answer") { p.className = "tty-q"; p.textContent = text; }
      else if (kind === "note") { p.className = "t-dim"; p.textContent = "[" + t(["Simulación", "Simulation"]) + "] " + text; } else if (kind === "dim") { p.className = "t-dim"; p.textContent = text; }
      else p.innerHTML = PD.paint(fit(text));
      out.appendChild(p); while (out.childElementCount > 400) out.firstChild.remove();
    }
    function sync() {
      var q = sim.q && sim.q.text, long = q && q.length > 24; form.classList.toggle("asking", !!q);
      if (long) { var old = out.querySelector(".waiting"); if (old) old.remove(); var p = document.createElement("p"); p.className = "tty-q waiting"; p.textContent = q; out.appendChild(p); }
      ps.textContent = long ? "›" : sim.prompt(); input.setAttribute("aria-label", (q || sim.prompt()) + " " + t(["Escribe en la terminal simulada", "Type in the simulated terminal"])); out.scrollTop = out.scrollHeight;
    }
    function suggest() {
      var v = input.value, m = /^\/([a-z]*)$/.exec(v); items = []; at = -1;
      if (sim.place === "app" && !sim.q && m) { var q = m[1], ok = PD.commands.filter(function (c) { return c.chat || !sim.chatOnly(); }); items = ok.filter(function (c) { return c.name.indexOf(q) === 0; }); if (!items.length && q.length > 2) items = PD.find(q, { type: "command", limit: 4 }).map(function (d) { return d.command; }).filter(function (c) { return ok.indexOf(c) >= 0; }); }
      var phrase = sim.place === "app" && !sim.q && /^\/help\s+(.+)$/i.exec(v);
      var fillText = phrase && practiceHelp(phrase[1]);
      if (fillText) {
        var cmd = PD.byName[fillText.split(" ")[0].slice(1)];
        if (cmd.chat || !sim.chatOnly()) items = [{ name: fillText.slice(1), title: cmd.title, preview: true }];
      }
      menu.hidden = !items.length; input.setAttribute("aria-expanded", !!items.length); input.removeAttribute("aria-activedescendant");
      menu.innerHTML = items.map(function (c, i) { return '<div role="option" id="tty-o' + i + '" data-i="' + i + '" aria-selected="false"><b>/' + esc(c.name) + "</b><span>" + esc(t(c.title)) + "</span></div>"; }).join("");
    }
    function move(n) { at = (n + items.length) % items.length; Array.from(menu.children).forEach(function (o, i) { o.setAttribute("aria-selected", i === at); if (i === at) o.scrollIntoView({ block: "nearest" }); }); input.setAttribute("aria-activedescendant", "tty-o" + at); }
    function fill(i) {
      var item = items[i];
      input.value = "/" + item.name + (item.preview ? "" : " ");
      suggest(); input.focus();
    }
    function send(text) {
      var w = out.querySelector(".waiting"); if (w) w.remove();
      sim.run(text); input.value = ""; back = -1; suggest(); sync(); if (options.after) options.after(sim);
    }
    function restart(quiet) { out.innerHTML = ""; wide = 0; sim = new PD.Sim(print); if (options.start) options.start(sim); input.value = ""; back = -1; suggest(); sync(); if (!quiet) { input.focus(); PD.say(t(["Terminal reiniciada", "Terminal restarted"])); if (options.after) options.after(sim); } }
    input.setAttribute("role", "combobox"); input.setAttribute("aria-controls", "tty-menu"); input.setAttribute("aria-autocomplete", "list");
    input.oninput = suggest;
    input.onkeydown = function (e) {
      if (e.isComposing) return; var open = items.length > 0;
      if (open && (e.key === "ArrowDown" || e.key === "ArrowUp")) { e.preventDefault(); move(at < 0 ? (e.key === "ArrowDown" ? 0 : items.length - 1) : at + (e.key === "ArrowDown" ? 1 : -1)); }
      /* Tab completes only what was started, so the keyboard can always leave. */
      else if (open && e.key === "Tab" && !e.shiftKey && input.value.length > 1) { e.preventDefault(); fill(Math.max(0, at)); }
      else if (open && e.key === "Enter" && at >= 0) { e.preventDefault(); fill(at); }
      else if (open && e.key === "Escape") { e.preventDefault(); items = []; menu.hidden = true; input.setAttribute("aria-expanded", "false"); }
      else if (e.ctrlKey && e.key === "u") { e.preventDefault(); input.value = ""; suggest(); }
      else if (!open && e.key === "ArrowUp" && sim.history.length) { e.preventDefault(); back = back < 0 ? sim.history.length - 1 : Math.max(0, back - 1); input.value = sim.history[back]; }
      else if (!open && e.key === "ArrowDown" && back >= 0) { e.preventDefault(); back++; input.value = sim.history[back] || ""; if (back >= sim.history.length) back = -1; }
    };
    menu.onmousedown = function (e) { var o = e.target.closest("[data-i]"); if (o) { e.preventDefault(); fill(+o.dataset.i); } };
    form.onsubmit = function (e) {
      e.preventDefault();
      if (items.length && items[0].preview) return fill(0);
      send(input.value);
    };
    out.onclick = function () { if (!String(getSelection())) input.focus({ preventScroll: true }); };
    box.querySelector("[data-restart]").onclick = function () { restart(); };
    restart(true);
    return { send: send, type: function (text) { input.value = text; suggest(); input.focus(); }, restart: restart, sim: function () { return sim; }, focus: function () { input.focus({ preventScroll: true }); } };
  };
  /* Quiet setup for a scene: run lines without showing them. */
  PD.prepare = function (sim, lines) { var p = sim.print; sim.print = function () {}; lines.forEach(function (l) { sim.run(l); }); sim.print = p; sim.did = []; sim.history = []; };

  PD.terminalPage = function (area, name) {
    var c = name && PD.byName[name], tries = [["pd", ["Abrir PatchDawn", "Open PatchDawn"]], ["c", ["Conversar sin carpeta", "Chat without a folder"]], ["/help", ["Ver los primeros pasos", "See the first steps"]]];
    var html = PD.areaHead(area) + '<div class="wide"><div class="sim"><div class="box"></div><div class="aside"><h2>' + t(["Prueba con", "Try"]) + '</h2><div class="tries col"></div><h2>' + t(["Tienda de práctica", "Practice store"]) + '</h2><p>' + t(["Archivos que existen solo en esta página.", "Files that only exist on this page."]) + '</p><div class="files"></div></div></div><p class="hint">' + t(["Las respuestas del modelo son grabaciones de PatchDawn 10.0.0 con qwen3.5-9b. Si escribes algo distinto, el simulador te avisa que ahí contestaría tu modelo.", "Model replies are recordings of PatchDawn 10.0.0 with qwen3.5-9b. If you type something else, the simulator tells you that your model would answer there."]) + "</p></div>";
    return { title: t(area.title), path: "terminal", html: html, mount: function (root) {
      PD.mountSky(root); var side = root.querySelector(".tries"), files = root.querySelector(".files"), open = "store.py";
      function after(s) {
        var next = s.q ? (/\[y\/N\]/.test(s.q.text) ? ["y", "n"] : /Mode/.test(s.q.text) ? ["1", "3"] : /Local server|^Model/.test(s.q.text) ? ["1"] : /Profile \[/.test(s.q.text) ? ["Companion", "new"] : /keep/.test(s.q.text) ? ["y", "n"] : []) : s.place === "shell" ? ["pd", "ls", "cd store"] : s.place === "picker" ? ["c", "f", "p"] : s.chatOnly() ? ["Which planet has the most visible rings?", "/rename Saturn", "/chats rings", "/profile Balanced", "/exit"] : s.pending ? ["/diff", "/test", "/apply", "/discard"] : s.writes.length ? ["/why store.py", "/undo store.py", "/rewind", "/status"] : ["/test", "Fix total in store.py. It must multiply price by quantity.", "/read store.py", "/permissions", "/help all"];
        side.innerHTML = next.map(function (x) { return '<button type="button" class="chip" data-send="' + esc(x) + '">' + esc(x) + "</button>"; }).join("") || '<p class="soft">' + t(["Escribe tu respuesta.", "Type your answer."]) + "</p>";
        files.innerHTML = "<ul>" + Object.keys(s.files).map(function (f) { return "<li><span>" + f + "</span>" + (s.pending && s.pending[f] ? "<em>" + t(["propuesta", "proposal"]) + "</em>" : s.writes.some(function (w) { return w.file === f; }) ? "<em>" + t(["cambiado", "changed"]) + "</em>" : "") + "</li>"; }).join("") + "</ul><pre>" + esc(s.files[open]) + "</pre>";
      }
      var tty = PD.tty(root.querySelector(".box"), { after: after, start: function (s) { if (c) { PD.prepare(s, c.chat ? ["pd", "c"] : ["pd", "f", "1"]); s.welcome(); } else s.note(["Escribe pd y pulsa Enter para abrir PatchDawn.", "Type pd and press Enter to open PatchDawn."]); } });
      after(tty.sim()); side.onclick = function (e) { var b = e.target.closest("[data-send]"); if (b) { tty.send(b.dataset.send); tty.focus(); } };
      if (c && c.name === "help") tty.type(t(["/help buscar chat de pizza", "/help find a chat about pizza"]));
      else if (c) tty.type(c.ex && c.ex[0] ? c.ex[0][0] : "/" + c.name);
    } };
  };
})();
