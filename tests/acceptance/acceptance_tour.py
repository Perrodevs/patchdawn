"""Exercise real sandboxed Chromium against disposable fixtures only."""
import io
import os
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session

DEMO = Path(__file__).resolve().parents[2] / "examples/tour/index.html"
PLAN = "/web tour index.html | fill name Ada | click save | expect result Guardado"
FIX = """<script>
document.getElementById('save').onclick = () => {
    document.getElementById('result').textContent = 'Guardado';
};
</script>"""


def trial(root):
    project = root / "app"
    project.mkdir()
    page = project / "index.html"
    state = root / "state"
    broken = DEMO.read_text()
    with patch.dict(os.environ, CONTINUUM_HOME=str(state), LC_ALL="en_US.UTF-8"), \
            patch("builtins.input", return_value="y"):
        for content, expected in [
            (broken, "Tour failed."),
            (broken.replace("</html>", FIX + "</html>"), "Tour passed."),
            (broken + '<script src="https://example.invalid/test.js"></script>' + FIX,
             "Blocked or missing resource"),
        ]:
            page.write_text(content)
            session = Session(project)
            try:
                with redirect_stdout(io.StringIO()) as output:
                    session.command(PLAN)
                print(output.getvalue())
                assert expected in output.getvalue()
                assert page.read_text() == content
            finally:
                session.store.db.close()
        shots = list(state.glob("tour-*.jpg"))
        assert len(shots) == 3
        assert all(p.read_bytes().startswith(b"\xff\xd8") and not p.stat().st_mode & 0o077
                   for p in shots)

        page.write_text('<a id="next" href="second.html">Next</a>')
        (project / "second.html").write_text('<h1 id="result">Ready</h1>')
        for extra, expected in [("", "Tour failed."), (" second.html", "Tour passed.")]:
            session = Session(project)
            try:
                with redirect_stdout(io.StringIO()) as output:
                    session.command(f"/web tour index.html{extra} | click next | expect result Ready")
                print(output.getvalue())
                assert expected in output.getvalue()
            finally:
                session.store.db.close()

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        trial(Path(temp))
