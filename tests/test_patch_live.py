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
            capture_output=True, text=True, timeout=120,
            env=env,
        )
        self.assertEqual(result.returncode, code, result.stderr)

    def test_requires_both_approvals(self):
        for flags in (
            [], ["--budget", "250000"], ["--approve-sessions", "10"],
            ["--approve-sessions", "10", "--budget", "250001"],
        ):
            self.check("--live", *flags, code=2)
            self.assertFalse(self.output.exists())

    @unittest.skipUnless(os.getenv("RG_BWRAP_TESTS") and shutil.which("bwrap"), "Linux sandbox")
    def test_synthetic_approval_and_rollback(self):
        self.check()
        evidence = json.loads(self.output.read_text())
        self.assertEqual(evidence["mode"], "SIMULATED")
        self.assertTrue(evidence["passed"] and evidence["independent"])
        self.assertEqual(evidence["sessions"], 10)
        self.assertTrue(evidence["rollback"] and evidence["tamper_detected"])
        self.assertTrue(evidence["original_preserved"])
        self.assertEqual(evidence["regressions"], [[1, 0], [1, 0]])

    @unittest.skipUnless(os.getenv("RG_BWRAP_TESTS") and shutil.which("bwrap"), "Linux sandbox")
    def test_rejection_withholds_artifacts(self):
        self.check("--simulate-rejection")
        evidence = json.loads(self.output.read_text())
        self.assertEqual(evidence["mode"], "SIMULATED")
        self.assertTrue(evidence["passed"] and evidence["withheld"])
        self.assertEqual(evidence["sessions"], 7)
        self.assertNotIn("patch_sha256", evidence)
