/* ASCII skies on a canvas. Each scene writes a light level per cell. Only cells
   that change are painted, and nothing runs while hidden, paused or offscreen. */
(function () {
  "use strict";
  var GLYPHS = " .,:;-~=+*xoX#%@";
  var RAMP = {
    /* The solar palette of TON 618 in PatchDawn. */
    night: ["0a0416", "351269", "701eaf", "b929b8", "fb3966", "fc6228", "ffaf38", "ffe59b", "fffced"],
    day: ["f3e6ee", "e5cbdc", "d9a5c4", "cf7ba4", "c9527c", "b8374f", "9a2a34", "6d1b35", "3a0f30"]
  };
  var LEVELS = 24, atlases = {}, live = new Set(), timer = 0;

  function mix(ramp, at) {
    var p = at * (ramp.length - 1), i = Math.min(ramp.length - 2, Math.floor(p)), f = p - i, out = [];
    for (var c = 0; c < 3; c++) {
      var a = parseInt(ramp[i].substr(c * 2, 2), 16), b = parseInt(ramp[i + 1].substr(c * 2, 2), 16);
      out.push(Math.round(a + (b - a) * f));
    }
    return "rgb(" + out + ")";
  }

  function atlas(theme, cw, ch, dpr) {
    var id = [theme, cw, ch, dpr].join();
    if (atlases[id]) return atlases[id];
    var c = document.createElement("canvas"), w = Math.round(cw * dpr), h = Math.round(ch * dpr);
    c.width = w * GLYPHS.length; c.height = h * LEVELS;
    var g = c.getContext("2d");
    g.font = "500 " + ch * 0.8 * dpr + "px 'PD Mono', Menlo, monospace";
    g.textAlign = "center"; g.textBaseline = "middle";
    for (var l = 0; l < LEVELS; l++) {
      g.fillStyle = mix(RAMP[theme], (l + 1) / LEVELS);
      for (var s = 1; s < GLYPHS.length; s++) g.fillText(GLYPHS[s], (s + 0.5) * w, (l + 0.55) * h);
    }
    return (atlases[id] = { image: c, w: w, h: h });
  }

  /* Tileable noise. Cheap enough to sample for every cell and frame. */
  var N = 128, field = new Float32Array(N * N), seed = 7;
  function random() { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }
  (function () {
    [[8, 0.5], [16, 0.28], [32, 0.15], [64, 0.07]].forEach(function (o) {
      var n = o[0], grid = [], i, x, y;
      for (i = 0; i < n * n; i++) grid.push(random());
      for (y = 0; y < N; y++) for (x = 0; x < N; x++) {
        var u = x * n / N, v = y * n / N, a = Math.floor(u), b = Math.floor(v);
        var f = u - a, k = v - b; f = f * f * (3 - 2 * f); k = k * k * (3 - 2 * k);
        var p = grid[b * n + a], q = grid[b * n + (a + 1) % n];
        var r = grid[(b + 1) % n * n + a], s = grid[(b + 1) % n * n + (a + 1) % n];
        field[y * N + x] += o[1] * ((p + (q - p) * f) * (1 - k) + (r + (s - r) * f) * k);
      }
    });
  })();
  function noise(u, v) {
    var x = u * N, y = v * N, a = Math.floor(x), b = Math.floor(y), f = x - a, k = y - b;
    var i = ((b % N) + N) % N * N, j = (((b + 1) % N) + N) % N * N, p = ((a % N) + N) % N, q = (p + 1) % N;
    return (field[i + p] * (1 - f) + field[i + q] * f) * (1 - k) + (field[j + p] * (1 - f) + field[j + q] * f) * k;
  }
  function hash(x, y) { var h = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return h - Math.floor(h); }

  function stars(out, w, h, t, density) {
    for (var y = 0; y < h; y++) for (var x = 0; x < w; x++) {
      var i = y * w + x; if (out[i] > 0.06) continue;
      var k = hash(x, y);
      if (k < density) out[i] = 0.1 + 0.3 * hash(y, x) * (0.72 + 0.28 * Math.sin(t * (0.5 + k * 160) + k * 9000));
    }
  }

  var SCENES = {
    /* Light rays bent by a Schwarzschild black hole, traced once per cell. The
       disk then turns with Kepler speed, brighter where it moves toward you. */
    blackhole: function (w, h, aspect, o) {
      var unit = o.unit || 0.056, cx = o.x, cy = o.y, tilt = 0.15, roll = -0.21;
      var count = w * h, R = new Float32Array(count * 2), A = new Float32Array(count * 2), B = new Float32Array(count * 2);
      var shadow = new Uint8Array(count), IN = 2.6, OUT = 12, D = 26;
      var ct = Math.cos(tilt), st = Math.sin(tilt), cr = Math.cos(roll), sr = Math.sin(roll);
      for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
        var sx = (i + 0.5 - cx * w) / (h * aspect * unit * 1), sy = (cy * h - j - 0.5) / (h * unit);
        var X = sx * cr - sy * sr, Y = sx * sr + sy * cr, n = (j * w + i) * 2;
        if (X * X + Y * Y > 260) continue;
        var px = 0, py = D * st, pz = -D * ct;
        /* forward, up and right vectors of the camera */
        var dx = X, dy = -st * D + ct * Y, dz = ct * D + st * Y, m = Math.hypot(dx, dy, dz);
        dx /= m; dy /= m; dz /= m;
        var hx = py * dz - pz * dy, hy = pz * dx - px * dz, hz = px * dy - py * dx;
        var h2 = hx * hx + hy * hy + hz * hz, found = 0;
        for (var s = 0; s < 420; s++) {
          var r2 = px * px + py * py + pz * pz, r = Math.sqrt(r2);
          if (r < 1.02) { shadow[n / 2] = 1; break; }
          if (r > D + 3 && s > 20) break;
          var dt = Math.max(0.03, Math.min(1.1, 0.075 * r)), a = -1.5 * h2 / (r2 * r2 * r);
          dx += a * px * dt; dy += a * py * dt; dz += a * pz * dt;
          var qx = px + dx * dt, qy = py + dy * dt, qz = pz + dz * dt;
          if (py * qy < 0 && found < 2) {
            var f = py / (py - qy), ax = px + (qx - px) * f, az = pz + (qz - pz) * f, rr = Math.hypot(ax, az);
            if (rr > IN && rr < OUT) {
              var beta = Math.sqrt(1 / (2 * (rr - 1))), speed = Math.hypot(dx, dy, dz);
              var toward = (-(-az / rr) * dx - (ax / rr) * dz) / speed;
              var g = Math.sqrt(1 - 1.5 / rr) / (1 - beta * toward);
              var edge = Math.min(1, (rr - IN) / 0.5) * Math.min(1, (OUT - rr) / 6);
              R[n + found] = rr; A[n + found] = Math.atan2(az, ax);
              B[n + found] = Math.pow(IN / rr, 1.35) * edge * Math.pow(g, 1.35) * 2.1;
              found++;
            }
          }
          px = qx; py = qy; pz = qz;
        }
      }
      return function (out, t, wake) {
        var T = 26, p1 = (t % T) / T, p2 = ((t + T / 2) % T) / T, w1 = 1 - Math.abs(p1 * 2 - 1);
        for (var c = 0; c < count; c++) {
          var light = 0;
          for (var k = 0; k < 2; k++) {
            var b = B[c * 2 + k]; if (!b) continue;
            var r = R[c * 2 + k], a = A[c * 2 + k] / 6.2832, spin = 1.5 / Math.pow(r, 1.5);
            var n1 = noise(a * 1 + spin * (p1 - 0.5) * T * 0.35, r * 0.17), n2 = noise(a * 1 + spin * (p2 - 0.5) * T * 0.35 + 0.37, r * 0.17 + 0.5);
            var n = n1 * w1 + n2 * (1 - w1);
            light += b * Math.max(0.08, (n - 0.3) * 3.1);
          }
          out[c] = light ? (1 - Math.exp(-light * 1.15)) * wake : 0;
          if (shadow[c] && !light) out[c] = -1;
        }
        stars(out, w, h, t, 0.018);
      };
    },
    galaxy: function (w, h, aspect, o) {
      return function (out, t, wake) {
        for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
          var x = (i - o.x * w) / (h * aspect), y = (j - o.y * h) / h, u = x * 0.95 + y * 0.31, v = (y * 0.95 - x * 0.31) * 2.5;
          var r = Math.hypot(u, v) * 2.1, a = Math.atan2(v, u);
          var arm = Math.cos(2 * a + 5.2 * Math.log(r + 0.08) + t * 0.16), dust = noise(u * 0.6 + 0.3, v * 0.6 + t * 0.004);
          var l = 0.95 * Math.exp(-r * 6) + Math.exp(-r * 1.9) * Math.max(0, arm) * (0.35 + dust) * 0.95 + Math.exp(-r * 2.4) * 0.16;
          out[j * w + i] = l > 0.05 ? Math.min(1, l) * wake : 0;
        }
        stars(out, w, h, t, 0.02);
      };
    },
    pulsar: function (w, h, aspect, o) {
      return function (out, t, wake) {
        var spin = t * 0.55, lean = Math.sin(spin) * 0.9 - 0.5, bx = Math.cos(lean), by = Math.sin(lean);
        for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
          var x = (i - o.x * w) / (h * aspect), y = (j - o.y * h) / h, r = Math.hypot(x, y) + 0.001;
          var along = Math.abs(x * bx + y * by), off = Math.abs(x * by - y * bx), wide = 0.02 + along * 0.13;
          var beam = Math.exp(-(off * off) / (wide * wide)) * Math.exp(-along * 0.85) * (0.55 + 0.6 * noise(along * 0.7 - t * 0.12, off * 2));
          var ring = 0.4 * Math.exp(-Math.pow((r - ((t * 0.09) % 1) * 1.1) / 0.02, 2)) * Math.exp(-r * 2);
          var l = Math.exp(-r * 22) * 1.6 + beam * 0.85 + ring;
          out[j * w + i] = l > 0.05 ? Math.min(1, l) * wake : 0;
        }
        stars(out, w, h, t, 0.02);
      };
    },
    /* A planet's edge. The sun climbs with o.progress, which the guide uses to
       show how much a reader has learned. */
    dawn: function (w, h, aspect, o) {
      return function (out, t, wake) {
        var p = o.progress == null ? 0.62 : 0.1 + 0.9 * o.progress, R = o.radius || 2.4, up = (o.level || 0.34) - R;
        var sun = (o.x - 0.5) * w / h / aspect + (o.progress == null ? 0 : 0);
        for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
          var x = (i - 0.5 * w) / (h * aspect), y = 0.5 - j / h, d = Math.hypot(x, y - up) - R, l = 0;
          var near = Math.exp(-Math.pow((x - sun) / (0.35 + p * 1.5), 2));
          if (d < 0) l = Math.max(0, 0.07 + d * 0.2) * (0.4 + near) * (noise(x * 0.3 + t * 0.003, d * 0.8) > 0.5 ? 1 : 0.35) * (0.3 + p);
          else {
            l = Math.exp(-d / (0.018 + 0.1 * p * near)) * (0.22 + 0.78 * near) * (0.25 + 0.75 * p);
            var s = Math.hypot(x - sun, y - (up + R - 0.06 + p * 0.2));
            l += Math.exp(-Math.pow(s / (0.06 + 0.1 * p), 2)) * 1.1 * Math.min(1, p * 3) + Math.exp(-s * (7 - p * 3)) * p * 0.6;
          }
          out[j * w + i] = l > 0.045 ? Math.min(1, l) * wake : 0;
        }
        stars(out, w, h, t, 0.016 * (1.1 - p));
      };
    },
    /* Your computer in the center. Orbits stay inside the horizon. */
    horizon: function (w, h, aspect, o) {
      return function (out, t, wake) {
        for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
          var x = (i - o.x * w) / (h * aspect), y = (j - o.y * h) / h, r = Math.hypot(x, y * 1.15), a = Math.atan2(y, x), l = 0;
          l = Math.exp(-Math.pow((r - 0.43) / 0.014, 2)) * (0.45 + 0.55 * noise(a / 6.2832 + t * 0.01, 0.2));
          [[0.12, 0.8, 0.95], [0.2, -0.45, 0.8], [0.28, 0.3, 0.7], [0.35, -0.2, 0.6]].forEach(function (k, n) {
            var trail = ((a - t * k[1] - n * 1.7) % 6.2832 + 6.2832) % 6.2832; if (k[1] < 0) trail = 6.2832 - trail;
            l += Math.exp(-Math.pow((r - k[0]) / 0.012, 2)) * k[2] * Math.exp(-(6.2832 - trail) * 0.7);
          });
          l += Math.exp(-r * 30) * 1.5;
          out[j * w + i] = l > 0.05 ? Math.min(1, l) * wake : 0;
        }
        stars(out, w, h, t, 0.016);
      };
    },
    comet: function (w, h, aspect, o) {
      return function (out, t, wake) {
        var bob = Math.sin(t * 0.25) * 0.03;
        for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
          var x = (i - (o.x - 0.12) * w) / (h * aspect), y = (j - (o.y + 0.12 + bob) * h) / h, u = x * 0.9 - y * 0.43, v = y * 0.9 + x * 0.43;
          var head = Math.exp(-Math.hypot(u, v) * 16) * 1.5, l = head;
          if (u > 0) {
            var wide = 0.02 + u * 0.14, tail = Math.exp(-Math.pow(v / wide, 2)) * Math.exp(-u * 1.35);
            l += tail * (0.25 + 1.1 * noise(u * 0.8 - t * 0.09, v * 2.2)) + 0.5 * Math.exp(-Math.pow((v - u * u * 0.22 - 0.02) / (wide * 0.35), 2)) * Math.exp(-u * 1.1) * noise(u * 1.5 - t * 0.16, 0.4);
          }
          out[j * w + i] = l > 0.05 ? Math.min(1, l) * wake : 0;
        }
        stars(out, w, h, t, 0.02);
      };
    },
    nebula: function (w, h, aspect, o) {
      return function (out, t, wake) {
        for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) {
          var x = (i - o.x * w) / (h * aspect), y = (j - o.y * h) / h;
          var warp = noise(x * 0.22 + t * 0.003, y * 0.3), gas = noise(x * 0.3 + warp * 0.5, y * 0.45 + warp * 0.4 - t * 0.002);
          var l = Math.max(0, gas - 0.42) * 2.8 * Math.exp(-(x * x * 0.8 + y * y * 3.4));
          out[j * w + i] = l > 0.05 ? Math.min(0.92, l) * wake : 0;
        }
        stars(out, w, h, t, 0.034);
      };
    }
  };

  function Sky(canvas, scene, options) {
    this.canvas = canvas; this.scene = scene;
    this.o = Object.assign({ x: 0.74, y: 0.5, cell: 9, fps: 18, theme: null }, options);
    this.time = this.o.from == null ? 40 : this.o.from; this.seen = false; this.born = 0;
    var self = this;
    this.watch = new IntersectionObserver(function (e) { self.seen = e[e.length - 1].isIntersecting; tick(); });
    this.watch.observe(canvas);
    this.size = new ResizeObserver(function () { self.fit(); });
    this.size.observe(canvas);
    live.add(this);
  }
  Sky.prototype.fit = function () {
    var box = this.canvas.getBoundingClientRect(); if (!box.width || !box.height) return;
    var dpr = Math.min(2, window.devicePixelRatio || 1), cw = this.o.cell, ch = cw * 2;
    this.dpr = dpr; this.cw = cw; this.ch = ch;
    this.w = Math.ceil(box.width / cw); this.h = Math.ceil(box.height / ch);
    this.canvas.width = Math.round(box.width * dpr); this.canvas.height = Math.round(box.height * dpr);
    var place = Object.assign({}, this.o);
    if (typeof this.o.place === "function") Object.assign(place, this.o.place(box.width, box.height));
    this.draw = SCENES[this.scene](this.w, this.h, ch / cw, place); this.place = place;
    this.out = new Float32Array(this.w * this.h); this.old = new Int16Array(this.w * this.h).fill(-1);
    this.hush(box);
    this.paint(true);
  };
  /* Leave the cells behind text empty so words stay easy to read. */
  Sky.prototype.hush = function (box) {
    this.quiet = null; if (!this.o.quiet) return;
    var mask = this.quiet = new Uint8Array(this.w * this.h), self = this, range = document.createRange();
    this.o.quiet.querySelectorAll("h1,p,li,form,a,button").forEach(function (el) {
      range.selectNodeContents(el);
      Array.from(range.getClientRects()).forEach(function (r) {
        var x0 = Math.floor((r.left - box.left - 8) / self.cw), x1 = Math.ceil((r.right - box.left + 8) / self.cw), y0 = Math.floor((r.top - box.top) / self.ch), y1 = Math.ceil((r.bottom - box.top) / self.ch);
        for (var y = Math.max(0, y0); y < Math.min(self.h, y1); y++) for (var x = Math.max(0, x0); x < Math.min(self.w, x1); x++) mask[y * self.w + x] = 1;
      });
    });
  };
  Sky.prototype.paint = function () {
    if (!this.draw) return;
    var theme = this.o.theme || document.documentElement.dataset.theme || "night", sheet = atlas(theme, this.cw, this.ch, this.dpr);
    var g = this.canvas.getContext("2d"), W = sheet.w, H = sheet.h, out = this.out, old = this.old, w = this.w;
    var wake = PD.motion && this.o.wake ? Math.min(1, 0.04 + Math.pow(Math.min(1, this.born / this.o.wake), 2)) : 1;
    this.place.progress = this.o.progress;
    this.draw(out, this.time, wake);
    for (var i = 0; i < out.length; i++) {
      var l = this.quiet && this.quiet[i] ? 0 : out[i], code = 0;
      if (l > 0.03) {
        var level = Math.min(LEVELS - 1, Math.floor(l * LEVELS)), shape = 1 + Math.min(GLYPHS.length - 2, Math.floor(l * (GLYPHS.length - 1)));
        code = level * GLYPHS.length + shape;
      }
      if (code === old[i]) continue;
      old[i] = code;
      var x = (i % w) * W, y = Math.floor(i / w) * H;
      g.clearRect(x, y, W, H);
      if (code) g.drawImage(sheet.image, (code % GLYPHS.length) * W, Math.floor(code / GLYPHS.length) * H, W, H, x, y, W, H);
    }
  };
  Sky.prototype.reset = function () { if (this.old) this.old.fill(-1); if (this.canvas.width) this.canvas.getContext("2d").clearRect(0, 0, this.canvas.width, this.canvas.height); this.paint(); };
  Sky.prototype.set = function (o) { Object.assign(this.o, o); if (this.draw) this.paint(); };
  Sky.prototype.stop = function () { this.watch.disconnect(); this.size.disconnect(); live.delete(this); };

  function step() {
    timer = 0;
    var now = performance.now(), any = false;
    if (document.hidden || !PD.motion) return;
    live.forEach(function (sky) {
      if (!sky.canvas.isConnected) return sky.stop();
      if (!sky.seen || !sky.draw || sky.o.still) return;
      any = true;
      var gap = now - (sky.last || 0), wait = 1000 / sky.o.fps * (sky.slow || 1);
      if (gap < wait - 4) return;
      sky.last = now; var dt = Math.min(0.1, gap / 1000); sky.time += dt; sky.born += dt;
      sky.paint();
      /* Give time back when a frame is expensive on this computer. */
      var cost = performance.now() - now;
      sky.slow = Math.max(1, Math.min(5, (sky.slow || 1) * 0.9 + (cost / 14) * 0.1 * 1));
    });
    if (any) timer = setTimeout(function () { requestAnimationFrame(step); }, 24);
  }
  function tick() { if (!timer) timer = setTimeout(function () { requestAnimationFrame(step); }, 0); }
  document.addEventListener("visibilitychange", tick);

  PD.sky = function (canvas, scene, options) { var s = new Sky(canvas, scene, options); tick(); return s; };
  PD.skies = {
    wake: function () { live.forEach(function (s) { s.last = 0; }); tick(); },
    repaint: function () { live.forEach(function (s) { s.reset(); }); },
    live: live
  };
  /* The atlas needs the bundled font. Draw again once it is ready. */
  if (document.fonts) document.fonts.load("500 14px 'PD Mono'").then(function () { atlases = {}; live.forEach(function (s) { if (s.draw) s.fit(); }); PD.skies.repaint(); }, function () {});
})();
