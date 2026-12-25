"""Private model preferences and user-defined instructions, independent of grants."""

import json
import os
import re
import tempfile
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from continuum_code.memory.storage import home
from continuum_code.models.providers import LOCAL, Model, usable_model
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact

DESCRIPTIONS = {
    "Balanced": "Code and everyday conversation",
    "Developer": "Software development only",
    "Companion": "Chat without a project or tools",
}
CHAT_COMMANDS = frozenset(
    [
        "/",
        "/help",
        "/exit",
        "/profile",
        "/settings",
        "/language",
        "/theme",
        "/ambient",
        "/effects",
        "/model",
        "/setup",
        "/library",
        "/study",
        "/research",
        "/tune",
        "/fit",
        "/doctor",
        "/provider",
        "/new",
        "/resume",
        "/history",
        "/chats",
        "/sessions",
        "/rename",
        "/favorite",
        "/archive",
        "/fork",
        "/status",
        "/context",
        "/compact",
        "/offline",
        "/resources",
        "/activity",
        "/copy",
        "/btw",
        "/privacy",
        "/remember",
    ]
)


@dataclass(frozen=True)
class Profile:
    name: str = "Balanced"
    base: str = "Balanced"
    prompt: str = ""
    uid: str = ""
    provider: str = ""
    model: str = ""
    preference: str = ""

    @property
    def instructions(self):
        return "\n".join(filter(None, (self.prompt, self.preference)))

    @property
    def chat(self):
        return self.base == "Companion"

    @property
    def scope(self):
        return self.uid or ("" if self.name == "Balanced" else self.name)

    def preferred(self, fallback):
        return Model(self.provider, self.model) if self.model else fallback()

    def check(self):
        if not all(isinstance(v, str) for v in asdict(self).values()):
            raise ValueError(t("Invalid profile data."))
        if self.preference and (
            len(self.preference) > 500
            or not self.preference.isprintable()
            or redact(self.preference) != self.preference
        ):
            raise ValueError(
                t(
                    "Keep the preference to a single line of up to 500 characters without credentials."
                )
            )
        if self.base not in DESCRIPTIONS:
            raise ValueError(t("Unknown base profile."))
        if self.uid:
            if not re.fullmatch("[a-f0-9]{32}", self.uid):
                raise ValueError(t("Invalid profile ID."))
            if not (
                1 <= len(self.name) <= 36
                and self.name.isprintable()
                and self.name == self.name.strip()
                and not self.name.isnumeric()
                and self.name.casefold()
                not in ("new", "edit", "model", "reset", "show", "learn", "forget")
                and redact(self.name) == self.name
            ):
                raise ValueError(
                    t("Choose a distinct, printable name (1–36 characters).")
                )
            if (
                not self.prompt.strip()
                or len(self.prompt) > 3000
                or clean(self.prompt) != self.prompt
                or redact(self.prompt) != self.prompt
            ):
                raise ValueError(
                    t("Use 1–3000 characters without credentials or control codes.")
                )
        elif self.name != self.base or self.prompt:
            raise ValueError(t("Built-in instructions cannot be replaced."))
        if (self.model or self.provider) and (
            self.provider not in LOCAL or not usable_model(self.model)
        ):
            raise ValueError(t("Only local model preferences can be saved."))


def read():
    path = home() / "profiles.json"
    presets = {name: Profile(name, name) for name in DESCRIPTIONS}
    if not path.exists() and not path.is_symlink():
        return list(presets.values())
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError(t("Unsafe profiles file. Original preserved."))
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) > 67:
        raise ValueError(t("Invalid profiles file. Original preserved."))
    names = {k.casefold() for k in presets}
    seen = set()
    for record in data:
        profile = Profile(**record)
        profile.check()
        if profile.scope in seen or (profile.uid and profile.name.casefold() in names):
            raise ValueError(t("Duplicate profile."))
        names.add(profile.name.casefold())
        seen.add(profile.scope)
        presets[profile.name] = profile
    return list(presets.values())


def save(profile, previous=None):
    import fcntl

    profile.check()
    folder = home()
    with (folder / "writes.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = read()
        old = next((p for p in items if p.scope == profile.scope), None)
        if old != previous:
            raise ValueError(
                t("Profile changed in another session. Open /profile again.")
            )
        if any(
            p != old and p.name.casefold() == profile.name.casefold() for p in items
        ):
            raise ValueError(t("Profile name already used."))
        if old:
            items[items.index(old)] = profile
        elif len(items) < 67:
            items.append(profile)
        else:
            raise ValueError(t("Up to 64 custom profiles."))
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            path = folder / "profiles.json"
            temp = Path(tmp) / path.name
            temp.write_text(
                json.dumps([asdict(p) for p in items], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temp.chmod(0o600)
            os.replace(temp, path)
    return profile


def edit(current=None):
    if current and not current.uid:
        raise ValueError(t("Use /profile new to customize a built-in profile."))
    name = view.ask(t("Profile name [Enter to cancel] › ")).strip()
    if not name:
        return
    if current:
        base = current.base
        print(t("  Current instructions ·"), current.prompt)
    else:
        choice = (
            view.ask(t("Base · 1 Balanced / 2 Developer / 3 Companion [3] › ")).strip()
            or "3"
        )
        if choice not in ("1", "2", "3"):
            raise ValueError(t("Choose 1, 2 or 3."))
        base = list(DESCRIPTIONS)[int(choice) - 1]
    prompt = view.ask(t("Instructions [Enter to cancel] › ")).strip()
    if not prompt:
        return
    item = current or Profile(base=base, uid=uuid.uuid4().hex)
    return save(replace(item, name=name, prompt=prompt), current)


def choose(arg="", current=None, model=None):
    items = read()
    if not arg:
        print(t("  ∞  AI Profiles"))
        for i, p in enumerate(items, 1):
            mark = "●" if current and current.scope == p.scope else " "
            print(
                f"  {mark} {i:2}  {p.name}  ·  {p.base if p.uid else t(DESCRIPTIONS[p.name])}",
                ("· " + p.model) if p.model else "",
            )
        print(t("  new · Create custom profile"))
        if current:
            print(t("  learn · Save a preference   forget · Clear preference"))
            print(
                t(
                    "  show · Instructions   edit · Edit custom   model · Save current local model   reset · Use default model"
                )
            )
        arg = view.ask(t("Profile [number or name, Enter to cancel] › ")).strip()
    key = arg.casefold()
    if not key:
        return
    if key == "new":
        return edit()
    if current:
        if key in ("learn", "forget"):
            value = (
                view.ask(t("Remember for this profile [Enter to cancel] › ")).strip()
                if key == "learn"
                else ""
            )
            if key == "learn" and not value:
                return
            saved = replace(current, preference=value)
            saved.check()
            print(t("  Profile ·"), current.name)
            print(t("  Current ·"), current.preference or t("(none)"))
            print(t("  New ·"), value or t("(none)"))
            if view.approval(
                t("Replace this preference in future prompts? [y/N] ")
            ).strip().lower() in ("yes", "y", "si", "sí", "s"):
                return save(saved, current)
            return
        if key == "edit":
            return edit(current)
        if key == "show":
            print("  " + current.name + " · " + t(DESCRIPTIONS[current.base]))
            if current.instructions:
                print("  " + current.instructions)
            return
        if key in ("model", "reset"):
            saved = replace(
                current,
                provider=model.provider if key == "model" else "",
                model=model.name if key == "model" else "",
            )
            return save(saved, current)
    for i, p in enumerate(items, 1):
        if key in (str(i), p.name.casefold()):
            return p
    raise ValueError(t("Unknown profile. Open /profile to list profiles."))
