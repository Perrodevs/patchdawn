"""Local-only preferences and diagnostics. No project content leaves the client."""

import json
import os
import sys
import tempfile
from pathlib import Path

from continuum_code.core import desktop
from continuum_code.execution.runner import node_executable
from continuum_code.memory.context_window import Budget
from continuum_code.memory.storage import home
from continuum_code.models.providers import LOCAL, Model, models, request, usable_model
from continuum_code.security import network, sandbox
from continuum_code.terminal.language import said, t
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import clean


def preferred_model():
    path = home() / "model.json"
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 4096:
            return Model()
        value = json.loads(path.read_text(encoding="utf-8"))
        if value["provider"] in LOCAL and usable_model(value["name"]):
            return Model(value["provider"], value["name"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    print(t("  Could not read the local model. Use /setup to configure it."))
    return Model()


def remember_model(model):
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError(t("Only local models can be remembered."))
    folder = home()
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "model.json"
        path.write_text(
            json.dumps(
                {"provider": model.provider, "name": model.name}, ensure_ascii=False
            ),
            encoding="utf-8",
        )
        path.chmod(0o600)
        os.replace(path, folder / path.name)


def _greeting(model):
    """A single bounded local chat turn. No tools, history, files or fallback."""
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError("Choose a local chat model.")
    body = {
        "model": model.name,
        "messages": [
            {
                "role": "user",
                "content": "Hello! In one sentence, how can you help me study?",
            }
        ],
    }
    if model.provider == "Ollama":
        # Reasoning would spend the whole limit before the first word.
        body.update(stream=False, think=False, options={"num_predict": 128})
        reply = request(model.provider, "/api/chat", body)
        if (
            not isinstance(reply, dict)
            or reply.get("done") is not True
            or reply.get("done_reason", "stop") != "stop"
            or "error" in reply
        ):
            return None
    else:
        body.update(max_tokens=128, reasoning_effort="none")
        result = request(model.provider, "/v1/chat/completions", body)
        choices = (
            result.get("choices")
            if isinstance(result, dict) and "error" not in result
            else None
        )
        if not isinstance(choices, list) or not choices:
            return None
        reply = choices[0]
        if (
            not isinstance(reply, dict)
            or reply.get("finish_reason") != "stop"
            or "error" in reply
        ):
            return None
    message = reply.get("message")
    if (
        not isinstance(message, dict)
        or message.get("role", "assistant") != "assistant"
        or message.get("tool_calls")
    ):
        return None
    content = message.get("content")
    if isinstance(content, str):
        from continuum_code.workspace.workspace import redact

        return " ".join(clean(redact(content)).split())[:640] or None
    return None


def guided_setup(ask=input):
    """Detect local providers, suggest a model and prove it answered before saving."""
    from continuum_code.models import model_fit

    try:
        from continuum_code.terminal.language import current, t

        suffix = " [s/N] " if current() == "es" else " [y/N] "
    except ModuleNotFoundError as exc:
        if exc.name != "continuum_code.terminal.language":
            raise

        suffix = " [y/N] "

        def t(key, **values):
            return key.format(**values)

    def confirm(prompt):
        return ask(prompt + suffix).strip().casefold() in (
            "y",
            "yes",
            "s",
            "si",
            "sí",
        )

    try:
        if not confirm(t("Find chat models on this computer?")):
            return None
        choices = []
        for provider, port in LOCAL.items():
            try:
                names = models(provider)
            except (ValueError, OSError):
                print(
                    t(
                        "{provider} unavailable. Start its local server on port {port}.",
                        provider=provider,
                        port=port,
                    )
                )
                continue
            if not names:
                print(
                    t(
                        "{provider} connected. Load a chat model to continue.",
                        provider=provider,
                    )
                )
            choices.extend(
                Model(provider, name) for name in names if usable_model(name)
            )
        if not choices:
            print(t("Try /setup after loading a model."))
            return None
        suggested = model_fit.local_choice(choices)
        if suggested is None:
            print(t("No reliable memory estimate for these models."))
        for number, option in enumerate(choices, 1):
            note = t(" · suggested for your RAM") if option == suggested else ""
            print(f"{number}. {option.provider} · {clean(option.name)}{note}")
        choice = ask(t("Model number [Enter to skip] › ")).strip()
        if (
            not choice.isdecimal()
            or len(choice) > 6
            or not 1 <= int(choice) <= len(choices)
        ):
            return None
        model = choices[int(choice) - 1]
        print(t("This may load the model into memory. No files or chats are sent."))
        if not confirm(
            t("Send a short test greeting to {provider}?", provider=model.provider)
        ):
            return None
        reply = _greeting(model)
        if not reply:
            print(t("No complete reply. Nothing saved. Try /setup again."))
            return None
        print(t("Model reply · {reply}", reply=reply))
        if not confirm(
            t("Remember {model} on this computer?", model=clean(model.name))
        ):
            return None
        remember_model(model)
        print(t("Saved. Open patchdawn and choose Chat."))
        return model
    except (EOFError, KeyboardInterrupt):
        print(t("Setup cancelled."))
    except (ValueError, OSError):
        print(t("Setup did not finish. Check the server and try /setup again."))
    return None


def offer_setup():
    """An unattended install never probes model servers."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        guided_setup()


def context_report(model):
    """Compare the context the server loaded with what the model allows."""
    limits = Budget.for_model(model)
    if model.provider != "LM Studio":
        yield t(
            "Context · {window} tokens requested by PatchDawn", window=limits.window
        )
        return
    try:
        entry = next(
            e
            for e in request("LM Studio", "/api/v1/models")["models"]
            if e.get("key") == model.name
            or any(i.get("id") == model.name for i in e.get("loaded_instances", []))
        )
        largest = int(entry["max_context_length"])
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration):
        yield t("Context · {window} tokens", window=limits.window) + (
            "" if limits.detected else t(" assumed · server did not report it")
        )
        return
    if not limits.detected:
        yield t(
            "Context · model not loaded yet · it allows up to {largest} tokens",
            largest=largest,
        )
        return
    yield t(
        "Context · {window} tokens loaded · the model allows {largest}",
        window=limits.window,
        largest=largest,
    )
    if limits.window < 16384 <= largest:
        yield (
            t(
                "Long chats will be summarized early. In LM Studio, reload the model with "
                "Context Length 16384 if memory allows."
            )
        )


def doctor(session):
    print(
        t(
            "  PatchDawn {version} · Python {value}",
            version=VERSION,
            value=sys.version.split()[0],
        )
    )
    print(
        t("  Project ·"),
        clean(session.root.name),
        "·",
        len(session.files),
        t("files ·"),
        t(session.mode),
    )
    print(
        t("  Folder ·"),
        t("writable") if os.access(session.root, os.W_OK) else t("read-only"),
    )
    print(
        t("  Tests ·"),
        t(found) + t(" Execution disabled")
        if (found := sandbox.problem())
        else t("isolation available on ") + desktop.NAME,
    )
    print(
        t("  JavaScript ·"),
        t("Node detected")
        if node_executable(session.root)
        else t("Optional Node runtime missing"),
    )
    for line in network.report():
        print(" ", t(line))
    model = session.model
    if model.provider not in LOCAL:
        print(
            t("  External provider ·"),
            model.provider,
            t("· diagnostics without sending data"),
        )
        return
    try:
        available = models(model.provider)
    except ValueError as exc:
        print("  ×", clean(said(exc)))
        print(
            t(
                "  Start the server for {provider} at 127.0.0.1, port {port}. Then use /setup.",
                provider=model.provider,
                port=LOCAL[model.provider],
            )
        )
        return
    print(
        t("  Local server ·"),
        model.provider,
        "·",
        len(available),
        t("chat models detected"),
    )
    if model.name in available:
        print(t("  ✓ Model available ·"), clean(model.name))
        for line in context_report(model):
            print(" ", t(line))
    else:
        print(t("  × Current model unavailable. Load a model and run /setup."))
