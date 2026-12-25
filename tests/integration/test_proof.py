"""Receipts come from the journal, the disk and the checks, never from the model."""

import hashlib
import json
import unittest
from unittest.mock import patch

from continuum_code.core import app, outcome, proof, witness
from continuum_code.memory.session_schema import home
from tests.integration.test_trust import SHOP, TEST, Project, new, reply

ROUND = {
    "file": "shop.py",
    "before": "    return sum(prices)",
    "after": "    return round(sum(prices), 2)",
}


class Base(Project):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(app, "web_ready", return_value=False))

    def ask(self, message, *replies, apply=True):
        self.replies = list(replies)
        said = self.type(message)
        if apply and self.s.pending():
            said += self.type("/apply")
        return said

    def body(self, number=None):
        return json.loads(proof.find(self.s.store, number)["body"])

    def count(self):
        return self.s.store.db.execute("SELECT count(*) FROM receipts").fetchone()[0]


class Contents(Base):
    def test_a_change_without_tests(self):
        said = self.ask("redondea el total", reply("Listo, todo perfecto.", ROUND))
        self.assertIn("Receipt 1 · /proof", said)
        body = self.body()
        self.assertEqual(body["request"], "redondea el total")
        self.assertEqual(body["state"], outcome.UNVERIFIED)
        self.assertEqual(body["levels"]["files"]["state"], outcome.GOOD)
        self.assertEqual(body["levels"]["runs"]["state"], outcome.NONE)
        self.assertEqual(body["levels"]["meaning"]["state"], outcome.NONE)
        (row,) = body["files"]
        text = self.text("shop.py")
        self.assertEqual(row["after"], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(row["before"], hashlib.sha256(SHOP.encode()).hexdigest())
        self.assertEqual((row["added"], row["removed"]), (1, 1))
        self.assertEqual(row["on_disk"], "as written")
        self.assertEqual(len(body["to_check"]), 2)
        # The words of the model are not evidence, so they are not here.
        self.assertNotIn("perfecto", json.dumps(body))
        self.assertNotIn("sum(prices)", json.dumps(body))

    def test_tests_that_cover_the_change_verify_it(self):
        (self.root / "test_shop.py").write_text(TEST)
        said = self.ask("redondea el total", reply("Hecho.", ROUND))
        self.assertIn("✓ 1 file written and read back · checks passed", said)
        body = self.body()
        self.assertEqual(body["state"], outcome.VERIFIED)
        self.assertEqual(body["checks"][-1]["count"], 1)
        self.assertEqual(body["levels"]["runs"]["state"], outcome.GOOD)
        self.assertEqual(
            body["to_check"], ["Only you can tell if it is what you wanted"]
        )

    def test_tests_that_do_not_reach_the_change_do_not_verify_it(self):
        (self.root / "test_shop.py").write_text(TEST)
        said = self.ask(
            "crea extra.py",
            reply("Hecho.", new("extra.py", "def a():\n    return 1\n")),
        )
        self.assertIn("● 1 file written and read back · checks passed, but 2 new", said)
        self.assertEqual(self.body()["state"], outcome.UNVERIFIED)

    def test_tests_say_nothing_about_a_text(self):
        (self.root / "test_shop.py").write_text(TEST)
        self.ask("crea notas.md", reply("Hecho.", new("notas.md", "hola\n")))
        body = self.body()
        self.assertEqual(body["state"], outcome.UNVERIFIED)
        self.assertIn("nothing to run", body["levels"]["runs"]["why"])

    def test_tests_that_the_ai_wrote_now_do_not_verify_its_code(self):
        said = self.ask(
            "crea pruebas para shop.py", reply("Hecho.", new("test_shop.py", TEST))
        )
        self.assertIn("the AI wrote tests of them now", said)
        self.assertEqual(self.body()["state"], outcome.UNVERIFIED)

    def test_a_missing_file_and_a_false_claim(self):
        said = self.ask(
            "crea a.py y b.py",
            reply("He creado a.py y b.py y las pruebas pasan.", new("a.py", "x = 1\n")),
            reply("Listo."),
            reply("Listo."),
        )
        self.assertIn("▲ The AI says it made b.py. There is no such file.", said)
        self.assertIn("▲ The AI says it tried this. Nothing ran it.", said)
        body = self.body(1)
        self.assertEqual(body["missing"], ["b.py"])
        self.assertEqual(len(body["false_claims"]), 2)
        self.assertEqual(body["state"], outcome.PARTIAL)

    def test_a_file_with_a_syntax_error_is_not_fine(self):
        level = outcome.levels({"a.json": "{"}, {"a.json": "1"}, [], [], None, None)
        self.assertEqual(level["files"].state, outcome.BAD)
        self.assertIn("syntax error in line 1", level["files"].why)
        gone = outcome.levels({"a.json": None}, {"a.json": None}, [], [], None, None)
        self.assertEqual(gone["files"].state, outcome.GOOD)

    def test_undo_and_move_are_judged_by_the_program(self):
        self.ask("redondea el total", reply("Hecho.", ROUND))
        for line, command in (("deshaz eso", "/undo"), ("rehaz el cambio", "/redo")):
            self.type(line)
            body = self.body()
            self.assertEqual((body["command"], body["request"]), (command, line))
            self.assertEqual(body["levels"]["meaning"]["state"], outcome.GOOD)
            self.assertEqual(body["state"], outcome.VERIFIED)
        self.type("/move shop.py store.py")
        moved = [row for row in self.body()["files"] if row.get("moved_from")]
        self.assertEqual(moved[0]["moved_from"], "shop.py")
        self.assertIn("store.py · moved from shop.py", self.type("/proof"))

    def test_running_a_file(self):
        self.shop.write_text("raise SystemExit(3)\n")
        self.type("/run shop.py")
        body = self.body()
        self.assertEqual(body["state"], outcome.FAILED)
        self.assertIn("exit status 3", body["runs"][0]["detail"])
        self.assertEqual(body["levels"], {})

    def test_the_answers_of_the_person(self):
        with (
            patch.object(app, "yes", self.real_yes),
            patch.object(app.view, "approval", return_value="n"),
        ):
            self.replies = [reply("Hecho.", ROUND)]
            self.type("redondea el total")
        body = self.body()
        self.assertEqual(body["state"], outcome.WAITING)
        self.assertFalse(body["answers"][-1]["yes"])
        self.assertEqual(body["waiting"], ["shop.py"])
        self.type("/apply")
        self.assertEqual(self.body()["request"], "redondea el total")
        self.assertEqual(self.body()["task"], body["task"])

    def test_the_calls_to_the_model(self):
        with witness.watch() as notes:
            for number in (5, None):
                witness.note(
                    "calls", provider="P", model="m", received=number, generated=2
                )
        self.assertEqual(
            proof._calls(notes),
            [
                {
                    "provider": "P",
                    "model": "m",
                    "calls": 2,
                    "received": 5,
                    "generated": 4,
                }
            ],
        )

    def test_looking_makes_no_receipt(self):
        self.replies = [reply("Es una tienda.")]
        for line in ("/files", "/timeline", "explica el proyecto", "/proof list x"):
            try:
                self.type(line)
            except ValueError:
                pass
        self.assertEqual(self.count(), 0)
        with self.assertRaisesRegex(ValueError, "No receipts yet"):
            self.type("/proof")


Base.real_yes = staticmethod(app.yes)


class Privacy(Base):
    KEY = "sk-" + "a1B2c3D4" * 6

    def test_no_keys_and_no_folders_of_this_computer(self):
        self.ask(
            f"redondea el total en {self.root}/shop.py con {self.KEY}",
            reply("Hecho.", ROUND),
        )
        text = proof.find(self.s.store)["body"]
        self.assertNotIn(self.KEY, text)
        self.assertNotIn(str(self.root), text)
        self.assertIn("PROJECT/shop.py", text)

    def test_a_receipt_that_could_hold_a_key_is_not_saved(self):
        with patch.object(proof, "_plain", side_effect=lambda s, text, size=0: text):
            said = self.ask(f"redondea el total {self.KEY}", reply("Hecho.", ROUND))
        self.assertIn("Receipt not saved", said)
        self.assertIn("round", self.text("shop.py"))
        self.assertEqual(self.count(), 0)

    def test_a_problem_with_the_receipt_never_stops_the_work(self):
        with patch.object(proof, "_body", side_effect=RuntimeError("broken")):
            said = self.ask("redondea el total", reply("Hecho.", ROUND))
        self.assertIn("Receipt not saved · broken", said)
        self.assertIn("round", self.text("shop.py"))


class Verify(Base):
    def setUp(self):
        super().setUp()
        self.ask("redondea el total", reply("Hecho.", ROUND))
        self.ask("crea notas.md", reply("Hecho.", new("notas.md", "hola\n")))

    def test_intact(self):
        said = self.type("/proof check")
        self.assertIn("✓ The receipt is as it was saved", said)
        self.assertIn("✓ It follows receipt 1", said)
        self.assertIn("exactly the ones in this receipt", said)

    def test_a_changed_receipt_is_noticed(self):
        body = self.body(1)
        body["state"] = outcome.VERIFIED
        with self.s.store.db:
            self.s.store.db.execute(
                "UPDATE receipts SET body=? WHERE id=1", (json.dumps(body),)
            )
        said = self.type("/proof check 1")
        self.assertIn("× The receipt was changed after it was saved", said)
        self.assertNotIn("exactly the ones", said)

    def test_who_changed_the_file_later(self):
        self.shop.write_text("x = 1\n")
        self.assertIn("changed outside PatchDawn", self.type("/proof check 1"))
        self.type("/undo")
        self.assertIn("PatchDawn changed it later", self.type("/proof check 2"))

    def test_removing_one_leaves_the_rest_and_the_files(self):
        self.answer = False
        self.type("/proof forget 1")
        self.assertEqual(self.count(), 2)
        self.answer = True
        self.type("/proof forget 1")
        self.assertIn("no longer here", self.type("/proof check 2"))
        self.assertIn("round", self.text("shop.py"))
        self.type("/proof forget all")
        self.assertEqual(self.count(), 0)
        self.ask("crea otra.md", reply("Hecho.", new("otra.md", "x\n")))
        # A number that was exported once never means another receipt.
        self.assertEqual(proof.find(self.s.store)["id"], 3)

    def test_only_the_newest_are_kept(self):
        with patch.object(proof, "KEEP", 1):
            self.ask("crea otra.md", reply("Hecho.", new("otra.md", "x\n")))
        self.assertEqual(self.count(), 1)

    def test_the_moment_before_it(self):
        said = self.type("/proof 2")
        self.assertIn("/restore 1 returns your files to before this", said)
        self.type("/restore 1")
        self.assertIsNone(self.text("notas.md"))
        self.assertIn("round", self.text("shop.py"))


class Export(Verify):
    def saved(self, line):
        self.type(line)
        (path,) = home().glob("review-receipt-*")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return path

    def test_json_can_be_checked_without_patchdawn(self):
        path = self.saved("/proof export 1 json")
        data = json.loads(path.read_text())
        # The recipe of docs/reference.md, written here on its own.
        text = json.dumps(
            data["body"], sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), data["digest"])
        self.assertEqual(data["receipt"], 1)

    def test_markdown_cannot_be_used_to_add_links(self):
        self.ask(
            "crea x.md con [aquí](http://a.example) `y` <img src=x>",
            reply("Hecho.", new("x.md", "x\n")),
        )
        text = self.saved("/proof export").read_text()
        line = next(x for x in text.splitlines() if "aquí" in x)
        self.assertTrue(line.startswith("- `") and line.endswith("`"))
        self.assertEqual(line.count("`"), 2)
        self.assertIn("None comes from what the AI said", text)

    def test_no_saves_nothing(self):
        self.answer = False
        self.type("/proof export 1")
        self.assertEqual(list(home().glob("review-receipt-*")), [])

    def test_wrong_words(self):
        for line in ("export a", "export 1 2", "check x", "forget 0", "nada", "1 2"):
            with self.subTest(line), self.assertRaises(ValueError):
                self.type("/proof " + line)
        with self.assertRaisesRegex(ValueError, "no receipt with that number"):
            self.type("/proof 99")


if __name__ == "__main__":
    unittest.main()
