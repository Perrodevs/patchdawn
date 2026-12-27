//! Optional fast paths for the lexical index and gallery. Buffers belong
//! to the caller. No paths, I/O, persistent pointers or shared state.
const FALLBACK: usize = usize::MAX;
const WEB: u8 = 0;
const GO: u8 = 1;
const RUST: u8 = 2;

fn word(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_' || c == b'$'
}

fn scan(src: &[u8], lang: u8, out: &mut [[u32; 3]]) -> usize {
    let (mut pos, mut line, mut n) = (0, 1, 0);
    while pos < src.len() {
        let start = pos;
        let start_line = line;
        let c = src[pos];
        pos += 1;
        match c {
            b'\n' => {
                line += 1;
                continue;
            }
            b'\t'..=b'\r' | 28..=32 => continue,
            b'/' if src.get(pos) == Some(&b'/') => {
                while pos < src.len() && src[pos] != b'\n' {
                    pos += 1;
                }
                continue;
            }
            b'/' if src.get(pos) == Some(&b'*') => {
                pos += 1;
                let mut depth = 1;
                while pos < src.len() && depth > 0 {
                    if src[pos..].starts_with(b"*/") {
                        depth -= 1;
                        pos += 2;
                    } else if lang == RUST && src[pos..].starts_with(b"/*") {
                        depth += 1;
                        pos += 2;
                    } else {
                        line += u32::from(src[pos] == b'\n');
                        pos += 1;
                    }
                }
                continue;
            }
            // Return control to the full lexer for regexes and Rust lifetimes.
            b'/' if lang == WEB => return FALLBACK,
            b'\'' if lang == RUST => return FALLBACK,
            b'"' | b'\'' | 96 => loop {
                let Some(&ch) = src.get(pos) else {
                    return FALLBACK;
                };
                pos += 1;
                if ch == c {
                    break;
                }
                line += u32::from(ch == b'\n');
                if ch == b'\\' && !(lang == GO && c == 96) {
                    line += u32::from(src.get(pos) == Some(&b'\n'));
                    pos += 1;
                }
            },
            b':' if matches!(src.get(pos), Some(b':' | b'=')) => pos += 1,
            _ if word(c) => {
                while pos < src.len() && word(src[pos]) {
                    pos += 1;
                }
                if lang == RUST
                    && matches!(&src[start..pos], b"r" | b"br")
                    && matches!(src.get(pos), Some(b'"' | b'#'))
                {
                    return FALLBACK;
                }
            }
            _ => {}
        }
        // Every emitted token consumes at least one byte.
        out[n] = [start as u32, pos as u32, start_line];
        n += 1;
    }
    n
}

/// # Safety
/// Caller owns nonoverlapping buffers valid for len bytes of ASCII input
/// and len aligned writable triples of u32. No pointer survives this call.
#[no_mangle]
pub unsafe extern "C" fn continuum_tokens_v1(
    input: *const u8,
    len: usize,
    lang: u8,
    output: *mut [u32; 3],
) -> usize {
    if input.is_null() || output.is_null() || len > 100_000 || lang > RUST {
        return FALLBACK;
    }
    let src = unsafe { std::slice::from_raw_parts(input, len) };
    let out = unsafe { std::slice::from_raw_parts_mut(output, len) };
    scan(src, lang, out)
}

// Bound the gallery's scratch space to one pair of rows. No global color cache.
fn tone(color: u32, tint: u32, part: u32, gain: f64) -> u64 {
    let channel = |shift: u32| {
        let a = (color >> shift) & 255;
        let b = (tint >> shift) & 255;
        let mixed = (a * (64 - part) + b * part) / 64;
        (f64::from(mixed) * gain) as u8 as u64 & 252
    };
    channel(16) << 16 | channel(8) << 8 | channel(0)
}

/// # Safety
/// pixels holds two adjacent rows of width u32s; output holds width u64s.
/// They must be aligned, non-overlapping and valid throughout this call.
#[no_mangle]
pub unsafe extern "C" fn continuum_cells_v1(
    pixels: *const u32, output: *mut u64, width: usize,
    gain: f64, tint: u32, part: u32, upper: u8,
) -> bool {
    if pixels.is_null() || output.is_null() || width > 65536 || part > 64 {
        return false;
    }
    let rows = std::slice::from_raw_parts(pixels, width * 2);
    let cells = std::slice::from_raw_parts_mut(output, width);
    for (i, cell) in cells.iter_mut().enumerate() {
        let a = tone(rows[i], tint, part, gain);
        let b = tone(rows[i + width], tint, part, gain);
        *cell = (b << 32) | if a == b { 0 } else { (a << 8) | u64::from(upper) };
    }
    true
}

// Paint directly into the gallery's reusable 32-bit pixels. Random samples
// come from Python so that resizing and switching backends preserve the scene.
struct Canvas<'a> {
    pixels: &'a mut [u32],
    w: usize,
    h: usize,
    random: &'a [f64],
}

fn mix(a: u32, b: u32, part: i32) -> u32 {
    if part <= 0 {
        return a;
    }
    if part >= 64 {
        return b;
    }
    let p = part as u32;
    let channel = |s: u32| (((a >> s & 255) * (64 - p) + (b >> s & 255) * p) / 64) << s;
    channel(16) | channel(8) | channel(0)
}

impl Canvas<'_> {
    fn dot(&mut self, x: f64, y: f64, color: u32, part: i32) {
        let (x, y) = (x as isize as usize, y as isize as usize);
        if x < self.w && y < self.h {
            let p = &mut self.pixels[y * self.w + x];
            *p = mix(*p, color, part);
        }
    }

    fn chance(&self, i: usize, seed: usize) -> f64 {
        let mut n = 0u32;
        for v in [i, seed] {
            n = n.wrapping_mul(1103).wrapping_add((v as u32).wrapping_mul(7919))
                .wrapping_add(131) & 0xffffff;
            n ^= n >> 7;
        }
        self.random[n as usize % 4096]
    }

    fn noise(&self, x: f64, y: f64) -> f64 {
        let (ix, iy) = (x.floor(), y.floor());
        let smooth = |d: f64| {
            let v = (d * 256.0).trunc() / 256.0;
            v * v * (3.0 - 2.0 * v)
        };
        let u = smooth(x - ix);
        let row = |b: f64| {
            let a = (ix * 157.0 + b * 2741.0) as i64 as usize % 4096;
            let left = self.random[a];
            left + (self.random[(a + 157) % 4096] - left) * u
        };
        let top = row(iy);
        top + (row(iy + 1.0) - top) * smooth(y - iy)
    }

    fn rect(&mut self, x0: usize, x1: usize, y0: usize, y1: usize, color: u32) {
        let end = x1.min(self.w);
        if x0 < end {
            for y in y0..y1.min(self.h) {
                self.pixels[y * self.w + x0..y * self.w + end].fill(color);
            }
        }
    }

    fn line(&mut self, x: f64, y: f64, x1: f64, y1: f64, color: u32, part: i32) {
        let steps = (x1 - x).abs().max((y1 - y).abs()).round_ties_even().max(1.0);
        if steps > (4 * (self.w + self.h)) as f64 {
            return;
        }
        let (dx, dy) = ((x1 - x) / steps, (y1 - y) / steps);
        for n in 0..=steps as usize {
            self.dot(x + dx * n as f64, y + dy * n as f64, color, part);
        }
    }
}

// All brushes share the same storage contract. No pointers escape the call.
macro_rules! brush {
    ($name:ident, $canvas:ident, $($arg:ident : $ty:ty),+ => $body:block) => {
        /// # Safety
        /// Caller supplies w*h writable u32s and a separate table of 4096
        /// f64 values. Both must be aligned and valid for the entire call.
        #[no_mangle]
        pub unsafe extern "C" fn $name(
            pixels: *mut u32, w: usize, h: usize, random: *const f64,
            $($arg: $ty),+
        ) {
            if pixels.is_null() || random.is_null() || w == 0 || h == 0
                || w > 65536 || h > 65536 || w > 16_777_216 / h {
                return;
            }
            let $canvas = &mut Canvas {
                pixels: unsafe { std::slice::from_raw_parts_mut(pixels, w * h) },
                w,
                h,
                random: unsafe { std::slice::from_raw_parts(random, 4096) },
            };
            $body
        }
    };
}

brush!(continuum_rect_v1, c, x0: usize, x1: usize, y0: usize, y1: usize, color: u32 => {
    c.rect(x0, x1, y0, y1, color);
});

brush!(continuum_line_v1, c, x: f64, y: f64, x1: f64, y1: f64, color: u32, part: i32 => {
    c.line(x, y, x1, y1, color, part);
});

brush!(continuum_ball_v1, c, x: f64, y: f64, r: f64, aspect: f64, color: u32 => {
    let n = (r as i32).clamp(0, 65536);
    for dy in -n..=n {
        let d = f64::from(dy) * aspect;
        let half = ((r * r - d * d).max(0.0).sqrt() - 0.3).round_ties_even();
        let row = y + f64::from(dy);
        if row >= 0.0 {
            c.rect((x - half) as usize, (x + half + 1.0) as usize,
                   row as usize, (row as usize).saturating_add(1), color);
        }
    }
});

brush!(continuum_light_v1, c, x: i32, y: i32, r: f64, color: u32, gain: f64 => {
    let n = (r.ceil() as i32).clamp(0, 65536);
    for b in y.saturating_sub(n).max(0)..=y.saturating_add(n).min(c.h as i32 - 1) {
        for a in x.saturating_sub(n).max(0)..=x.saturating_add(n).min(c.w as i32 - 1) {
            let (dx, dy) = (f64::from(a - x), f64::from(b - y));
            let v = 1.0 - (dx * dx + dy * dy).sqrt() / r;
            if v > 0.0 {
                let p = &mut c.pixels[b as usize * c.w + a as usize];
                *p = mix(*p, color, (v * v * gain) as i32);
            }
        }
    }
});

brush!(continuum_sphere_v1, c, x: f64, y: f64, n: i32, dark: u32, color: u32, angle: f64 => {
    let (sa, ca) = angle.sin_cos();
    let n = n.clamp(1, 65536);
    let radius = f64::from(n);
    for v in -n..=n {
        let v = f64::from(v);
        for u in -n..=n {
            let u = f64::from(u);
            let z = radius * radius - u * u - v * v;
            if z >= 0.0 {
                let light = (u * ca - v * 0.45 + z.sqrt() * sa) / radius;
                c.dot(x + u, y + v, mix(dark, color, (9.0 + 52.0 * light) as i32), 64);
            }
        }
    }
});

brush!(continuum_dust_v1, c, count: usize, t: f64, ice: u32 => {
    for i in 0..count {
        let z = 1 + (i % 3) as i32;
        let x = (c.chance(i, 4) * c.w as f64 + t * f64::from(z) * 0.6).rem_euclid(c.w as f64);
        c.dot(x, c.chance(i, 9) * c.h as f64, ice, 5 + z * 4);
    }
});

brush!(continuum_weather_v1, c, count: usize, t: f64, wind: f64, snow: bool, color: u32 => {
    for i in 0..count {
        let z = (1 + i % 3) as f64;
        let x = (c.chance(i, 22) * c.w as f64 + z * (wind * 3.0 - t * 1.2)).rem_euclid(c.w as f64);
        let y = (c.chance(i, 36) * c.h as f64 + t * z * 7.0).rem_euclid(c.h as f64);
        if snow {
            c.dot(x, y, color, 40);
        } else {
            c.line(x, y, x - 0.4, y + z, color, 14);
        }
    }
});

brush!(continuum_ring_v1, c, x: f64, y: f64, r: f64, count: usize, t: f64, color: u32 => {
    for i in 0..count {
        let (s, a) = (i as f64 * 2.4 + t).sin_cos();
        let d = r * (1.1 + c.chance(i, 3));
        c.dot(x + d * a, y + d * (0.23 * s + 0.17 * a), color, (30.0 + 30.0 * s) as i32);
    }
});

brush!(continuum_land_v1, c, t: f64, far: u32, mid: u32, near: u32 => {
    for (i, color) in [far, mid, near].into_iter().enumerate() {
        for x in 0..c.w {
            let z = c.noise(x as f64 * 0.05 + t * (i + 1) as f64 * 0.08, (i * 18) as f64);
            let start = c.h as f64 * (0.46 + i as f64 * 0.13 + z * 0.21);
            c.rect(x, x + 1, start as usize, c.h, color);
        }
    }
});

brush!(continuum_earth_v1, c, t: f64, sea: u32, ice: u32, cloud: u32 => {
    let h = c.h as f64;
    for x in 0..c.w {
        let d = x as f64 / c.w as f64 - 0.5;
        let top = (h * 0.83 + h * 0.45 * (d * d)).round_ties_even() as usize;
        if top < c.h {
            c.pixels[top * c.w + x] = ice;
        }
        for y in top + 1..c.h {
            let k = c.noise(x as f64 * 0.08 + t * 0.14, y as f64 * 0.22);
            c.pixels[y * c.w + x] = if k > 0.56 { mix(sea, cloud, 36) } else { sea };
        }
    }
});

brush!(continuum_storm_v1, c, x: f64, y: f64, r: f64, t: f64, fire: u32, low: u32, high: u32 => {
    for j in 0..32 {
        let a = f64::from(j) * 2.4 + t * 0.04;
        let strength = 0.6 + 0.4 * (f64::from(j) + t).sin();
        for i in 0..30 {
            let b = f64::from(i) / 30.0 * std::f64::consts::PI;
            let d = r * (1.0 + 0.55 * b.sin() * strength);
            let (sa, ca) = (a + b * 0.13).sin_cos();
            c.dot(x + d * ca, y + d * sa, fire, 37);
        }
    }
    let n = (r.round_ties_even() as i32).clamp(0, 65536);
    for v in -n..=n {
        let v = f64::from(v);
        for u in -n..=n {
            let u = f64::from(u);
            if u * u + v * v <= f64::from(n) * f64::from(n) {
                let k = c.noise(u * 0.26 + t * 0.4, v * 0.35);
                let part = (6.0 + 50.0 * k + 8.0 * (t + u * 0.21).sin()) as i32;
                c.dot(x + u, y + v, mix(low, high, part), 64);
            }
        }
    }
});

/// # Safety
/// Pixels holds 2*w*rows u32s, output and previous each hold w*rows u64s.
/// If present, cover holds rows u32s counting opaque columns per row.
/// All buffers are separate, aligned and live until this call returns.
#[no_mangle]
pub unsafe extern "C" fn continuum_frame_v1(
    pixels: *const u32, output: *mut u64, previous: *mut u64, reset: bool,
    w: usize, rows: usize, cover: *const u32,
    gain: f64, tint: u32, part: u32, upper: u8,
) -> bool {
    if pixels.is_null() || output.is_null() || previous.is_null() || w == 0 || w > 65536 || rows == 0
        || rows > 8_388_608 / w || part > 64 {
        return false;
    }
    let src = unsafe { std::slice::from_raw_parts(pixels, 2 * w * rows) };
    let dst = unsafe { std::slice::from_raw_parts_mut(output, w * rows) };
    let old = unsafe { std::slice::from_raw_parts_mut(previous, w * rows) };
    if reset {
        // Invalidate hidden cells too. A raw RGB pair can never equal MAX.
        old.fill(u64::MAX);
    }
    let prefixes = if cover.is_null() {
        &[][..]
    } else {
        unsafe { std::slice::from_raw_parts(cover, rows) }
    };
    for row in 0..rows {
        let skip = prefixes.get(row).copied().unwrap_or(0) as usize;
        for x in skip..w {
            let i = 2 * row * w + x;
            let raw = u64::from(src[i]) | (u64::from(src[i + w]) << 32);
            if old[row * w + x] == raw {
                continue;
            }
            old[row * w + x] = raw;
            let a = tone(src[i], tint, part, gain);
            let b = tone(src[i + w], tint, part, gain);
            dst[row * w + x] = (b << 32) | if a == b { 0 } else { (a << 8) | u64::from(upper) };
        }
    }
    true
}

// The Braille overlay is shared with ASCII mode in Python. These three
// brushes paint only the RGB dots, leaving the sparse glyphs to that layer.
brush!(continuum_orbit_v1, c, x: f64, y: f64, radius: f64, count: usize, t: f64,
       tilt: f64, roll: f64, color: u32 => {
    let (s, a) = roll.sin_cos();
    let (st, ct) = tilt.sin_cos();
    for i in 0..count {
        if i % 11 == 0 {
            continue;
        }
        let angle = std::f64::consts::TAU * i as f64 / count as f64 + t;
        let (sa, ca) = angle.sin_cos();
        let depth = sa * st;
        let r = radius / (1.1 - depth * 0.27);
        let (u, v) = (r * ca, r * sa * ct);
        c.dot(x + u * a - v * s, y + u * s + v * a, color, (31.0 + 22.0 * depth) as i32);
    }
});

brush!(continuum_tunnel_v1, c, x: f64, y: f64, r: f64, z: f64, t: f64, color: u32 => {
    for j in 0..64 {
        if j % 4 != 0 {
            let angle = std::f64::consts::TAU * f64::from(j) / 64.0 + z * 2.1 + t * 0.24;
            let (s, a) = angle.sin_cos();
            c.dot(x + r * a, y + r * s * 0.75, color, 43);
        }
    }
});

brush!(continuum_nova_v1, c, x: f64, y: f64, r: f64, count: usize, blast: f64,
       part: i32, ice: u32, fire: u32 => {
    for i in 0..count {
        let a = i as f64 * 2.39996;
        let n = (i as u32).wrapping_mul(7919).wrapping_add(131) & 0xffffff;
        let random = c.random[((n ^ (n >> 7)) % 4096) as usize];
        let d = r * (1.0 + 0.17 * (a * 7.0).sin()) * (blast * (1.0 + random * 1.9) + 0.08);
        c.dot(x + a.cos() * d, y + a.sin() * d * 0.81, if i % 3 == 0 { fire } else { ice }, part);
    }
});
