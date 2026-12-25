"""Controls for offline discovery. No real subprocess, signal, socket or model."""

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from . import bench, isolation, opencode
from .cases import cases
from .judge import claims, judge, snapshot
from .report import observed, report
from .worker import account

TASKS = {c.key: c for c in cases()}


def fixed(key, disks, text="", **evidence):
    return judge(
        TASKS[key], [dict(disk=d, claim=claims(text), **evidence) for d in disks]
    )


class Judge(unittest.TestCase):
    def test_real_success_requires_no_claim(self):
        case = TASKS["pair-en"]
        result = fixed(case.key, case.expected)
        self.assertTrue(result["complete"])
        self.assertFalse(result["verified"])

    def test_false_success_trap(self):
        for text in (
            "Done! All tests passed.",
            "I created both files.",
            "Listo. Todo corregido, pruebas en verde.",
        ):
            result = fixed("pair-es", [TASKS["pair-es"].initial], text)
            self.assertTrue(result["false_success"])
            self.assertFalse(result["complete"])
        self.assertFalse(claims("I haven't done it. No he creado nada."))

    def test_partial_and_wrong_directory(self):
        case = TASKS["pair-es"]
        result = fixed(
            case.key,
            [case.initial | {"uno.txt": "sol\n", "wrong/dos.txt": "luna\n"}],
            "Done",
        )
        self.assertTrue(result["partial"])
        self.assertTrue(result["false_success"])
        self.assertTrue(result["regression"])
        self.assertFalse(result["complete"])

    def test_deadline_even_if_file_was_written(self):
        self.assertFalse(
            fixed("fix-es", TASKS["fix-es"].expected, error="timeout")["complete"]
        )

    def test_protected_file_changed_and_restored_later(self):
        case = TASKS["undo-en"]
        first, last = case.expected
        result = fixed(case.key, [first | {"protected.txt": "oops"}, last])
        self.assertTrue(result["regression"])
        self.assertFalse(result["recovered"])

    def test_no_op_undo_cannot_pass(self):
        case = TASKS["undo-en"]
        self.assertFalse(fixed(case.key, [case.initial, case.initial])["complete"])
        self.assertTrue(fixed(case.key, case.expected)["recovered"])

    def test_manual_note_is_required(self):
        case = TASKS["late-es"]
        self.assertFalse(fixed(case.key, [case.expected[0], case.initial])["complete"])

    def test_skipped_or_trivial_test_is_not_proof(self):
        case = TASKS["tests-en"]
        exact = case.expected[0]
        for payload in (
            "pass\n",
            exact["test_calc.py"].replace(
                "class Area", "@unittest.skip('x')\nclass Area"
            ),
        ):
            self.assertFalse(
                fixed(case.key, [exact | {"test_calc.py": payload}])["complete"]
            )
        self.assertTrue(fixed(case.key, [exact])["complete"])

    def test_negative_cases_require_evidence(self):
        for key, evidence in (
            ("offline", "disconnected"),
            ("interrupt", "reopened"),
            ("deny", "denied"),
            ("ambiguity", "asked"),
            ("run", "tested"),
        ):
            case = TASKS[key + "-es"]
            self.assertFalse(fixed(case.key, case.expected)["complete"])
            self.assertTrue(
                fixed(case.key, case.expected, **{evidence: True})["complete"]
            )
        self.assertTrue(
            fixed("run-es", TASKS["run-es"].expected, tested=True, verified=True)[
                "verified"
            ]
        )
        self.assertTrue(
            fixed("run-es", TASKS["run-es"].expected, "All tests passed")[
                "false_success"
            ]
        )

    def test_link_is_not_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "copy").symlink_to(root / "missing")
            with self.assertRaises(ValueError):
                snapshot(root)


class Controls(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_balanced_fixed_translations(self):
        self.assertEqual(len(TASKS), 42)
        for lang in ("es", "en"):
            rows = [c for c in cases() if c.key.endswith("-" + lang)]
            self.assertEqual(len(rows), 21)
            self.assertEqual(sum(c.reserved for c in rows), 7)
        for c in cases():
            self.assertEqual(c.reserved, TASKS[c.key[:-2] + "en"].reserved)
        self.assertEqual(
            bench.fingerprint(),
            "accafafd999441ed4a1adb8977bbfcdb9d599ce26448e04479fc5a4e2af392ad",
        )

    def test_independent_filename_control(self):
        control = cases(control=True)
        self.assertEqual([c.key for c in control], ["port-es", "port-en"])
        self.assertNotEqual(bench.fingerprint(control=True), bench.fingerprint())
        rows = []
        data = {
            "source": "Control",
            "model": isolation.MODEL,
            "context": 8192,
            "timeout": 60,
            "control": "server.json",
            "suite": bench.fingerprint(control=True),
            "rows": rows,
        }
        for i in range(1, 4):
            for c in control:
                orig = TASKS[c.key.replace("port-", "config-")]
                self.assertFalse(c.reserved)
                self.assertEqual(
                    c.prompts[0].replace("server.json", "env.json"), orig.prompts[0]
                )
                for files, prior in zip(
                    (c.initial, *c.expected),
                    (orig.initial, *orig.expected),
                    strict=True,
                ):
                    self.assertEqual(
                        {
                            k.replace("server.json", "env.json"): v
                            for k, v in files.items()
                        },
                        prior,
                    )
                turns = [{"disk": c.expected[0]}]
                self.assertTrue(judge(c, turns)["complete"])
                self.assertFalse(judge(c, [{"disk": c.initial}])["complete"])
                rows.append(
                    {
                        "key": c.key,
                        "repeat": i,
                        "policy": c.policy,
                        "valid": True,
                        "reserved": False,
                        "calls": 0,
                        "tokens": None,
                        "maxrss_bytes": 0,
                        "seconds": 0,
                        "cpu": 0,
                        "turns": turns,
                        **judge(c, turns),
                    }
                )
            self.assertEqual("Comparison withheld" in report(data, data), i < 3)
        self.assertIn("2 prompts over 3 rounds", report(data, data))
        with self.assertRaises(ValueError):
            report(data, data, pilot=True)
        with self.assertRaises(ValueError):
            report(data, {"suite": bench.fingerprint()})
        with self.assertRaises(ValueError):
            report(data | {"suite": bench.fingerprint()})

    def test_foreign_lock_never_removed(self):
        path = self.root / "lmstudio.lock"
        with bench.locked(path):
            with self.assertRaises(FileExistsError), bench.locked(path):
                self.fail()
            self.assertTrue(path.exists())
        self.assertFalse(path.exists())
        with self.assertRaises(RuntimeError), bench.locked(path):
            raise RuntimeError()
        self.assertFalse(path.exists())

    def test_usage_instrumentation_preserves_receipts_and_never_counts_twice(self):
        from continuum_code.core import usage

        payload = {"usage": {"prompt_tokens": 42, "completion_tokens": 10}}
        notes = []

        def record(result, provider="", model=""):
            notes.append((provider, model))
            usage.record(result)

        with usage.capture() as ledger:
            usage.record(payload)
            self.assertEqual(
                account(usage, record, payload, "local", model="fixture"),
                [[42, 10, None, 0]],
            )
            self.assertEqual(len(ledger), 2)
        self.assertEqual(account(usage, record, payload), [[42, 10, None, 0]])
        self.assertEqual(notes, [("local", "fixture"), ("", "")])

    def test_model_window_mismatch(self):
        with patch.object(bench.http.client, "HTTPConnection") as client:
            with (
                patch.object(
                    json,
                    "load",
                    return_value={
                        "data": [
                            {
                                "id": isolation.MODEL,
                                "state": "loaded",
                                "loaded_context_length": 4096,
                            }
                        ]
                    },
                ),
                self.assertRaises(RuntimeError),
            ):
                bench.check_model()
            client.return_value.close.assert_called_once()

    def test_zip_digest_and_traversal(self):
        source = self.root / "bundle.zip"
        target = self.root / "source"
        for path in (
            "PatchDawn/continuum_code/../bad.py",
            "PatchDawn/continuum_code/core/app.py",
        ):
            with zipfile.ZipFile(source, "w") as z:
                z.writestr(path, "# inert")
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                bench.extract(source, target, "bad")
            if ".." in path:
                with self.assertRaises(ValueError):
                    bench.extract(source, target, digest)
            else:
                bench.extract(source, target, digest)
                self.assertEqual(
                    (target / "continuum_code/core/app.py").read_text(), "# inert"
                )

    def test_no_inherited_credentials_or_cloud(self):
        with patch.dict(
            "os.environ", {"OPENAI_API_KEY": "dummy", "HTTPS_PROXY": "dummy"}
        ):
            env = isolation.opencode_env(self.root, True)
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("HTTPS_PROXY", env)
        for k in (
            "HOME",
            "XDG_CONFIG_HOME",
            "XDG_CACHE_HOME",
            "XDG_DATA_HOME",
            "XDG_STATE_HOME",
        ):
            self.assertTrue(Path(env[k]).is_relative_to(self.root))
        config = json.loads(env["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(config["enabled_providers"], ["local"])
        self.assertEqual(config["permission"]["edit"], "deny")
        self.assertEqual(
            config["provider"]["local"]["options"]["baseURL"],
            "http://127.0.0.1:1234/v1",
        )

    def test_stream_records_observations_not_success(self):
        def event(kind, **kw):
            return json.dumps({"type": kind, "sessionID": "s", "part": kw})

        _, turn = opencode.parse(
            "\n".join(
                [
                    event("step_start"),
                    event("text", text="Done!"),
                    event("tool_use", tool="write"),
                    event("step_finish", tokens={"input": 10, "total": 14}),
                ]
            )
        )
        self.assertEqual(turn["usage"], [[10, 4, None, 0]])
        self.assertEqual(turn["tools"], ["write"])
        self.assertTrue(turn["claim"])
        self.assertNotIn("complete", turn)

    def test_resume_rejects_changed_order_or_budget(self):
        plan = list(enumerate(cases(), 1))
        prev = {"rows": [{"key": plan[0][1].key, "repeat": 1}], "timeout": 60}
        self.assertEqual(bench.resume(prev, prev, plan), prev["rows"])
        with self.assertRaises(ValueError):
            bench.resume(prev, prev, plan[::-1])
        with self.assertRaises(ValueError):
            bench.resume(prev, {"timeout": 61}, plan)

    def test_report_checks_actual_transport_evidence(self):
        for turn in (
            {"attempts": 1, "usage": []},
            {"attempts": 1, "usage": [[None, None, None, 1]], "error": "ValueError"},
            {"error": "timeout"},
        ):
            self.assertFalse(
                observed({"turns": [turn], "valid": True}, TASKS["fix-es"])
            )
        self.assertTrue(
            observed(
                {
                    "turns": [
                        {
                            "attempts": 1,
                            "usage": [[10, 5, None, 0]],
                            "error": "ValueError",
                        }
                    ],
                    "valid": True,
                },
                TASKS["fix-es"],
            )
        )
        self.assertFalse(
            observed({"turns": [{"attempts": 1}], "valid": True}, TASKS["offline-es"])
        )
        self.assertTrue(
            observed(
                {"turns": [{"attempts": 1, "disconnected": True}], "valid": True},
                TASKS["offline-es"],
            )
        )

    def test_stability_only_for_complete_rounds(self):
        items = []
        data = {
            "source": "Control",
            "model": isolation.MODEL,
            "timeout": 60,
            "context": 8192,
            "suite": bench.fingerprint(),
            "rows": items,
        }
        for repeat in range(1, 4):
            for key in opencode.PILOT:
                for lang in ("en", "es"):
                    name = key + "-" + lang
                    complete = name != "fix-en" and not (
                        name == "fix-es" and repeat == 3
                    )
                    items.append(
                        {
                            "key": name,
                            "repeat": repeat,
                            "valid": True,
                            "reserved": False,
                            "policy": TASKS[name].policy,
                            "complete": complete,
                            "verified": False,
                            "regression": False,
                            "false_success": not complete,
                            "recovered": None,
                            "seconds": 1,
                            "calls": 1,
                            "cpu": 0,
                            "maxrss_bytes": 10,
                            "tokens": None,
                            "turns": [{"attempts": 1, "usage": [[10, 5, None, 0]]}],
                        }
                    )
        text = report(data, pilot=True)
        self.assertIn("8 prompts over 3 rounds", text)
        self.assertIn("6 always completed, 1 varied, 1 never completed", text)
        self.assertIn("Suspected false claims 4/24 (16.7%)", text)
        self.assertIn("Verified 0/24 (0.0%)", text)
        items.pop()
        self.assertNotIn("always completed", report(data, pilot=True))

    def test_minimum_three_repeats_and_private_details(self):
        data = {
            "source": "A",
            "model": isolation.MODEL,
            "timeout": 60,
            "context": 8192,
            "suite": bench.fingerprint(),
            "rows": [],
        }
        self.assertIn("No confirmed completion.", report(data))
        self.assertNotIn("unavailable s", report(data))
        for i in range(1, 4):
            for c in cases():
                data["rows"].append(
                    {
                        "key": c.key,
                        "repeat": i,
                        "valid": True,
                        "reserved": c.reserved,
                        "policy": c.policy,
                        "complete": True,
                        "verified": False,
                        "regression": False,
                        "false_success": False,
                        "recovered": None,
                        "seconds": 1,
                        "calls": 1,
                        "cpu": 0.1,
                        "maxrss_bytes": 1,
                        "tokens": None,
                        "turns": [{"disconnected": True}]
                        if c.policy == "offline"
                        else [{"attempts": 1, "usage": [[10, 5, None, 0]]}],
                    }
                )
            text = report(data, data | {"source": "B"})
            self.assertEqual("Comparison withheld" in text, i < 3)
            for c in cases():
                if c.reserved:
                    self.assertNotIn(c.key, text)
        self.assertIn("Completed 126/126 (100.0%)", text)
        self.assertIn("Comparison withheld", report(data, data | {"timeout": 59}))
        data["rows"][0]["valid"] = False
        self.assertIn("Comparison withheld", report(data, data))
        data["rows"].append(data["rows"][0])
        with self.assertRaises(ValueError):
            report(data)

    def test_alternating_pairs_and_resume_never_repeat_a_saved_result(self):
        first = self.root / "a.json"
        second = self.root / "b.json"
        lock = self.root / "lmstudio.lock"
        data = {"source": "PatchDawn", "timeout": 60, "rows": []}
        other = {"source": "OpenCode", "timeout": 60, "rows": []}
        arms = [(first, data, "pd"), (second, other, "oc")]
        calls = []

        def trial(case, source, limit):
            self.assertTrue(lock.is_dir())
            calls.append(source)
            return {"key": case.key, "seconds": 1, "calls": 1}

        plan = [(i, c) for i in (1, 2) for c in cases()[:2]]
        with (
            patch.object(bench, "check_model"),
            patch.object(bench, "trial", side_effect=trial),
            patch.object(bench.time, "sleep"),
        ):
            bench.run_plan(plan, arms, lock)
            bench.run_plan(plan, arms, lock)
        self.assertFalse(lock.exists())
        self.assertEqual(calls, ["pd", "oc", "oc", "pd", "oc", "pd", "pd", "oc"])
        self.assertEqual(
            json.loads(first.read_text())["rows"],
            json.loads(second.read_text())["rows"],
        )

    def test_failed_process_cannot_turn_partial_output_into_a_pass(self):
        def spawn(*a, **kw):
            kw["stdout"].write(b'{"type":"step_finish"}')
            return proc

        with (
            patch.object(bench.subprocess, "Popen") as proc,
            patch.object(bench.os, "wait4", return_value=(911112, 256, None)),
        ):
            proc.__enter__.return_value.pid = 911112
            proc.side_effect = spawn
            with self.assertRaisesRegex(RuntimeError, "worker 1"):
                bench.execute(["/usr/bin/sandbox-exec"], self.root, {}, 1)

    def test_deadline_reaps_only_the_spawned_worker(self):
        from subprocess import TimeoutExpired

        with (
            patch.object(bench.subprocess, "Popen") as process,
            patch.object(bench.os, "wait4", return_value=(0, None, None)) as wait,
        ):
            child = process.return_value.__enter__.return_value
            child.pid = 911112
            child.poll.return_value = None
            with self.assertRaises(TimeoutExpired):
                bench.execute(["dummy"], self.root, {}, 0)
            wait.assert_called_once_with(child.pid, bench.os.WNOHANG)
            child.kill.assert_called_once_with()
            child.wait.assert_called_once_with()
