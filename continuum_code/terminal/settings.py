"""Keyboard-driven, inline settings. Action rows delegate to existing commands."""

import codecs
import select

from continuum_code.core import checkup
from continuum_code.models.providers import CLOUD, LOCAL
from continuum_code.terminal import accessibility, banner, experience, language
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import plural, t
from continuum_code.terminal.preferences import VALUES
from continuum_code.terminal.sky_ui import at, tint
from continuum_code.terminal.terminal_ui import fit
from continuum_code.worlds.engine.singularity import (
    THEMES,
    WINTER,
    WR124,
    Engine,
    Reaction,
    backdrop,
    depth,
)
from continuum_code.worlds.gallery import catalog
from continuum_code.worlds.milky_way import milky_way
from continuum_code.worlds.milky_way.milky_way import MILKY
from continuum_code.worlds.wr124 import wr124

# Keys in VALUES are editable. Slash rows reuse the existing permission checks.
# A dash is a read-only explanation rather than an inactive switch.
PAGES = {
    "General": (
        (
            "/doctor",
            "Doctor mode",
            "Check that everything works. It tries the commands in a copy and says what to do.",
        ),
        (
            "doctor",
            "Check when I open PatchDawn",
            "A quick check each time you open it. It stays on this computer.",
        ),
        (
            "startup",
            "When I open a project",
            "Ask me, let the AI propose changes, or only read.",
        ),
        (
            "restore",
            "Offer my last chat",
            "Ask if you want to go on with the last chat of the project.",
        ),
        ("shortcut", "Ctrl+G opens settings", "Works when the message box is empty."),
        (
            "experience",
            "View",
            "Choose which commands appear first. Your AI profile and permissions stay the same.",
        ),
        (
            "language",
            "Language",
            "Choose Spanish, English or the system language. Only the interface changes.",
        ),
        (
            "-",
            "Always asks first",
            "PatchDawn asks before important steps. That cannot be turned off here.",
        ),
        (
            "-",
            "Useful keys",
            "Tab completes a command. Ctrl+U clears the box. Esc stops the AI.",
        ),
    ),
    "Appearance": (
        (
            "theme",
            "Theme",
            "Use /theme to browse every world with a live preview.",
        ),
        (
            "ambient",
            "Ambient scene",
            "Enable the welcome scene and ambient indicators.",
        ),
        (
            "/settings Banner",
            "Banner",
            "Preview the PatchDawn lettering, size and gradient.",
        ),
        ("milky", MILKY, "Open camera, starlight, dust and panorama options."),
        (
            "winter",
            "Winter Wonderland",
            "Open time, weather, snow, lights and other options for this world.",
        ),
        (
            "wr124",
            "Stellar Genesis",
            "Open quality, camera, gas, wind and other options for WR 124.",
        ),
        ("monitor", "Live metrics", "Process CPU, memory and last model response."),
        (
            "rotation",
            "World rotation",
            "Seconds between worlds. Zero keeps the selected world.",
        ),
        ("cinematic", "Opening animation", "Reveal the scene gradually on launch."),
        ("weather", "Weather", "Rain, snow or a changing breeze in outdoor scenes."),
        (
            "color_mix",
            "Color strength",
            "Mix a custom color into gallery worlds. Zero disables it.",
        ),
        ("red", "Red", "Red channel of the gallery color."),
        ("green", "Green", "Green channel of the gallery color."),
        ("blue", "Blue", "Blue channel of the gallery color."),
        (
            "scene_time",
            "Scene Time",
            "Light in the ocean, garden and islands. Real follows your clock.",
        ),
        (
            "scene_season",
            "Scene Season",
            "Season in the Japanese Garden. Real uses northern seasons.",
        ),
        (
            "motion",
            "Animate",
            "Turn off for still frames. Environment motion limits take precedence.",
        ),
        (
            "universe",
            "Persistent Universe",
            "Keep the sky in chat. Turning it off also hides TON 618 during chat.",
        ),
        (
            "conversation",
            "Persistent Singularity",
            "Keep the disk against the sky in chat. Requires Persistent Universe.",
        ),
        ("stars", "Background Stars", "Show scattered stars with varying intensity."),
        ("nebula", "Nebula Effects", "Add faint clouds behind the disk."),
        (
            "reactive",
            "Reactive Colors",
            "Respond to model, approval, tool and result events with motion enabled.",
        ),
        (
            "jets",
            "Relativistic Jets",
            "Show jets while a tool runs with reactive lighting and motion enabled.",
        ),
        ("intensity", "Welcome Intensity", "Adjust the welcome disk brightness."),
        (
            "chat_intensity",
            "Conversation Intensity",
            "Adjust disk brightness in chat. Active work can brighten it briefly.",
        ),
        (
            "scale",
            "Conversation Scale",
            "Set the disk size relative to the welcome scene.",
        ),
        ("particles", "Particle Density", "Particles per 4,200 cells, up to 180."),
        ("speed", "Animation Speed", "Multiplier for orbital motion."),
        (
            "transition",
            "Transition Duration",
            "Time to move the disk into chat. Skipped on slow connections and in low power mode.",
        ),
        (
            "adaptive",
            "Adaptive FPS",
            "Lower the frame rate for expensive frames and large updates.",
        ),
        (
            "focus",
            "Focus Mode",
            "Hide the sky and use full-width text during chat. Keep the welcome scene.",
        ),
        (
            "palette",
            "Palette",
            "Solar uses a violet sky in chat. Other palettes apply to both scenes.",
        ),
        (
            "ascii",
            "ASCII art only",
            "Use plain ASCII for the scene, stars, wordmark and prompt border.",
        ),
        ("color", "Color depth", "Automatic, truecolor, 256, 16 or monochrome."),
    ),
    "AI": (
        ("/setup", "Choose my AI", "Pick an AI on this computer and remember it."),
        (
            "/profile",
            "How the AI behaves",
            "Choose or create a style, for example only for chatting.",
        ),
        (
            "/model",
            "Use another AI now",
            "Choose among the ones available. Only until you close.",
        ),
        (
            "/fit",
            "Which AI suits my computer",
            "See which ones fit in its memory and how fast they are.",
        ),
        (
            "/tune",
            "Why is it slow",
            "See how fast each AI answers here and what helps.",
        ),
        (
            "/provider",
            "Use an online AI",
            "Your messages leave this computer. You approve each one first.",
        ),
        (
            "/route",
            "Different AI for each task",
            "Choose which AI reviews, writes or tests.",
        ),
        (
            "/context",
            "How much it can read",
            "See how much of the chat the AI has in mind.",
        ),
        ("-", "On this computer", ", ".join(LOCAL)),
        ("-", "Online, optional", ", ".join(CLOUD)),
    ),
    "Working": (
        (
            "/workspace",
            "Who writes to my files",
            "Review each change first, or let the AI write directly.",
        ),
        ("/plan", "Only read", "The AI can read and explain, but not change anything."),
        (
            "attempts",
            "Tries for each request",
            "If a test fails, how many times the AI may try again.",
        ),
        (
            "model_calls",
            "Questions to the AI",
            "The most times one command may ask the AI.",
        ),
        (
            "output_cap",
            "Longest answer",
            "A lower number is faster, but long changes may be cut.",
        ),
        (
            "model_seconds",
            "Time limit in seconds",
            "0 means no extra limit for each command.",
        ),
        (
            "client_mb",
            "Memory limit in MB",
            "0 means no limit. It does not count the memory of the AI.",
        ),
        (
            "workers",
            "Work in parallel",
            "Auto uses up to two helpers if this computer can. Single uses one.",
        ),
        ("/resources", "Limits and memory in use", "See what the last command used."),
        ("/tasks", "Unfinished work", "See what was interrupted and go on with it."),
        (
            "/skills",
            "Saved instructions",
            "Ready steps such as review or explain, and your own.",
        ),
    ),
    "Permissions": (
        (
            "/permissions",
            "What needs my yes",
            "Ask always, less often, or allow the whole project. Only for this chat.",
        ),
        ("/project", "Open another folder", "Choose the project you want to work on."),
        (
            "/files",
            "What the AI can see",
            "Files of this project. Secrets are left out.",
        ),
        ("/privacy", "Where my messages go", "See if anything leaves this computer."),
        (
            "/offline",
            "Offline mode",
            "See if connections are blocked. Turn it on with /offline on.",
        ),
        (
            "/plugins",
            "Added tools",
            "See the tools of this project. Each one asks before it runs.",
        ),
        ("-", "Safe tests", "Your code runs in a separate copy without internet."),
        (
            "-",
            "Settings give no permission",
            "No option here opens files, passwords or connections.",
        ),
    ),
    "Memory": (
        (
            "/remember",
            "What it knows about me",
            "See, correct or delete the facts it remembers.",
        ),
        ("/chats", "My chats", "Find a chat by its name or by words you wrote."),
        ("/history", "This chat", "Read its messages again."),
        (
            "memory",
            "Remember this project",
            "Keep the decisions you make here. Chats are always kept.",
        ),
        (
            "/memory project",
            "Decisions of this project",
            "See what was decided and where it came from.",
        ),
        ("/context", "What the AI has in mind", "See which messages it reads now."),
        (
            "/memory",
            "Pinned messages",
            "Messages the AI always keeps in mind, and summaries.",
        ),
        (
            "/rules",
            "Rules of the project",
            "Read the AGENTS.md files that guide the AI.",
        ),
        ("-", "Privacy", "Your chats stay on this computer."),
    ),
    "Performance": (
        ("low_power", "Save battery", "Fewer movements and simpler light."),
        ("motion", "Move the background", "Turn it off for a still picture."),
        (
            "pause_busy",
            "Stay still while working",
            "Stop the scene while the AI works.",
        ),
        (
            "adaptive",
            "Slow down if needed",
            "Draw less often when this computer is busy.",
        ),
        ("quality", "Detail", "Standard draws a simpler scene."),
        ("particles", "Number of particles", "Fewer particles need less work."),
        ("fps", "Pictures per second", "The most it may draw. Fewer save battery."),
        ("stats", "Drawing speed", "How fast this window draws the scene."),
    ),
    "Connections": (
        (
            "/doctor",
            "Check that everything works",
            "Doctor mode looks at the AI, the internet and each function.",
        ),
        (
            "/mcp list",
            "Connected tools",
            "See the tool in use and what it offers. It uses MCP.",
        ),
        ("/plugins", "Tools of this project", "See what is installed."),
        ("/nodes", "Other computers", "Use an AI that runs on another machine."),
        ("/provider", "Online AI", "Choose a company. You approve each message first."),
    ),
    "Advanced": (
        (
            "/doctor details",
            "Technical report",
            "Versions, server, memory and tools, with every value.",
        ),
        (
            "/activity",
            "What happened lately",
            "The last eight actions and what you approved.",
        ),
        ("/status", "Status", "Project, AI and changes that are waiting."),
        ("stats", "Drawing speed", "How fast this window draws the scene."),
        (
            "export",
            "Save my settings to a file",
            "It goes to settings-export.json in the private folder.",
        ),
        (
            "import",
            "Load settings from that file",
            "It asks first and replaces the current ones.",
        ),
        (
            "reset",
            "Back to the usual settings",
            "It asks first. Your chats and your AI stay the same.",
        ),
    ),
    "Banner": (
        (
            "banner_size",
            "Banner size",
            "Auto fits the window. Large shrinks if space is tight.",
        ),
        (
            "banner_style",
            "Lettering",
            "Classic keeps each screen's original lettering. ASCII mode takes priority.",
        ),
        (
            "banner_palette",
            "Gradient",
            "Choose a color blend without changing your world.",
        ),
        ("banner_reverse", "Reverse gradient", "Swap the top and bottom colors."),
        (
            "banner_reset",
            "Reset banner",
            "Restore this scope's banner only. Keep the world and other settings.",
        ),
    ),
    "Accessibility": (
        (
            "look",
            "Interface colors",
            "Light uses dark text on pale paper. World scenes need Dark.",
        ),
        (
            "vision",
            "Status colors",
            "Color-safe replaces red and green with orange and blue.",
        ),
        (
            "reader",
            "Screen reader text",
            "Plain lines, no drawings. Auto follows VoiceOver. Applies next time you open pd.",
        ),
        (
            "vim",
            "Vim keys",
            "Esc for normal mode, i to type. In the message box only.",
        ),
        (
            "notify",
            "macOS alerts",
            "After 10 s of work, if another app is in front. Never shows your content.",
        ),
    ),
}
TABS = list(PAGES)
# Names used before 12.4 still open their page.
FORMER = {
    "models & providers": "AI",
    "agent": "Working",
    "permissions & security": "Permissions",
    "memory & context": "Memory",
    "integrations": "Connections",
}


def tab(name):
    name = FORMER.get(name.lower(), name).lower()
    if name in ("view", "vista"):
        return "View"
    if name in ("language", "idioma"):
        return "Language"
    return next(
        (tab for tab in TABS if name in (tab.lower(), t(tab).lower())), "General"
    )


WORLDS = "PATCHDAWN WORLDS"
STELLAR = "Stellar Genesis"
# Rows that open a page, and the world each page previews.
ENTRIES = {"winter": WINTER, "milky": MILKY, "mw": MILKY, "wr124": STELLAR}
PREVIEWS = {WINTER: WINTER, MILKY: MILKY, STELLAR: WR124}
LABELS = {
    WR124: wr124.TITLE,
    MILKY: milky_way.TITLE,
    "Original": "Original PatchDawn",
    "ask": "ask me",
    "isolated": "propose changes",
    "plan": "only read",
    "static": "Static Observatory",
    "orbit": "Cinematic Orbit",
    "drift": "Stellar Drift",
    "deep": "Deep Nebula",
    "manual": "Manual",
    "minimal": "Minimal",
    "balanced": "Balanced",
    "cinematic": "Cinematic",
    "ultra": "Ultra",
}
# Pages opened from a row or a command. Esc returns to the category above.
SUBPAGES = {
    MILKY: (
        (
            "motion",
            "Enable Animation",
            "Shared motion control. Reduced motion takes precedence.",
        ),
        (
            "mw_camera",
            "Camera Mode",
            "Drift across the band, travel in depth or hold a manual view.",
        ),
        (
            "mw_speed",
            "Camera Speed",
            "Pan speed in Cinematic Drift and Deep Space Journey.",
        ),
        (
            "mw_position",
            "Camera Position",
            "Horizontal offset as a percentage of the panorama.",
        ),
        ("mw_tilt", "Galactic Inclination", "Tilt the central star band in degrees."),
        (
            "mw_scale",
            "Galactic Scale",
            "Set the thickness and scale of clouds in the band.",
        ),
        ("mw_density", "Star Density", "Number of stars when Stars is enabled."),
        (
            "mw_brightness",
            "Star Brightness",
            "Adjust stellar light independently of gas.",
        ),
        ("mw_twinkle", "Star Twinkle", "Vary foreground star brightness gently."),
        ("mw_dust", "Dust Density", "Control absorption by the dark filaments."),
        ("mw_nebula", "Nebula Intensity", "Diffuse emission when nebulae are enabled."),
        (
            "mw_core",
            "Core Luminosity",
            "Set the concentration of light near the center.",
        ),
        ("mw_parallax", "Parallax", "Pan nearby stars faster than the galactic band."),
        (
            "mw_meteors",
            "Shooting Stars",
            "Allow occasional trails and a trail on success.",
        ),
        ("reactive", "Reactive Effects", "Shared lighting response to agent events."),
        ("intensity", "Ambient Intensity", "Shared welcome brightness."),
        (
            "chat_intensity",
            "Conversation Intensity",
            "Shared brightness behind the conversation.",
        ),
        (
            "mw_chars",
            "Character Mode",
            "Auto uses Braille in 256 colors or better. Global ASCII overrides this.",
        ),
        ("mw_seed", "Procedural Seed", "Choose a repeatable sky."),
        (
            "adaptive",
            "Adaptive FPS",
            "Shared limit based on frame cost and output size.",
        ),
    ),
    WINTER: (
        ("motion", "Enable Animation", "Turn off for a still landscape."),
        (
            "winter_time",
            "Time Mode",
            "Real uses this Mac's clock. Accelerated runs a full day per cycle. Fixed holds one hour.",
        ),
        ("winter_hour", "Fixed Time", "Hour shown when Time Mode is fixed."),
        (
            "winter_cycle",
            "Cycle Duration",
            "Minutes for a full day when Time Mode is accelerated.",
        ),
        (
            "winter_weather",
            "Weather",
            "Sets snow, wind, visibility and clouds. Changes blend in gradually.",
        ),
        (
            "winter_dynamic",
            "Dynamic Weather",
            "Let the weather drift by itself. Simulated locally, without network data.",
        ),
        ("winter_snow", "Snow Density", "Multiplier for the current weather."),
        ("winter_snow_speed", "Snow Speed", "Multiplier for falling speed."),
        ("winter_wind", "Wind Intensity", "Moves snow, smoke and clouds."),
        ("winter_clouds", "Cloud Density", "Multiplier for the current weather."),
        ("winter_smoke", "Chimney Smoke", "Show smoke rising from the cabin."),
        ("winter_lights", "Christmas Lights", "Show garlands and lit trees."),
        (
            "winter_reflections",
            "Lake Reflections",
            "Mirror the sky and shore in open water.",
        ),
        (
            "winter_meteors",
            "Shooting Stars",
            "Allow occasional shooting stars at night.",
        ),
        (
            "reactive",
            "Reactive Effects",
            "Windows, smoke and lamps follow model, tool, approval and result events.",
        ),
        ("intensity", "Ambient Intensity", "Adjust the welcome scene brightness."),
        (
            "chat_intensity",
            "Conversation Intensity",
            "Adjust the scene brightness behind a conversation.",
        ),
        (
            "adaptive",
            "Adaptive FPS",
            "Lower the frame rate for expensive frames and large updates.",
        ),
    ),
    STELLAR: (
        (
            "wr124_quality",
            "Quality Preset",
            "Sets gas layers, filament sampling and refresh. Minimal uses plain ASCII.",
        ),
        ("motion", "Animation", "Turn off for a still nebula."),
        (
            "wr124_camera",
            "Camera Mode",
            "Orbit, drift and deep move slowly in depth. Manual uses the next three rows.",
        ),
        ("wr124_camera_speed", "Camera Speed", "Multiplier for the moving cameras."),
        ("wr124_x", "Manual Horizontal", "Star position with the manual camera."),
        ("wr124_y", "Manual Vertical", "Star position with the manual camera."),
        ("wr124_tilt", "Manual Tilt", "Viewing angle with the manual camera."),
        ("wr124_scale", "Nebula Scale", "Size of the nebula in every camera mode."),
        ("wr124_density", "Nebula Density", "Amount of light the gas gives off."),
        (
            "wr124_filaments",
            "Filament Detail",
            "Contrast between fine filaments and smooth gas.",
        ),
        ("wr124_core", "Core Luminosity", "Brightness of the star and its halo."),
        ("wr124_wind", "Stellar Wind", "Number of grains leaving the star."),
        ("wr124_wind_speed", "Wind Speed", "Multiplier for the grains."),
        (
            "wr124_turbulence",
            "Gas Turbulence",
            "How far currents bend the gas and the wind.",
        ),
        ("wr124_dust", "Cosmic Dust", "Dark lanes that absorb light."),
        (
            "wr124_stars",
            "Star Density",
            "Background stars. Background Stars must be on.",
        ),
        ("wr124_diffraction", "Stellar Diffraction", "Length of the rays."),
        ("wr124_pulses", "Energy Pulses", "Waves of light that follow real activity."),
        (
            "reactive",
            "Reactive Effects",
            "Color, light and wind follow model, tool, approval and result events.",
        ),
        ("wr124_parallax", "Parallax", "Move layers and stars at different depths."),
        ("wr124_saturation", "Color Saturation", "0% gives a neutral gray nebula."),
        ("intensity", "Ambient Intensity", "Adjust the welcome scene brightness."),
        (
            "chat_intensity",
            "Conversation Intensity",
            "Adjust the scene brightness behind a conversation.",
        ),
        ("wr124_seed", "Procedural Seed", "Each number grows a different nebula."),
        (
            "wr124_glyphs",
            "Character Mode",
            "Braille has the finest detail. Try blocks, text or ascii if points look uneven.",
        ),
        (
            "adaptive",
            "Adaptive FPS",
            "Lower the frame rate for expensive frames and large updates.",
        ),
    ),
    WORLDS: (
        ("world:TON 618", "TON 618", "A supermassive black hole and its quasar disk."),
        (
            "world:" + WINTER,
            WINTER,
            "A snowy valley with a cabin, a lake and a living sky.",
        ),
        (
            "world:" + MILKY,
            milky_way.TITLE,
            "Drift through stars and dark dust lanes inside our galaxy.",
        ),
        (
            "world:" + WR124,
            wr124.TITLE,
            "A Wolf-Rayet star inside a living nebula of gas and dust.",
        ),
        *catalog.ROWS,
        (
            "world:Original",
            "Original PatchDawn",
            "The original lavender infinity, without a landscape.",
        ),
    ),
}


def diagnostics(ui):
    if not ui:
        return t("Line interface / renderer inactive")
    e = ui.engine
    return t(
        "{cols}x{rows} / {mode} / {fps} FPS cap / {frames} frames / {ms:.2f} ms mean / {size} bytes",
        cols=ui.width,
        rows=ui.bottom + 5,
        mode=t(e.mode),
        fps=e.hz,
        frames=e.frames,
        ms=1000 * e.elapsed / max(1, e.frames),
        size=e.bytes,
    )


class Menu:
    def __init__(self, session, tab):
        self.session = session
        self.prefs = session.preferences
        self.tab = TABS.index(tab)
        self.row = 0
        self.page = None
        self.search = None
        self.changed = set()
        self.paste = False
        self.preview = None
        # Shared by every preview, so a new option does not restart its motion.
        self.react = Reaction()
        self.dirty = True
        self.note = self.prefs.notice
        store = session.store
        self.memory = not store.db.execute(
            "SELECT 1 FROM decision_opt_out WHERE project=?", (store.key,)
        ).fetchone()

    def usable(self, key):
        """A chat without a project leaves out what needs one."""
        name = key.split()[0]
        return name in self.session.available_commands() or not name.startswith("/")

    def rows(self):
        return tuple((key, t(label), t(hint)) for key, label, hint in self._rows())

    def _rows(self):
        if self.search is None:
            rows = SUBPAGES[self.page] if self.page else PAGES[TABS[self.tab]]
            return tuple(row for row in rows if self.usable(row[0]))
        matches = {}
        for rows in (*PAGES.values(), *map(SUBPAGES.get, PREVIEWS)):
            for row in rows:
                if self.usable(row[0]) and any(
                    self.search.casefold() in text.casefold()
                    for text in (row[1], t(row[1]))
                ):
                    matches.setdefault(row[1], row)
        return sorted(
            matches.values(), key=lambda row: row[0] != self.search.casefold()
        )

    def open(self, page):
        self.page = page
        self.row = 0
        if page == WORLDS:
            key = "world:" + self.prefs.current("theme")
            self.row = next(i for i, row in enumerate(self.rows()) if row[0] == key)

    def shown(self, key):
        """Options for the preview. A world is previewed before it is saved."""
        options = self.prefs.options
        if key.startswith("world:"):
            return options | {"theme": key[6:]}
        if key in catalog.DEFAULTS and options["theme"] not in (
            "Deep Ocean",
            "Floating Islands",
        ):
            return options | {"theme": "Japanese Garden"}
        page = self.page or ENTRIES.get(key.partition("_")[0])
        if page in PREVIEWS:
            return options | {"theme": PREVIEWS[page]}
        return options

    def value(self, key):
        if key == "experience":
            return experience.title()
        if key == "language":
            return language.NAMES[language.current()]
        value = self._value(key)
        return value if key in ("/model", "/provider", "/profile") else t(value)

    def _value(self, key):
        s = self.session
        if key.startswith("world:"):
            return "active" if key[6:] == self.prefs.current("theme") else "select"
        if key in VALUES:
            v = self.prefs.current(key)
            if key == "mw_position":
                return f"{v:+d}%"
            if key == "winter_hour":
                return f"{v:02}:00"
            if key == "wr124_tilt":
                return t("{angle} deg", angle=v)
            if type(v) is str and v in LABELS:
                return LABELS[v]
            if key == "winter_cycle":
                return f"{v} min"
            if type(v) is float and (
                key in ("intensity", "chat_intensity", "scale")
                or key.startswith(("winter_", "wr124_"))
            ):
                return f"{v:.0%}"
            if key == "speed":
                return f"{v:g}x"
            if key == "transition":
                return f"{v:g} s"
            return ("on" if v else "off") if type(v) is bool else str(v)
        if key == "banner_reset":
            return "reset"
        if key == "memory":
            return "on" if self.memory else "off"
        if key == "/doctor":
            return "start"
        if key == "doctor":
            return "on" if checkup.automatic() else "off"
        if key == "/permissions":
            return s.permission
        if key == "/workspace":
            return s.mode
        if key == "/profile":
            return s.profile.name
        if key == "/model":
            return str(s.model)
        if key == "/provider":
            return s.model.provider
        if key == "/mcp list":
            return (
                plural(len(s.mcp.tools), "{count} tool", "{count} tools")
                if s.mcp.proc
                else t("offline")
            )
        if key == "-":
            return "info"
        return key if key.startswith("/") else "open"

    def handle(self, k):
        self.dirty = True
        rows = self.rows()
        k = view.navigation_key(k)
        if k in ("\033[200~", "\033[201~"):
            self.paste = k.endswith("200~")
            return None
        if self.paste:
            return None
        if k in ("\033", "\x04"):
            if self.search is None and self.page:
                back = self.page
                self.page = None
                self.note = ""
                if back == WORLDS:
                    return "close"
                self.row = next(
                    (
                        i
                        for i, row in enumerate(self.rows())
                        if ENTRIES.get(row[0]) == back
                    ),
                    0,
                )
                return None
            if self.search is None:
                return "close"
            self.search = None
            self.row = 0
        elif self.search is not None and k in ("\b", "\x7f"):
            self.search = self.search[:-1]
            self.row = 0
        elif self.search is not None and k.isprintable() and k != " ":
            self.search = (self.search + k)[:42]
            self.row = 0
        elif k == "/":
            self.search = ""
            self.row = 0
        elif k in ("\033[D", "\033[C", "\t", "\033[Z"):
            self.tab = (self.tab + (-1 if k in ("\033[D", "\033[Z") else 1)) % len(TABS)
            self.search = self.page = None
            self.row = 0
            self.note = ""
        elif k in ("\033[A", "\033[B"):
            self.row = (self.row + (1 if k.endswith("B") else -1)) % max(1, len(rows))
            self.note = ""
        elif k == "g":
            self.prefs.scope = "project" if self.prefs.scope == "global" else "global"
            self.note = t("Project values take precedence over global defaults.")
            self.preview = None
        elif k in (" ", "\n", "\r") and rows:
            name, _, helptext = rows[self.row]
            if name in VALUES:
                choices = VALUES[name]
                value = choices[
                    (choices.index(self.prefs.current(name)) + 1) % len(choices)
                ]
                self.prefs.update({name: value})
                self.changed.add(name)
                self.preview = None
                self.note = (
                    t("Saved. Project override active.")
                    if self.prefs.options[name] != value
                    else t("Saved")
                )
                view.configure(self.prefs.options)
            elif name == "banner_reset":
                keep = {
                    k: v
                    for k, v in self.prefs.layers[self.prefs.scope].items()
                    if k not in banner.VALUES
                }
                self.prefs.update(keep, replace=True)
                self.changed.difference_update(banner.VALUES)
                self.note = t("Banner reset for this scope.")
                view.configure(self.prefs.options)
            elif name in ENTRIES:
                self.search = None
                self.note = ""
                self.open(ENTRIES[name])
            elif name.startswith("world:"):
                self.prefs.update({"theme": name[6:]})
                self.preview = None
                self.note = (
                    t("Saved")
                    if self.prefs.options["theme"] == name[6:]
                    else t("Saved. Project override active.")
                )
                view.configure(self.prefs.options)
            elif name == "-":
                self.note = helptext
            elif name == "stats":
                self.note = diagnostics(view.current())
            elif name == "doctor":
                return "/doctor auto " + ("off" if checkup.automatic() else "on")
            elif name == "memory":
                return "/memory off" if self.memory else "/memory on"
            else:
                return name
        return None

    def banner_samples(self, w, h):
        # The project picker always precedes project-specific overrides.
        picker = self.prefs.layers["global"]
        effective = self.prefs.options
        yield t("Project picker  /  global"), banner.render(w - 2, h + 5, picker)
        scene = effective["ambient"] and effective["theme"] in THEMES
        yield (
            t("Welcome  /  current project"),
            banner.render(
                w if scene else w - 2, h if scene else h + 5, effective, scene=scene
            ),
        )

    def draw(self, ui):
        focused = getattr(ui, "focused", True)
        if self.preview and self.preview.focused != focused:
            before = self.react.last
            self.preview.set_focused(focused)
            if self.transition_start is not None:
                self.transition_start += self.react.last - before
        if not focused and not self.dirty:
            return
        rows = self.rows()
        w, h = ui.width, ui.bottom - ui.margin
        y = ui.margin + 1
        if h < 10 or w < 40:
            if self.dirty:
                view.emit(at(y) + fit(t("Enlarge terminal / Esc to return"), w))
            self.dirty = False
            return
        selected_key = rows[self.row][0] if rows else ""
        options = self.shown(selected_key)
        mode = depth(options["color"])
        showing_banner = selected_key.startswith("banner_")
        if showing_banner and not self.dirty:
            return
        preview = (
            not showing_banner
            and w >= 98
            and h >= 17
            and options["ambient"]
            and options["theme"] in THEMES
            and not accessibility.light()
        )
        side = 25 if w >= 76 and h >= len(TABS) + 6 else 0
        panel = min(max(w // 3, w - 88), 96) if preview else 0
        if showing_banner:
            # Give the full 75-column logo room even in a split terminal.
            side = 25 if w >= 146 and h >= 17 else 0
            panel = min(w - side - 37, 104) if w >= 116 else 0
        length = w - side - panel - 3
        visible = h - 6
        offset = max(0, self.row - visible + 1)
        parts = []
        chat = selected_key in (
            "universe",
            "conversation",
            "scale",
            "chat_intensity",
            "focus",
            "transition",
        )
        if self.dirty:

            def line(i, x, txt, color="c5b9d9", width=w):
                parts.extend(
                    (
                        at(y + i, x),
                        backdrop(mode),
                        tint(fit(txt, min(width, w - x + 1)), color, mode),
                    )
                )

            for i in range(h + 5):
                line(i, 1, " " * w)
            title = (
                t("Find / ") + self.search
                if self.search is not None
                else t(self.page)
                if self.page == WORLDS
                else f"{t(TABS[self.tab])} / {t(self.page)}"
                if self.page
                else t(TABS[self.tab])
            )
            line(
                0,
                2,
                t(
                    "SETTINGS   /   {title}   [{scope}]",
                    title=title,
                    scope=t(self.prefs.scope),
                ),
                "e9c2ff",
            )
            if preview:
                label = t("Conversation preview") if chat else t("Welcome preview")
                if chat and (options["focus"] or not options["universe"]):
                    label += t("  /  sky hidden")
                line(0, w - panel, label, "bd99fa", panel)
            if side:
                for i, category in enumerate(TABS):
                    line(
                        i + 2,
                        2,
                        ("> " if i == self.tab else "  ") + t(category),
                        "da88ff" if i == self.tab else "8c7ca2",
                        side - 1,
                    )
            for i, (name, label, _) in enumerate(rows[offset : offset + visible]):
                selected = i + offset == self.row
                val = fit(self.value(name), max(6, length // 3))
                mark = "*" if name in self.changed else " "
                entry = fit(label, length - len(val) - 5).ljust(length - len(val) - 5)
                line(
                    i + 2,
                    side + 2,
                    ("> " if selected else "  ") + mark + entry + " " + val,
                    "ffcf7f" if selected else "d6cde6",
                    length,
                )
            if showing_banner:
                column = w - panel if panel else 2
                available = panel or w - 2
                top = 2 if panel else 3 + len(rows)
                for title, lines in self.banner_samples(w, h):
                    if top + len(lines) >= h - 4:
                        if top < h - 4:
                            line(
                                top,
                                column,
                                t("Enlarge for preview"),
                                "9186ba",
                                available,
                            )
                        break
                    line(top, column, title, "bcb4dc", available)
                    top += 1
                    for text, color in lines:
                        line(
                            top,
                            column + (available - len(text)) // 2,
                            text,
                            color,
                            len(text),
                        )
                        top += 1
                    top += 2
            if not rows:
                line(2, side + 2, t("No matching settings"))
            line(h - 4, 2, self.note, "f5b96e")
            line(
                h - 3,
                2,
                rows[self.row][2] if rows else t("Backspace edits the filter."),
                "c8b7df",
            )
            line(
                h - 1,
                2,
                t(
                    "Tab / Shift+Tab  categories    Up/Down  move    Enter/Space  select    /  find    g  scope    Esc  back"
                )
                if w >= 104
                else t("Tab page  Enter change  / find  g scope  Esc back"),
                "9f90b9",
            )
            self.dirty = False
            self.preview = None
            parts.append("\033[0m")
        if preview:
            if not self.preview:
                self.preview = Engine(options, self.react)
                self.preview.set_focused(focused)
                self.transition_start = (
                    self.preview.react.last if selected_key == "transition" else None
                )
            parts.append(
                self.preview.draw(
                    y + 2,
                    w - panel,
                    panel,
                    min(h - 7, 21),
                    chat=chat,
                    transition_start=self.transition_start,
                )
            )
        view.frame("".join(parts))


PERMISSIONS = {
    "ask": ("Ask for approval", "Review tests and writes before they run."),
    "auto": (
        "Approve for me",
        "Run built-in tests. Apply passing edits and new files.",
    ),
    "full": (
        "Full access · project only",
        "Also edit untested files and run approved checks.",
    ),
}


class PermissionMenu:
    """Session grants stay outside preferences, imports and project rules."""

    def __init__(self, current):
        self.current = current
        self.items = tuple(PERMISSIONS)
        self.row = self.items.index(current) if current in self.items else 0
        self.paste = False
        self.dirty = True

    def handle(self, key):
        key = view.navigation_key(key)
        if key in ("\033[200~", "\033[201~"):
            self.paste = key.endswith("200~")
        elif not self.paste:
            if key in ("\033", "\x04", "q"):
                return "close"
            if key in ("\n", "\r", " "):
                return self.items[self.row]
            if key in ("\033[A", "\033[D", "\033[Z"):
                self.row = (self.row - 1) % len(self.items)
            elif key in ("\033[B", "\033[C", "\t"):
                self.row = (self.row + 1) % len(self.items)
            elif key in ("1", "2", "3"):
                self.row = int(key) - 1
            self.dirty = True

    def draw(self, ui):
        if not self.dirty:
            return
        self.dirty = False
        w, h = ui.width, ui.bottom - ui.margin
        if h < 10 or w < 40:
            view.emit(at(ui.margin + 1) + fit(t("Enlarge terminal / Esc to return"), w))
            return
        width = min(74, w - 2)
        gap = 3 if h >= 14 else 2
        top = ui.margin + 1 + max(0, (h - (gap * 3 + 4)) // 2)
        left = (w - width) // 2 + 1
        mode = ui.color_mode
        parts = [at(ui.margin + 1), backdrop(mode), "\033[J"]

        def line(y, text, color):
            parts.extend((at(top + y, left), tint(fit(text, width), color, mode)))

        ascii_only = ui.options["ascii"]
        tick = "*" if ascii_only else "✓"
        cursor = ">" if ascii_only else "›"
        line(
            0, t("PERMISSIONS  /  {mode}  /  chat only", mode=t(self.current)), "d3a3ff"
        )
        for i, (name, (label, hint)) in enumerate(PERMISSIONS.items()):
            y = 2 + i * gap
            color = "ffad8c" if name == "full" else "f6eaff"
            lead = cursor if self.row == i else " "
            line(
                y,
                f"{lead} {i + 1}  {t(label)}",
                color if self.row == i or name == "full" else "c6bbd7",
            )
            if name == self.current:
                parts.extend(
                    (at(top + y, left + width - 2), tint(tick, "8de5bf", mode))
                )
            if width < len(t(hint)) + 5:
                hint = (
                    "Confirm tests and edits.",
                    "Built-in tests and edits.",
                    "Allows untested edits.",
                )[i]
            line(y + 1, "     " + t(hint), "e4a88e" if name == "full" else "a397b5")
        end = 2 + 2 * gap + 2
        line(end, t("  Network approval stays on."), "b9a0d4")
        line(end + 1, t("  Mode {cursor} Up/Down  Enter  Esc", cursor=cursor), "d3a3ff")
        view.frame("".join(parts) + "\033[0m")


def pick_permissions(session):
    menu = PermissionMenu(session.permission)
    ui = view.current()
    if ui:
        return select_item(menu, ui)
    print(t("  Permissions / this chat only / ") + t(session.permission))
    for i, (key, (title, hint)) in enumerate(PERMISSIONS.items(), 1):
        mark = "*" if key == session.permission else " "
        print(f"  {mark} {i}  {t(title)}\n       {t(hint)}")
    print(t("  Network approval stays on. Enter cancels."))
    while True:
        choice = view.line_input(t("  Mode › ")).strip().lower()
        if not choice or choice in ("q", "\033"):
            return "close"
        if choice in menu.items:
            return choice
        if choice in ("1", "2", "3"):
            return menu.items[int(choice) - 1]
        print(t("  Choose 1, 2 or 3."))


def select_item(menu, ui):
    decoder = codecs.getincrementaldecoder("utf8")("replace")
    with view.keys() as fd:
        view.emit("\033[?25l")
        try:
            while True:
                previous = ui.size
                ui.resize()
                if ui.size != previous:
                    menu.dirty = True
                menu.draw(ui)
                if select.select([fd], [], [], 0.08)[0]:
                    k = view.key(fd, decoder, pasting=menu.paste)
                    if not k:
                        continue
                    if ui.width < 40 or ui.bottom - ui.margin < 10:
                        if k in ("\033", "\x04"):
                            return "close"
                        continue
                    action = menu.handle(k)
                    if action:
                        return action
        finally:
            view.emit(at(ui.margin + 1) + "\033[J\033[0m\033[?25h")
            ui.engine.invalidate()
            ui.badge = None


def simple(menu):
    while True:
        print(
            t(
                "  Settings / {page} / {scope}",
                page=t(menu.page or TABS[menu.tab]),
                scope=t(menu.prefs.scope),
            )
        )
        rows = menu.rows()
        for i, (name, label, _) in enumerate(rows, 1):
            print(f"  {i:2}  {label}  {menu.value(name)}")
        if TABS[menu.tab] == "Banner":
            from continuum_code.terminal.terminal_ui import Terminal
            from continuum_code.worlds.engine.singularity import ink, rgb

            terminal = Terminal()
            mode = depth(menu.prefs.options["color"]) if terminal.color else "mono"
            for title, lines in menu.banner_samples(
                terminal.columns, terminal.height - 5
            ):
                print("  " + title)
                for text, color in lines:
                    prefix = ink(rgb(color), mode)
                    print(
                        prefix
                        + fit(text, terminal.width)
                        + ("\033[0m" if prefix else "")
                    )
        print("  " + menu.note)
        # Longer text would split inside a word at 40 columns.
        k = view.line_input(t("  Number, n/p page, g scope, Enter > ")).strip()
        if not k:
            if menu.handle("\033"):
                return "close"
            continue
        if k.isdigit() and 1 <= int(k) <= len(rows):
            menu.row = int(k) - 1
            action = menu.handle("\n")
            if action:
                return action
        elif k in ("n", "p", "g"):
            menu.handle({"n": "\t", "p": "\033[Z", "g": "g"}[k])


def open_menu(session, tab, confirm, *, focus=None, page=None):
    if tab == "View":
        return experience.choose()
    if tab == "Language":
        return language.command()
    menu = Menu(session, tab)
    if page:
        menu.open(page)
    if focus:
        menu.row = next(i for i, row in enumerate(menu.rows()) if row[0] == focus)
    ui = view.current()
    action = select_item(menu, ui) if ui else simple(menu)
    prefs = menu.prefs
    if action == "experience":
        return experience.choose()
    if action == "language":
        return language.command()
    if action.startswith("/"):
        return session._command(action)
    if action == "export":
        if not prefs.export_file.exists() or confirm(
            t("Replace the private settings export?")
        ):
            prefs.export()
            print(t("  Exported"), prefs.export_file)
    elif action == "import" and confirm(
        t(
            "Replace {scope} preferences from settings-export.json?",
            scope=t(prefs.scope),
        )
    ):
        prefs.import_file()
        view.configure(prefs.options)
        print(t("  Settings imported."))
    elif action == "reset" and confirm(
        t(
            "Reset {scope} preferences? Chats and permissions are preserved.",
            scope=t(prefs.scope),
        )
    ):
        prefs.update({}, replace=True)
        view.configure(prefs.options)
        print(t("  Defaults restored."))
    elif action == "close" and ui:
        if session.history or not ui.from_welcome:
            ui.engine.invalidate()
        else:
            view.welcome(session, ui.commands)
            session.hints = True


def shortcut(session, cmd, arg, confirm):
    prefs = session.preferences
    key = {"/theme": "theme", "/ambient": "ambient", "/effects": "reactive"}[cmd]
    if cmd == "/theme" and arg.startswith("project "):
        previous = prefs.scope
        prefs.scope = "project"
        try:
            return shortcut(session, cmd, arg[8:].strip(), confirm)
        finally:
            prefs.scope = previous
    if not arg:
        if cmd == "/theme":
            return open_menu(session, "Appearance", confirm, page=WORLDS)
        return open_menu(session, "Appearance", confirm, focus=key)
    if cmd == "/theme":
        plain = arg.casefold()
        if plain == milky_way.TITLE.casefold():
            arg = MILKY
        elif plain in ("original continuum", "original patchdawn"):
            arg = "Original"
        elif plain in ("wr 124", "wr124", STELLAR.casefold(), wr124.TITLE.casefold()):
            arg = WR124
        plain = arg.casefold()
        value = next((v for v in VALUES[key] if v.casefold() == plain), None)
        if value is None:
            # The start of a name is enough when only one world has it.
            close = [v for v in VALUES[key] if v.casefold().startswith(plain)]
            value = close[0] if len(close) == 1 else None
    else:
        value = {"on": True, "off": False}.get(arg.casefold())
    if value is None:
        raise ValueError(
            t("Use /theme with one of these. ")
            + ", ".join(LABELS.get(v, v) if v == WR124 else v for v in VALUES[key])
            if cmd == "/theme"
            else t("Use {cmd} on or {cmd} off.", cmd=cmd)
        )
    prefs.update({key: value})
    view.configure(prefs.options)
    if view.active() and view.current().from_welcome and not session.history:
        view.welcome(session, view.current().commands)
        session.hints = True
    else:
        print(f"  {t(prefs.scope)} / {t(key)} = {t(str(prefs.options[key]))}")
    if accessibility.light() and key in ("theme", "ambient"):
        print(t("  Scenes need dark colors · /settings Accessibility"))
