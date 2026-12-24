// The same character field fills the guide and the README cover.
// Each cell samples a lit sphere and the near/far halves of an inclined ring.
(() => {
  const canvas = document.querySelector('.hero canvas');
  const ctx = canvas.getContext('2d');
  const ramps = [
    ['#371964', '#52279a', '#703bc2', '#9150e3', '#b674ff', '#c391ff', '#d9adff', '#f6dbff'],
    ['#192968', '#2b418d', '#3661cb', '#4689ee', '#6abaff', '#8bdfff', '#aaf3ff', '#dcfeff'],
    ['#1e1c44', '#372b71', '#5f51ad', '#8676e9', '#a899ff', '#c5baff', '#e6deff', '#ffffff'],
  ];
  const glyphs = ' .,:-=+*x%#@';
  const random = (i, j) => {
    const n = Math.sin(i * 112.5 + j * 65.7) * 43758.5453;
    return n - Math.floor(n);
  };

  function paint(w, h) {
    const small = w <= 720;
    const scale = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    ctx.scale(scale, scale);
    const r = Math.min(small ? Math.min(w * .225, 132) : w * .12, h * .33);
    const cx = w * (small ? .5 : .726);
    const cy = small ? h - Math.min(w * .30, 172.5) - 14 : h * .50;
    const cell = Math.max(3, r / 30);
    const sky = ctx.createRadialGradient(cx, cy, r * .5, cx, cy, r * 2.35);
    sky.addColorStop(0, 'rgba(96,61,176,.21)');
    sky.addColorStop(1, 'rgba(65,48,145,0)');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, h);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    // A fixed seed keeps stars in place when the reading pane changes width.
    for (let i = 1; i < w * h / 560; i++) {
      const x = random(i, 1) * w, y = random(i, 2) * h;
      const size = random(i, 3);
      const dim = small ? y < h / 2 : x < w * .45;
      ctx.globalAlpha = (.2 + random(i, 4) * .7) * (dim ? .36 : 1);
      ctx.fillStyle = ['#9587dc', '#c9b9fc', '#879fee', '#e6ddff'][i % 4];
      ctx.font = (size > .96 ? 12 : 8) + 'px monospace';
      ctx.fillText(size > .99 ? '✦' : size > .955 ? '+' : size > .83 ? '·' : '.', x, y);
    }
    ctx.globalAlpha = 1;
    ctx.font = 'bold ' + (cell * 1.67) + 'px monospace';
    const tilt = -.38;
    const cos = Math.cos(tilt), sin = Math.sin(tilt);
    for (let row = -40; row <= 40; row++) {
      for (let col = -88; col <= 88; col++) {
        const dx = col * cell, dy = row * cell * 1.37;
        const x = (dx * cos + dy * sin) / r;
        const y = (dy * cos - dx * sin) / r;
        const d = x*x + y*y;
        const radius = Math.hypot(x, y / .248);
        const noise = random(col + 91, row + 41);
        let light, hue;
        if (radius > 1.21 && radius < 2.13 && (y >= 0 || d > 1)) {
          const gap = (radius > 1.71 && radius < 1.8) || (radius > 2 && radius < 2.06);
          if (gap && d > 1) continue;
          light = .76 + .15 * Math.sin(radius * 80) + .26 * (noise - .4);
          if (gap || radius < 1.33) light *= .12;
          if (x > 0 && y < 0 && x < 1.44) light *= .58;
          hue = radius > 1.93 ? 1 : radius > 1.44 ? 0 : 2;
        } else if (d <= 1) {
          const z = Math.sqrt(1 - d);
          const lat = y - z * .25 + .014 * Math.sin(x * 9 + y * 22);
          const bands = .068 * Math.sin(lat * 74) + .077 * Math.cos(lat * 31);
          const rim = Math.pow(1 - z, 3);
          light = .34 + .36 * z - .34 * x - .22 * y + bands + .24 * (noise - .5);
          light = Math.max(.15, light) + rim * .64;
          if (lat > .01 && lat < .29) light *= .43;
          hue = lat < -.2 ? 0 : lat < .09 ? 2 : 1;
        } else continue;
        const value = Math.min(.999, Math.max(.04, light));
        ctx.fillStyle = ramps[hue][Math.floor(value * 7.99)];
        ctx.fillText(glyphs[Math.floor(Math.min(11, value * 9 + noise * 2 + 1))], cx + dx, cy + dy);
      }
    }
  }

  new ResizeObserver(([entry]) => {
    const {width, height} = entry.contentRect;
    if (width && height) paint(width, height);
  }).observe(canvas);
})();
