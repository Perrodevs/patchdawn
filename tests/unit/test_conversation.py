"""Regressions for conversational turns and the terminal's word boundaries."""

import unittest
from unittest.mock import Mock, patch

from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.terminal.transcript import Transcript, cells, wrap

ANSWER = "Hola. ¿En qué puedo ayudarte con el proyecto hoy? Puedo corregir el descuento en `carrito.py`, verificar el juego Flappy Bird, o crear nuevas funcionalidades."
QUESTION = (
    "esperame no me hables aun de proyectos cuentame sobre los sentimientos humanos"
)


class WordWrap(unittest.TestCase):
    def test_live_reply_and_restored_history(self):
        log = Transcript()
        line = "• Message · " + ANSWER
        for part in (line[:-11], line[-11:], "\n"):
            log.write(part)
            log.layout(int(254 * 0.62), 61)
        self.assertEqual(
            [row for row, _ in log.visible()], [line[:-16], "funcionalidades."]
        )
        history = [{"role": "assistant", "kind": "reply", "content": ANSWER}]
        log.bind(history)
        for width in (35, 72, 157):
            log.layout(width, 61)
            rows = [row for row, _ in log.visible()]
            self.assertIn("funcionalidades.", rows[-1])
            self.assertTrue(all(cells(row) <= width for row in rows))
        self.assertEqual(history[0]["content"], ANSWER)

    def test_ascii_words_wide_cells_and_indentation(self):
        self.assertEqual(list(wrap("• Hola amigos", 6)), ["• Hola", "amigos"])
        self.assertEqual(list(wrap("› hola amigas", 6)), ["› hola", "amigas"])
        for line in ("hello world", "hola mundo", "你好 mundo", "cafe\u0301 mundo"):
            self.assertEqual(list(wrap(line, 8)), [line[:-5], line[-5:]])
        for line in (
            "",
            "    a  =  42",
            "+   foo(bar)",
            "x" * 800,
            "a\u0301" * 55,
            "界" * 35,
        ):
            parts = list(wrap(line, 9))
            self.assertEqual("".join(parts), line)
            self.assertTrue(all(cells(row) <= 9 for row in parts))
            self.assertFalse(any(row.startswith("\u0301") for row in parts))


class Conversation(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.ask = self.enterContext(patch.object(providers, "ask"))
        self.ask.return_value = {
            "reply": "Una emoción puede cambiar.",
            "edits": [],
            "read": "",
        }
        self.files = {
            "carrito.py": "discount = 0.1",
            "AGENTS.md": "Talk about the cart.",
        }

    def test_greetings_and_explicit_change_of_subject(self):
        history = [
            {"kind": "request", "role": "user", "content": "Mi amiga viaja."},
            {
                "kind": "context",
                "role": "user",
                "content": "Snippets read this turn · carrito.py",
            },
            {"kind": "reply", "role": "assistant", "content": "¿Y cómo te sientes?"},
        ]
        for task in (
            "hola",
            "¿Cómo estás?",
            "Hola, ¿cómo estás?",
            "how are you?",
            QUESTION,
            "Don't talk about the project, tell me about music.",
            "No me hables del código",
            "No hablemos del código. ¿Qué opinas del amor?",
            "No hablemos del proyecto, me siento triste",
        ):
            with self.subTest(task=task):
                rules = Mock()
                result = providers.propose(
                    providers.Model(),
                    self.files,
                    history,
                    task,
                    rules=rules,
                    decisions=[object()],
                )
                messages = self.ask.call_args.args[1]
                self.assertIn("Mi amiga viaja.", str(messages))
                self.assertNotIn("carrito.py", str(messages))
                self.assertNotIn("discount", str(messages))
                self.assertEqual(messages[-1]["content"], task)
                self.assertEqual(result["context_paths"], [])
                rules.review.assert_not_called()
        self.assertEqual(len(history), 3)

    def test_conversation_does_not_execute_a_spurious_tool_request(self):
        self.ask.return_value = {
            "reply": "Hola",
            "read": "carrito.py",
            "edits": [{"file": "x.py"}],
        }
        result = providers.propose(providers.Model(), self.files, [], QUESTION)
        self.assertEqual(result["edits"], [])
        self.assertEqual(result["read"], "")
        self.ask.assert_called_once()

    def test_work_after_a_change_of_subject_keeps_its_edits(self):
        edits = [{"file": "calc.py", "before": "a - b", "after": "a + b"}]
        self.ask.return_value = {"reply": "Fixed.", "read": "", "edits": edits}
        for task in (
            "Don't mention the code, just fix calc.py",
            "Do not mention the project name in README.md. Update it.",
            "Don't talk about the project\nCreate a list of ideas",
            "No me hables del código, solo arregla la suma",
            "No hablemos del proyecto, crea una página",
            "No hablemos del código, arréglalo",
            "No hablemos del código, corrígelo",
            "No hablemos del código, cámbialo a suma",
            "No hablemos del código, añádele un título",
            "No hablemos del código, mejora la suma",
            "No hablemos del código, ponle modo oscuro",
            "Don't mention the code, replace the minus with plus",
            "No hablemos del código, cuéntame un chiste y arréglalo",
            "Don't talk about the code, tell me a joke and replace the title",
            # An unlisted verb is still work, because the turn is not clearly chat.
            "No hablemos del código, reordena la lista",
            "Don't mention the code, invert the sign",
        ):
            with self.subTest(task=task):
                result = providers.propose(
                    providers.Model(), {"calc.py": "a - b"}, [], task
                )
                self.assertEqual(result["edits"], edits)
                self.assertIn("a - b", str(self.ask.call_args.args[1]))

    def test_general_topics_and_mixed_code_requests(self):
        files = {"carrito.py": "discount = 0.1"}
        for task in (
            "Cuéntame sobre la amistad",
            "Hola, corrige carrito.py",
            "How are you calculating tax in carrito.py?",
        ):
            providers.propose(providers.Model(), files, [], task)
            messages = self.ask.call_args.args[1]
            self.assertIn("general conversation", messages[0]["content"])
            if "carrito.py" in task:
                self.assertIn("discount", messages[-1]["content"])
                self.assertIn("unique exact source", messages[0]["content"])
