//! Optional ASCII fast path for the workspace's lexical index.
//! Input is an already filtered source buffer. No paths, I/O or shared state.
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
