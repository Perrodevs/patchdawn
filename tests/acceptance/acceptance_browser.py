"""Exercise offline routing and interruption with real Chrome on synthetic pages."""

import os
import signal
import socket
import subprocess
import tempfile
import threading
from pathlib import Path

from continuum_code.execution.web_check import inspect_web, web_ready
from continuum_code.models.providers import Model


def blocked(model):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(0.25)
        url = f"http://127.0.0.1:{server.getsockname()[1]}/absent"
        for src in [
            f'<p>Web</p><script src="{url}"></script>',
            "<button onclick='throw Error(42)'>prueba</button>",
            '<p>ok</p><script src="missing.js"></script>',
        ]:
            result = inspect_web({"index.html": src}, "index.html", model)
            assert result.ok is False, result
        try:
            peer, _ = server.accept()
        except TimeoutError:
            return
        peer.close()
        raise AssertionError("Reached a destination outside the project.")


def interactions(model):
    def check(html, script=""):
        return inspect_web({"index.html": html, "main.js": script}, "index.html", model)

    counter = '<h1>Contador</h1><span id="count">0</span>'
    stalled = check(counter + "<button>+1</button>")
    assert stalled.ok is False and "No visible counter increment" in stalled.report, (
        stalled
    )
    good = check(
        counter
        + """<button onclick="document.getElementById('count').textContent=1">+1</button>"""
    )
    assert good.ok is True, good
    second = check(
        '<button>Inicio</button><button onclick="throw Error(42)">Guardar</button>'
    )
    assert (
        second.ok is False and "42" in second.report and "click 2/2" in second.report
    ), second
    capped = check(
        "<button>B</button>" * 3 + '<button onclick="throw Error(42)">Cuarto</button>'
    )
    assert capped.ok is True and "untested buttons" in capped.report, capped
    blank = check("<canvas></canvas>")
    assert blank.ok is None, blank
    broken = check(
        '<p>Web</p><script src="main.js"></script>', "\n" * 80 + "const answer = ;"
    )
    assert broken.ok is False and broken.location == ("main.js", 81), broken
    print("OK · counter, second button, click limit, unverified canvas and JS location")


def interrupt(model):
    parent = Path(tempfile.gettempdir())

    def profiles():
        ps = subprocess.check_output(
            ["/bin/ps", "-axww", "-o", "pid=,command="], text=True, errors="replace"
        )
        return {
            line.split()[0]
            for line in ps.splitlines()
            if "--user-data-dir=" in line and "/continuum-web-" in line
        }

    before = profiles()
    dirs = set(parent.glob("continuum-web-*"))
    timer = threading.Timer(1.5, lambda: os.kill(os.getpid(), signal.SIGINT))
    timer.start()
    try:
        inspect_web(
            {"index.html": "<p>espera</p><script>while(true){}</script>"},
            "index.html",
            model,
        )
        raise AssertionError("Page failed to stop.")
    except KeyboardInterrupt:
        pass
    finally:
        timer.cancel()
        timer.join()
    assert not set(parent.glob("continuum-web-*")) - dirs
    assert not profiles() - before, "Temporary profile left processes running."


if __name__ == "__main__":
    assert web_ready()
    # No vision model is used for this synthetic browser-only test.
    local = Model("Ollama", "continuum-browser-test-unconfigured")
    blocked(local)
    interactions(local)
    interrupt(local)
    print("OK · blocked resources, click error, temporary profile and cancellation")
