# Continuum Singularity Engine

## Architecture audit and implementation order

The starting point was private commit 88393a7 (2.2.1). The macOS CLI is a Python standard-library zipapp. install.py explicitly selects modules and package_macos.py builds an allowlisted source ZIP. There is no GUI toolkit or dependency on a network renderer. The original Terminal class handles the folder and mode pickers, branding and simple readline interface. console_view owns the alternate screen, scroll margins, cbreak editing, bracketed paste, slash completion, paging, chat picker and the Esc watcher. The session in continuum.py dispatches commands and owns approval and proposal lifecycles. The watcher runs only around blocking work. Competing cursor saves, writes during replies and stale geometry during a resize are the main risks.

Providers return bounded, structured JSON. Ollama disables streaming explicitly. No token stream is present in this version. Protect the actual response writer and leave transports intact. Hook waits where inference, subprocesses and browser checks actually run. Keep permission prompts and output on the main thread. Preserve user drafts and isolate animation rows from the transcript. Avoid an independent permanent drawing thread.

Storage already checks ownership of its private directory. Local model selection, workspace favorite, SQLite chat and decision history, provider credentials from the environment, project exclusions and expiring grants have distinct lifetimes. Keep these stores. Settings may invoke the existing handlers and restrict attempts. They cannot grant permissions, import secrets, silently switch to cloud or restore direct mode. Independent agents, review, plugins, MCP, backups and task recovery retain their existing contracts.

Baseline on this Apple Silicon Mac using Python 3.15.2 passed 372 tests in 10.425 seconds and the isolated installer checks. The old 12-row infinity took 1.30 ms median for each of 18 cold poses, about 1,301 bytes per pose, then stopped. Compare this with both full and incremental draws of the larger continuous scene. Model timing is separate.

1. Audit the repository and baseline.
2. Implement a bounded procedural scene, palette selection, adaptive clock and differential writer.
3. Integrate responsive branding, model metadata and the existing editor.
4. Attach real activity scopes and the transition to compact chat.
5. Add versioned, typed preferences and an inline settings editor.
6. Register commands in the existing dispatcher and completer.
7. Exercise fallback paths, resizing, cancellation and runtime costs.
8. Review terminal captures, run regressions and document limitations.

The art is inspired by a quasar, with an approximate lens and stylized orbital motion. [Shemmer et al. 2004, Table 2](https://arxiv.org/pdf/astro-ph/0406559) report a log mass estimate of 10.82 in solar units and a fitted H-beta width of 10,527 km/s for TON 618. The display rounds these numbers. The mass depends on the estimator. The rendering makes no scientific predictions.

## Rendering contract in 2.2.2

The message editor owns all screen geometry. On the welcome screen, `sky_ui.header` chooses a responsive wordmark and reserves up to eight rows. The shadow, rings, star field and nebula share a single rectangle between that band and the existing editor. A slash menu reduces the rectangle before it draws. The last terminal column stays free to avoid accidental wrapping. The scene is capped at 240 by 86 cells. Smaller windows drop the information panel, then the wordmark, then the art. Starting below 24 columns or nine rows selects line input.

`singularity.Engine` accepts options and a monotonic clock. It builds a scene once per rectangle and compares two reusable light buffers. Contiguous changes share a cursor move. Palette changes invalidate lit cells. Geography and random seeds stay stable while the phase advances. Delays slow the animation instead of queuing frames. The automatic rate is bounded by the user's cap, the measured compute time and an output byte budget. SSH and low power use a ceiling of six frames per second. The editor polls input between updates. No frame timer runs in the background.

`ton618.Ton618` samples an inclined plane, upper and lower images of the disk and a masked shadow. Polar phases move at different speeds by radius. The projected dust pool is capped at 180. Stars use separate intensity bins. Colors and character mapping are independent of the sample geometry. To add a theme, register a factory in `singularity.THEMES` and package its module in `install.MODULES`. Its constructor takes width, height and options. Its `sample(buffer, phase, power, active)` fills an existing row-major array with ramp indices 0–25 and star indices 26–33. No scene may read input, print, run tools or start a thread. The original infinity retains its existing Braille renderer as a legacy option.

## From the first request to a reply

Sending ordinary text scales down the scene in four steps before dispatch. Queued input or a resize interrupts the transition. Reduced motion, low power and disabling chat animation skip it. Commands switch layouts directly. In a chat with enough space, the top three rows are outside the transcript scroll region. Only a 24 by 3 cell area can animate there. Settings has its own rectangle and preview. Closing settings after a chat shows a redacted last-result excerpt and the history command. It cannot restore the terminal's exact scroll position.

| State | Source and behavior |
|---|---|
| IDLE | Waiting for input, default slow disk. |
| THINKING | Provider request in progress. Warm colors and gradual acceleration. |
| EXECUTING | Test suite, local browser, MCP call or parallel edit wait. Blue pulses with the tool name. |
| WAITING FOR APPROVAL | A real approval question. The question remains in the transcript. |
| STREAMING | The output writer holds the display lock. Scene updates pause during the write. Current providers return one complete result, so this is not a token counter. |
| SUCCESS | A received reply, applied change or passing verification starts a short pulse. |
| ERROR | A failed check or caught command error triggers red light. The actual error remains readable. |
| CANCELLED | An interrupt slows the compact scene. All three transient states return to idle. |

The existing worker watcher handles Esc and preserves drafts. It joins on exit. Terminal cleanup restores termios, bracketed paste, scroll margins, cursor visibility and the previous screen on normal exit or a handled interrupt. Abrupt process or terminal termination cannot guarantee cleanup.

## Storage and compatibility

The private storage folder defaults to `~/.local/share/continuum-code`. The picker reads `settings.json` before the project is known. The session overlays `settings-<project digest>.json`. Both use a versioned document with `version` and `values` fields. Version 1 `animations` becomes `motion` in memory. The next edit writes version 2. Validation rejects unknown keys, unlisted values, type mismatches and oversized files. Unsupported versions and links remain untouched. Invalid documents are moved aside with a corrupt suffix. Writes use the store lock, a private temporary file with mode 0600, fsync and same-filesystem replacement. Normal changes merge with the latest file. Reset and import reject stale replacements. The export contains preferences only. Existing SQLite chats and permissions use their original stores.

- Terminal.app was inspected on Apple Silicon at 165×49, 126×40 and 80×24. The first size matches the reference layout most closely. The scene keeps the dark central shadow, inclined foreground band, violet edges, gold arcs and bottom input. Compared with the reference, character spacing is more visible and the lower image is dimmer. Terminal.app's 256 colors quantize the glow. Real model, provider and context estimates replace the reference's example text.
- TrueColor is selected from COLORTERM, known terminal identifiers, direct color and Kitty or Ghostty TERM values. The tests supply iTerm2, VS Code, Kitty, Ghostty, Windows Terminal and generic TERM signals. Their applications were not individually tested. Windows Terminal detection applies to compatible POSIX hosts. This build still uses termios, fcntl and macOS-specific integration. Native Windows and Linux distribution are outside its tested platform.
- Explicit color choices include TrueColor, 256, 16 and mono. ASCII affects art and borders. User text and chat output keep their original characters. NO_COLOR, TERM=dumb and CONTINUUM_SIMPLE use line input. Non-TTY input or output produces the existing plain interactive-only diagnostic. CONTINUUM_REDUCE_MOTION freezes the visual effects. SSH timing was checked by environment variables, without a remote session.

## Measurement on the development Mac

`benchmark_singularity.py` uses 100 incremental calls per scene rectangle at fixed time steps. These times cover the light field and ANSI string construction. They exclude terminal display time and inference.

| Scene cells | Color | Initial ms | Median ms | p95 ms | Initial bytes | Mean delta bytes |
|---|---|---:|---:|---:|---:|---:|
| 79×12 | 256 | 1.57 | 0.08 | 0.08 | 3,964 | 375 |
| 125×53 | 256 | 8.97 | 0.36 | 0.38 | 19,572 | 1,505 |
| 164×36 | 256 | 8.04 | 0.50 | 0.52 | 24,401 | 2,491 |
| 164×36 | 24-bit | 7.99 | 0.50 | 0.52 | 43,321 | 3,515 |
| 219×55 | 256 low power | 15.97 | 0.72 | 0.74 | 43,776 | 3,604 |
| 24×3 | 256 | 0.13 | 0.01 | 0.01 | 344 | 27 |

The optional PTY trial counts emitted updates for about 2.5 seconds with a 20 FPS ceiling and measures one draft echo per size. Physical screen refresh, battery drain and network latency were not measured. The previous infinity stops moving after the intro, so its idle cost is lower.

| Terminal | Updates/s | Output KiB/s | Draft echo ms |
|---|---:|---:|---:|
| 80×24 | 17.3 | 7.6 | 0.64 |
| 126×66 | 17.2 | 29.1 | 0.66 |
| 165×49 | 17.6 | 48.7 | 0.53 |
| 220×68 low power | 4.3 | 52.1 | 1.95 |

Use `/status` for the current cap, frame count, bytes and mean render cost. Results vary by emulator, window and hardware. Local screenshots, transcript logs, backup data and hardware-specific test directories stay outside the installer.
