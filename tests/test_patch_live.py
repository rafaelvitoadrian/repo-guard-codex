"""CSP-17. Tidak ada sesi penyedia yang diizinkan oleh suite ini."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "qualification/patch_live.py"


class PatchQualification(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name) / "result.json"

    def check(self, *args, code=0):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.output.parent)}
        if "--live" in args:
            env["PATH"] = str(self.output.parent)
        result = subprocess.run(
            [sys.executable, "-IB", SCRIPT, self.output, *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        self.assertEqual(result.returncode, code, result.stderr)

    def test_requires_both_approvals(self):
        for flags in (
            [],
            ["--budget", "250000"],
            ["--approve-sessions", "10"],
            ["--approve-sessions", "10", "--budget", "250001"],
        ):
            self.check("--live", *flags, code=2)
            self.assertFalse(self.output.exists())

    @unittest.skipUnless(
        os.getenv("RG_BWRAP_TESTS") and shutil.which("bwrap"), "Linux sandbox"
    )
    def test_synthetic_approval_and_rollback(self):
        self.check()
        evidence = json.loads(self.output.read_text())
        self.assertEqual(evidence["mode"], "SIMULATED")
        self.assertTrue(evidence["passed"] and evidence["independent"])
        self.assertEqual(evidence["sessions"], 10)
        self.assertTrue(evidence["rollback"] and evidence["tamper_detected"])
        self.assertTrue(evidence["original_preserved"])
        self.assertEqual(evidence["regressions"], [[1, 0], [1, 0]])

    @unittest.skipUnless(
        os.getenv("RG_BWRAP_TESTS") and shutil.which("bwrap"), "Linux sandbox"
    )
    def test_rejection_withholds_artifacts(self):
        self.check("--simulate-rejection")
        evidence = json.loads(self.output.read_text())
        self.assertEqual(evidence["mode"], "SIMULATED")
        self.assertTrue(evidence["passed"] and evidence["withheld"])
        self.assertEqual(evidence["sessions"], 7)
        self.assertNotIn("patch_sha256", evidence)

    def test_limits_require_official_evidence(self):
        from qualification.codex_access import classify

        for code, expected in (
            (401, "auth"),
            (403, "access"),
            (429, "quota"),
            (500, "unknown"),
        ):
            reply = {"error": {"message": f"HTTP {code} PRIVATE"}}
            self.assertEqual(classify(reply), expected)
        for msg in ("HTTP 500, request 401", "elapsed 429 ms"):
            self.assertEqual(classify({"error": {"message": msg}}), "unknown")
        for value in (None, {}, {"result": {"rateLimits": {}}}):
            self.assertEqual(classify(value), "unknown")
        limits = {"primary": {"usedPercent": 10}}
        reply = {"result": {"rateLimits": limits}}
        self.assertEqual(classify(reply), "unknown")
        reply["result"]["ordinaryUsageAllowed"] = False
        self.assertEqual(classify(reply), "access")
        reply["result"]["ordinaryUsageAllowed"] = True
        self.assertEqual(classify(reply), "ready")
        for snapshot, expected in (
            ({"spendControlReached": True}, "quota"),
            ({"spendControlReached": 0}, "unknown"),
            ({"individualLimit": {"remainingPercent": 0}}, "quota"),
            ({"individualLimit": {"remainingPercent": "50"}}, "unknown"),
            ({"rateLimitReachedType": "rate_limit_reached"}, "quota"),
        ):
            reply["result"]["rateLimitsByLimitId"] = {"codex": snapshot}
            self.assertEqual(classify(reply), expected)
        del reply["result"]["rateLimitsByLimitId"]
        for used, expected in (
            (100, "quota"),
            (True, "unknown"),
            (-1, "unknown"),
            ("1", "unknown"),
        ):
            limits["secondary"] = {"usedPercent": used}
            self.assertEqual(classify(reply), expected)

    def test_no_inference_if_remote_account_denied(self):
        from argparse import Namespace
        from unittest.mock import patch

        from qualification import patch_live

        result = {}
        with (
            patch.dict(os.environ, OPENAI_API_KEY="example", CODEX_API_KEY="example"),
            patch.object(
                patch_live,
                "prepare",
                return_value={
                    "revision": patch_live.REVISION,
                    "input_sha256": patch_live.REPORT,
                },
            ),
            patch.object(os, "chdir"),
            patch.object(patch_live.sandbox, "check"),
            patch.object(subprocess, "check_output", return_value="codex-cli 1.0"),
            patch.object(subprocess, "run") as command,
            patch.object(patch_live, "check_access", return_value="auth") as check,
        ):
            with self.assertRaisesRegex(ValueError, "Akses Codex"):
                patch_live.exercise(Namespace(live=True), self.output.parent, result)
            check.assert_called_once()
            self.assertNotIn("OPENAI_API_KEY", os.environ)
            self.assertNotIn("CODEX_API_KEY", os.environ)
            self.assertEqual(
                [c.args[0] for c in command.call_args_list],
                [["codex", "login", "status"]],
            )
        self.assertEqual(result["sessions"], 0)
        self.assertEqual(result["stage"], "access")
        self.assertEqual(result["access"], "auth")

    def test_failed_session_is_not_a_quota_denial(self):
        from qualification.patch_live import begin_stage, metrics

        empty = {}
        metrics({"panels": []}, empty)
        self.assertFalse(empty["independent"])
        self.assertIsNone(empty["tokens"])
        self.assertIsNone(empty["cached_input_tokens"])
        votes = [
            {"session": "PRIVATE", "state": "failed", "provider_error": "PRIVATE"},
            {"state": "cancelled", "provider_error": "budget"},
            {"state": "cancelled", "provider_error": "budget"},
        ]
        result = {}
        metrics(
            {
                "panels": [
                    {
                        "kind": "finding",
                        "votes": votes,
                        "result": "needs-review",
                        "started": 1,
                    }
                ]
            },
            result,
        )
        self.assertEqual(result["sessions"], 1)
        self.assertIsNone(result["panels"][0]["seconds"])
        self.assertEqual(result["failed_records"], 1)
        self.assertEqual(result["cancelled_records"], 2)
        self.assertEqual(result["failure_categories"], ["unknown"])
        self.assertIsNone(result["tokens"])
        self.assertNotIn("PRIVATE", json.dumps(result))
        result.update(sessions=3, tokens=123)
        begin_stage(result, "draft")
        self.assertIsNone(result["sessions"])
        self.assertIsNone(result["tokens"])

    def test_access_probe_never_starts_a_thread(self):
        import io
        from unittest.mock import patch

        from qualification import codex_access

        with patch.object(subprocess, "Popen") as start:
            proc = start.return_value.__enter__.return_value
            proc.stdin = io.StringIO()
            proc.stdout = io.StringIO(
                '{"id":1,"result":{}}\n{"method":"notification"}\n'
                '{"id":2,"error":{"message":"HTTP 401 Unauthorized PRIVATE"}}\n'
            )
            self.assertEqual(codex_access.check(), "auth")
            self.assertEqual(start.call_args.args[0], ["codex", "app-server"])
            methods = [
                json.loads(line)["method"]
                for line in proc.stdin.getvalue().splitlines()
            ]
            self.assertEqual(
                methods, ["initialize", "initialized", "account/rateLimits/read"]
            )
            proc.terminate.assert_called_once()
