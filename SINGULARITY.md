# PatchDawn Singularity Engine

## Architecture audit and implementation order

The starting point was private commit 88393a7 (2.2.1). The macOS CLI is a Python standard-library zipapp. install.py explicitly selects modules and package_macos.py builds an allowlisted source ZIP. There is no GUI toolkit or dependency on a network renderer. In the original design Terminal handles the folder and mode pickers, branding and simple readline interface. console_view originally owned the alternate screen, scroll margins, cbreak editing, bracketed paste, slash completion, paging, chat picker and the Esc watcher. The session in continuum.py dispatches commands and owns approval and proposal lifecycles. The watcher runs only around blocking work. Competing cursor saves, writes during replies and stale geometry during a resize are the main risks.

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

## Lifecycle and isolation in 2.2.3

The baseline at 2f8d3c0 passed 395 tests on the development Mac. The picker previously shared a scene with the welcome. The renderer left the last column unused, capped the viewport at 240 by 86 cells and switched to a 24 by 3 indicator for conversation. Text and pager output scrolled independently of the sky. The earlier recording showed both unused side bands and a scroll path into shell output.

1. **Boot** checks the streams, environment and initial size. The full TUI enters the alternate screen once with DEC mode 1049. Line input remains available below 24 columns or nine rows, with a dumb terminal or when requested. Redirected use prints a plain interactive-only diagnostic.
2. **Project selection** shows the PatchDawn banner, Finder, current folder and saved folder when applicable. The engine is lazy. A project must open successfully before mode selection. File identity, preferences and session resources are initialized as soon as their dependencies are available.
3. **Mode selection** shows Isolated, Local and Plan. A saved Isolated or Plan startup choice can skip this prompt. Local still requires explicit authorization. Neither selector samples the sky.
4. **Session initialization** finishes the session setup. A new chat enters **Welcome**. A restored chat can go directly to **Active Session**, with prior requests and replies from its saved history. A fresh session resets the visible transcript and can show the full sky again.
5. **Shutdown** stops the worker watcher, closes the integration, restores terminal flags and the primary buffer, then prints the resume information and usage where available. Ctrl+C interrupts work, Esc cancels a running call, Ctrl+D on an empty draft and `/exit` end the session. SIGTERM unwinds the same cleanup path. The handler and the application's mouse and paste modes are released in finally blocks.

The renderer uses absolute coordinates with auto-wrap suspended only while emitting a bounded frame. A geometry change clears the current alternate viewport once. The renderer never sends the scrollback purge sequence. Shell output lives in the primary buffer. A terminal can retain its own logs, implement other scrollback gestures, ignore control sequences or draw a border outside the addressable cells. A forced kill or terminal loss can prevent cleanup.

## Composition and navigation

`console_view.Composer` owns the grid and the lower five rows. On the welcome screen, `sky_ui.header` reserves a responsive band. The scene uses all columns. Where available the terminal's pixel and grid sizes give the cell aspect ratio. The fallback is 2.04. Very small windows simplify the header, drop the scene or ask for more room.

`transcript.SessionOutput` routes ordinary chat output through a bounded viewport. At most 4,000 records, one million text characters and 12,000 wrapped display rows are retained in memory. Reopening a chat repopulates identified requests and replies. Use `/history` for older entries or untyped records. Command output has no separate permanent transcript. The SQLite format, project decision store, permissions and existing history are unchanged.

Page keys and SGR wheel events move through the local viewport. Older X10 reports are consumed too. Ctrl+Home and Ctrl+End jump to its bounds. The composer clips the grid for command suggestions and approval questions. A long prompt can be reviewed in the transcript. A full-screen modal suspends chat painting and invalidates the old frame on return. In wide windows the default chat wraps at about 62% of the columns. Focus Mode returns the width to text.

The fixed sky, orbital light, opaque text spans and reserved interface rows resolve before emission. Each occupied prefix includes indentation, wide characters and a small gutter. The two light buffers carry a reserved value for foreground cells. Changes to text repaint its span. Shrinking or removing it reveals the current sky. Adjacent changes share cursor moves. An output lock serializes model output and animation. The implementation uses Unicode width and combining marks. Emoji sequences, ambiguous widths and fonts can still differ across terminals.

Direct worlds compare the final glyph and ANSI colors through a bounded cache. Colors that converge on the same terminal palette entry need no repaint. The full-precision buffers remain available to each world. Prompts, approvals and tool monitoring wait for keyboard input up to the next frame deadline. Streaming suspends the sky.

Adaptive pacing smooths render cost and terminal write time over successive updates. An initial paint or invalidation resets the estimate. On local terminals, output size alone can slow a burst to 15 FPS when the configured limit is higher. Expensive rendering and slow writes can reduce the rate further. SSH and low-power mode retain a six FPS cap and a stricter byte budget.

## Scene and controls

`singularity.Engine` accepts options and a monotonic clock. It rebuilds the field on geometry or presentation changes. The first input starts an eased transition without delaying dispatch. TON 618 moves toward the right and keeps 70% of its radius by default. Projected disk samples are derived from the original orbital field and cached after movement. A separate sky and slowly drifting dust stay in place. The simulation clock survives state changes. Motion reduction, low power and SSH skip the transition.

`ton618.Ton618` computes an inclined plane, lensed arcs and a shadow. Radius controls orbital speed. The dust pool is capped at 180. To add a scene, register its factory in `singularity.THEMES` and package its module in `install.MODULES`. The constructor takes width, height, options, inset and aspect. Its `sample(buffer, phase, power, active, *, progress, options, jets)` fills an existing row-major array with ramp indices 0–25 and star indices 26–33. Scenes never handle input, print, spawn tools or start threads. Original still uses the lavender infinity renderer.

Open `/settings Appearance` to enable Persistent Universe, Persistent Singularity, Background Stars, Nebula Effects, Reactive Colors and Relativistic Jets independently where applicable. Welcome Intensity starts at 100%. Conversation Intensity starts at 30% with perceptual color mapping. Conversation Scale, Particle Density, Animation Speed and Transition Duration control geometry, motion and timing. Adaptive FPS limits expensive or high-bandwidth frames. Low power and SSH cap output at six updates per second. Focus Mode removes the sky during chat. Disabling motion leaves the activity text available. The preview uses the same renderer and never fabricates work.

## Worlds

`singularity.THEMES` maps a name to a scene factory. A world chooses one of two outputs. TON 618 fills the buffer with ramp indices and shares nine palette points. A world with `direct = True` packs a glyph, an ink and a paper color into each integer with `cell_color.pack`. `Engine` supplies the same buffers, clipping, text rows, clock, adaptive rate and lifecycle to both. `cell_color.encode` replaces only the final diff for direct worlds.

A direct world also implements `bind(react, mode)` and `advance(dt, still)`. Keep moving state on `react.memory`, which outlives the scene, so a resize or a changed option never restarts the motion. To add a world, register it in `THEMES`, list its module in `install.MODULES`, add a row to `settings.SUBPAGES` under `PATCHDAWN WORLDS`, a card in `sky_ui.CARDS` and typed values in `preferences.VALUES`.

### Gallery worlds

`worlds/gallery` holds 16 worlds that share `canvas.Scene`. A cell shows two square pixels with a half block. `build` paints the still parts once per geometry and `paint` adds the moving parts to a copy. Motion is a function of the engine clock, so a resize never restarts it. The galaxy simulation is the exception. It keeps its stars on `react.gallery`, together with the smoothed activity and the stars lit by each success.

| Group | Worlds |
|---|---|
| Space | Incursion, Saturn, Pulsar, Galaxy Collision, Pillars of Creation |
| Nature | Aurora, Deep Ocean, Firefly Forest |
| Places | Neon City, Retro Sunset, Japanese Garden, Night Train |
| Originals | Code Rain, Living Network, Floating Islands, Pixel Aquarium |

Scene Time and Scene Season under Appearance set the light in Deep Ocean, Japanese Garden and Floating Islands, and the season in the garden. Both follow the computer clock by default. Particle Density, Background Stars and Nebula Effects apply where a world has them. With 256 colors, two close colors alternate to keep dark hues. The art is stylized. Coastlines are simplified and the galaxies use approximate gravity.

To add one, write a `Scene`, list it in `catalog._ENTRIES` and add its module to `install.MODULES`. Menu, card, command and saved format follow from the catalog. `tests/unit/test_gallery.py` runs every entry at several sizes, states and color modes, and rejects quick flashes of light.

### Winter Wonderland

`winter.WinterWonderland` paints the landscape once per geometry. Each cell stores a material, a shade and a distance instead of a color. `winter_light.daylight` interpolates twelve key hours of sky, ambient, direct and lamp light. A new light level recolors the material table without repainting the scene. Clouds scroll through a tileable noise field, the lake mirrors the finished sky and shore, and smoke starts at the chimney opening. Snow has three depths with up to 640 independent flakes. Near scenery hides the far layers. All of it uses characters and ANSI colors.

| Setting | Values |
|---|---|
| Time Mode | `real` reads the local clock. `accelerated` runs a full day in Cycle Duration, 1 to 60 minutes. `fixed` holds Fixed Time. |
| Weather | Clear Sky, Light Snow, Moderate Snow, Heavy Snow, Cloudy or Blizzard. Dynamic Weather drifts between them. No network data. |
| Snow Density, Snow Speed, Wind Intensity, Cloud Density | Multipliers for the current weather. |
| Chimney Smoke, Christmas Lights, Lake Reflections, Shooting Stars | Independent switches. |
| Enable Animation, Reactive Effects, Ambient Intensity, Conversation Intensity, Adaptive FPS | Shared with TON 618. |

THINKING brightens the windows and feeds the fire. EXECUTING adds smoke and quickens the garlands. WAITING FOR APPROVAL pulses an amber lamp at the door. SUCCESS launches a shooting star at night or a warm flash by day. ERROR makes the lights flicker briefly. CANCELLED eases back to idle. STREAMING pauses the scene. Persistent Universe and Focus Mode also apply. Palette, Nebula, Jets, Particle Density and Conversation Scale belong to TON 618 and have no effect here.

Measured on this Apple Silicon Mac in truecolor with synthetic 20 FPS clocks, excluding terminal drawing:

| Grid and case | Mean | p95 | First frame | Output |
|---|---|---|---|---|
| 165x44 TON 618 | 0.60 ms | 0.62 ms | 10 ms | 69 KB/s |
| 165x44 Light Snow | 0.54 ms | 1.30 ms | 36 ms | 76 KB/s |
| 165x44 Blizzard | 0.96 ms | 1.66 ms | 35 ms | 255 KB/s |
| 165x44 one-minute day | 2.91 ms | 4.83 ms | 35 ms | 565 KB/s |
| 262x64 Light Snow | 1.16 ms | 2.74 ms | 76 ms | 168 KB/s |

Known limits: the cabin needs about 34 columns and a region tall enough for its walls, so very small windows show only the valley. 256 colors lose part of the night blue. With 16 colors, monochrome or ASCII the scene falls back to character density and silhouettes are coarser. Fonts that leave gaps around block characters show faint seams.

### WR 124 — Stellar Genesis

`wr124.StellarGenesis` is an artistic scene inspired by the star WR 124 and its nebula M1-67. `stellar_field.textures` builds three tileable 256x256 noise fields per seed: billowing cloud, ridged filaments and fine grain. Each cell is integrated front to back through one to four curved sheets of gas. Domain warping bends them, dust absorbs light and polar ridges form the filaments. The result is stored as an ink tone, a paper tone, a glyph and an arrival time. Small Oklab tables turn tones into color, so a change of state recolors the frame without computing the gas again.

The refresh visits cells in a shuffled order inside a time budget, so the nebula evolves without a visible edge or flicker. When the camera moves by a whole cell, `_follow` carries the developed gas along with the star and the refresh restores the detail. Moving state lives on `react.stellar` and survives a resize or a changed option.

| State | Response |
|---|---|
| IDLE | Magenta, violet and gold with slow flow. |
| THINKING | Gold and white, brighter core, soft waves. |
| EXECUTING | Electric blue, more wind, up to three waves at once. Bursts of tool calls are grouped. |
| WAITING FOR APPROVAL | Amber with slow waves. |
| STREAMING | The writer holds the display, so the scene pauses. It returns dimmer and calmer after a reply. |
| SUCCESS / ERROR | Short golden bloom or red disturbance. |
| CANCELLED | Slows down gradually. |

Waves add light to existing gas. Their arrival time depends on density, which bends the front around filaments. Quality Preset sets the number of sheets, sampled detail and wind grains. Minimal uses plain ASCII. The three Manual rows apply only to the Manual camera. The card marks distance and mass as estimates because published values differ.

| Case, 20 FPS, TrueColor | Median | p95 | First frame | Output |
|---|---:|---:|---:|---:|
| 165x44 Minimal | 1.02 ms | 1.06 ms | 18 ms | 41 KB/s |
| 165x44 Balanced | 1.40 ms | 1.47 ms | 28 ms | 78 KB/s |
| 165x44 Cinematic | 1.78 ms | 1.98 ms | 34 ms | 117 KB/s |
| 165x44 Ultra | 2.32 ms | 2.44 ms | 45 ms | 166 KB/s |
| 165x44 Cinematic, THINKING | 2.11 ms | 4.88 ms | 34 ms | 333 KB/s |
| 165x44 Cinematic, EXECUTING | 2.57 ms | 5.35 ms | 35 ms | 507 KB/s |
| 262x64 Cinematic | 3.94 ms | 4.34 ms | 80 ms | 216 KB/s |
| 80x24 Cinematic | 0.47 ms | 0.52 ms | 10 ms | 24 KB/s |

In a 165x49 pseudo-terminal conversation, six-second samples of the whole process gave 11.7% of one core and 110 KB/s, against 4.5% and 68 KB/s for TON 618. Resident memory was 155 MB against 148 MB. Six typed characters appeared after 5 to 7 ms on the welcome screen.

Known limits: Braille points depend on the terminal font. If they look uneven, choose blocks, text or ascii in Character Mode. 256 colors turn the soft gas gray and 16 colors keep only ink. Waves are subtle in small windows.

## Real activity

| State | Source and behavior |
|---|---|
| IDLE | Waiting for input. Default solar welcome and slow violet disk during chat. |
| THINKING | Provider request in progress. Warm colors and gradual acceleration. |
| EXECUTING | Test suite, local browser, MCP call or parallel edit wait. Blue pulses and optional jets with the tool name. |
| WAITING FOR APPROVAL | A real approval question. The question remains in the transcript. |
| STREAMING | The output writer holds the display lock. Scene updates pause during the write. Current providers return one complete result, so this is not a token counter. |
| SUCCESS | A received reply, applied change or passing verification starts a short pulse. |
| ERROR | A failed check or caught command error triggers red light. The actual error remains readable. |
| CANCELLED | An interrupt slows the disk. All three transient states return to idle. |

The Esc watcher preserves drafts and joins after each blocking call. Colors, speed and brightness converge toward new targets. Short calls can finish before a transition reaches its full color. There is no permanent frame thread.

## Storage and compatibility

The private storage folder defaults to `~/.local/share/continuum-code`. The full TUI reads `settings.json` before the project is known. The session overlays `settings-<project digest>.json`. Both use a versioned document with `version` and `values` fields. Version 1 `animations` becomes `motion` in memory. The next edit writes version 2 for appearance-only preferences or version 3 when the document includes model budget controls. Validation rejects unknown keys, unlisted values, type mismatches and oversized files. Unsupported versions and links remain untouched. Invalid documents are moved aside with a corrupt suffix. Writes use the store lock, a private temporary file with mode 0600, fsync and same-filesystem replacement. Normal changes merge with the latest file. Reset and import reject stale replacements. The export contains preferences only. Existing SQLite chats and permissions use their original stores.

- Terminal.app was inspected on Apple Silicon at 156×48, 104×31, 252×66 and 80×24. The first size matches the reference layout most closely. The scene keeps the dark central shadow, inclined foreground band, violet edges, gold arcs and bottom input. Compared with the reference, character spacing is more visible and the lower image is dimmer. Palette quantization can change the glow. Real model, provider and context estimates replace the reference's example text.
- TrueColor is selected from COLORTERM, known terminal identifiers, direct color and Kitty or Ghostty TERM values. The tests supply iTerm2, VS Code, Kitty, Ghostty, Windows Terminal and generic TERM signals. Their applications were not individually tested. Windows Terminal detection applies to compatible POSIX hosts. This build still uses termios, fcntl and macOS-specific integration. Native Windows and Linux distribution are outside its tested platform.
- Explicit color choices include TrueColor, 256, 16 and mono. ASCII affects art and borders. User text and chat output keep their original characters. NO_COLOR, TERM=dumb and CONTINUUM_SIMPLE use line input. Non-TTY input or output produces the existing plain interactive-only diagnostic. CONTINUUM_REDUCE_MOTION freezes the visual effects. SSH timing was checked by environment variables, without a remote session.

## Measurements on the development Mac

`benchmark_singularity.py` took 100 fixed-time incremental samples per scene. At 164×36 and 256 colors, initial field generation and ANSI construction took 8.57 ms. Incremental draws took 0.56 ms at the median and 0.73 ms at p95. Initial output was 24,283 bytes and incremental output averaged 2,455 bytes. At 262×64, initial construction took 26.05 ms and incremental draws took 1.49 ms at the median and 1.70 ms at p95.

The PTY comparison used a 165×49 terminal, a 20 FPS ceiling, the same local `/status` command for chat, 1.5 seconds of warmup, approximately four seconds of counters and 20 draft echoes per case. CPU uses the command's cumulative process time as a percentage of one core. RSS is sampled at the start and end. The interpreter and shared pages contribute to RSS. Short measurements are sensitive to system memory pressure.

| Build and view | Updates/s | CPU % | RSS MiB, start → end | KiB/s | Median / p95 echo ms |
|---|---:|---:|---:|---:|---:|
| 2.2.2 welcome | 17.5 | 3.21 | 182.9 → 137.7 | 48.5 | 0.33 / 0.34 |
| 2.2.2 chat | 5.9 | 0.25 | 190.2 → 190.2 | 0.5 | 0.34 / 0.44 |
| 2.2.3 welcome | 17.5 | 3.70 | 190.3 → 137.7 | 48.9 | 0.33 / 0.36 |
| 2.2.3 chat | 17.5 | 2.72 | 191.2 → 138.5 | 23.3 | 0.32 / 0.40 |
| 2.2.3 low power chat | 5.9 | 1.23 | 190.4 → 137.7 | 16.0 | 0.32 / 0.37 |
| 2.2.3 focus chat | 0 | 0.00 | 190.3 → 137.6 | 0 | 0.36 / 0.50 |

The persistent scene costs more CPU and bandwidth than the earlier tiny indicator. Zero means below the sampling resolution. The counters exclude inference, Terminal.app GPU work, physical display refresh and battery cost. Use `/status` for the current cap, frame count, bytes and mean render cost. Keep recordings, screenshots and private test data outside published packages.

## Galactic panorama integration audit

The starting point is 959fc5c. The 661 baseline tests passed with Python 3.15 on macOS ARM64. Retain the native alternate screen, clipped conversation compositor, direct cells, engine clock, reaction events and settings preview. Keep procedural fields out of the transcript. The renderer must yield to STREAMING, must never issue terminal writes itself and must not start a timer. Extend the install allowlist and the world registry together.

## Milky Way — Galactic Panorama

Run `/theme Milky Way` or preview it in `/theme`. In `/settings` open **Appearance → Milky Way**. Static holds the view while stars twinkle. Cinematic Drift pans slowly by default. Deep Space Journey increases the speed difference between layers. Manual eases toward Camera Position. Adjust inclination, scale and seed for a different vista. Disable Enable Animation to freeze the entire scene.

Of 20 controls, animation, reactive effects, both intensity levels and adaptive FPS apply across worlds. Global Stars, Nebula and ASCII preferences take precedence. The other 15 values use the `mw_` prefix. Selecting this world or saving an override uses settings format 6. Older readers that do not recognize the format keep the file intact but may load defaults.

### Composition and lifecycle

`galactic_field.py` combines periodic fractal value noise, warped coordinates, a luminous core and branching dust absorption. `milky_way.py` samples a seeded sky at the current cell aspect ratio, caches diffuse light and the far layer and moves two nearer layers independently. The camera tracks fractional turns across resizes. Resizing or changing the seed, scale or inclination recomputes the field. The artistic panorama does not plot catalogued star positions.

The engine owns the clock and the output. A session starts drawing after project and mode selection. The compositor clips protected text and dims free space in chat. Live events ease toward gold for inference, blue during tools, amber for approval and red for errors. Success can trigger a meteor. Cancellation slows motion. STREAMING suspends scene output. The current full-response model path does not exercise incremental token delivery.

Terminal.app comparison with the reference showed gaps near the center and chunky gas in indexed color. The final band uses denser clusters and faint points in place of diffuse backgrounds on limited palettes. TrueColor retains the haze. Braille provides several points per cell in supported fonts. ASCII loses fine detail. Slow motion advances in staggered cell steps. The exact star pattern depends on grid size and seed.

### Local measurements

On macOS ARM64 with Python 3.15, the engine rendered a 164 × 43 region in a 164 × 48 terminal, clipping eight header rows. Each state used 200 forced draws with a 50 ms clock step. Measurements include ANSI generation and UTF-8 encoding. CPU is extrapolated to 20 draws/s on one core and excludes inference and terminal display costs.

| Mode | State | Mean ms | p95 ms | CPU % | Bytes/s |
|---|---|---:|---:|---:|---:|
| TrueColor | Idle | 0.481 | 1.284 | 0.96 | 81,014 |
| TrueColor | Executing | 0.660 | 1.580 | 1.32 | 241,665 |
| 256 colors | Idle | 0.454 | 1.105 | 0.91 | 41,130 |
| TrueColor | Streaming skipped | <0.001 | <0.001 | <0.01 | 0 |

The first TrueColor draw took 24.3 ms with 2,661 star groups before clipping or overlap. Benchmark process peak RSS was 28.42 MiB at that point. A separate network-disabled PTY check measured 23 key echoes at 0.63 ms median and 2.56 ms p95. These are local samples, not display refresh guarantees. Terminal.app recording and screenshots stay private.

The welcome card uses [ESA’s galaxy classification](https://www.esa.int/media/the-asymmetric-milky-way-in-motion), [NASA’s estimates for size and star count](https://science.nasa.gov/universe/exoplanets/our-milky-way-galaxy-how-big-is-space/) and [NASA Space Place’s age estimate](https://spaceplace.nasa.gov/galaxies-age/en/).
