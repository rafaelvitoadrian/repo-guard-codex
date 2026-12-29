"""Black-box integration tests. Each test has a private Git repository."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "plugins/repo-guard/skills/review-repo/scripts/guard.py"
REPORT = "reports/sample.json"


class Review(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.repo = Path(td.name) / "target"
        shutil.copytree(ROOT / "tests/fixture", self.repo)
        (self.repo / "test_policy.py.in").rename(self.repo / "test_policy.py")
        self.git("init", "-q")
        self.base = self.commit()
        self.report = self.repo / REPORT

    def proc(self, *args, code=0, data=None, env=None):
        proc = subprocess.run(
            args,
            check=False,
            cwd=self.repo,
            text=True,
            input=data,
            capture_output=True,
            env=env,
        )
        self.assertEqual(proc.returncode, code, (args, proc.stdout, proc.stderr))
        return proc.stdout

    def cli(self, *args, **opts):
        return self.proc(sys.executable, "-I", "-B", CLI, *args, **opts)

    def git(self, *args):
        return self.proc("git", *args)

    def commit(self):
        self.git("add", "sample.py", "POLICY.md", "test_policy.py", "reports")
        self.git(
            "-c",
            "user.name=Demo",
            "-c",
            "user.email=demo@example.org",
            "commit",
            "-qm",
            "snapshot",
        )
        return self.git("rev-parse", "HEAD").strip()

    def latest(self):
        return max((self.repo / ".git/repo-guard").glob("*/state.json"))

    def state(self):
        return json.loads(self.latest().read_text())

    def row(self):
        return self.state()["rows"][0]

    def votes(self, other="verifier", result="verified", revision=None, code=0):
        v = {"actor": "triage", "verdict": "verified", "evidence": "demo example"}
        doc = {
            "run": self.state()["id"],
            "revision": revision or self.base,
            "decisions": [
                {
                    "id": self.row()["id"],
                    "triage": v,
                    "verifier": dict(v, actor=other, verdict=result),
                }
            ],
        }
        (self.repo / "votes.json").write_text(json.dumps(doc))
        self.cli("decide", "latest", "votes.json", code=code)

    def test_storage_and_output(self):
        env = dict(os.environ, REPO_GUARD_HOME=str(self.repo.parent / "state"))
        self.cli("review", REPORT, env=env)
        self.assertIn("complete", self.cli("history", env=env))
        self.assertFalse((self.repo / ".git/repo-guard").exists())
        self.cli("ci", "--output", ".", code=2)
        self.assertFalse((self.repo / "REPORT.md").exists())
        (self.repo / ".repo-guard").symlink_to(
            self.repo.parent, target_is_directory=True
        )
        self.cli("ci", code=2)
        self.assertFalse((self.repo.parent / "ci").exists())

    def test_effort(self):
        for effort, state in [
            ("quick", "unchecked"),
            ("standard", "file-present"),
            ("deep", "line-present"),
        ]:
            self.cli("review", REPORT, "--effort", effort)
            self.assertEqual(self.row()["location_check"], state)
            self.assertEqual(self.row()["status"], "needs-review")
        self.assertEqual(self.cli("history").count("complete"), 3)
        self.assertIn("DEMO-RETENTION", self.cli("show", "latest"))

    def test_resume(self):
        for stage in ["file", "import", "locations"]:
            self.cli("review", REPORT, REPORT, "--pause-after", stage)
            self.assertNotEqual(self.state()["stage"], "complete")
            self.cli("resume", "latest")
            self.cli("resume", "latest")
            self.assertEqual(self.row()["count"], 2)
            self.assertEqual(len(self.state()["rows"]), 1)

    def test_changed_input_or_revision(self):
        self.cli("review", REPORT, "--pause-after", "import")
        saved = self.report.read_bytes()
        self.report.write_text("[]")
        self.commit()
        self.cli("resume", "latest", code=2)
        self.report.write_bytes(saved)
        self.cli("resume", "latest")
        self.assertEqual(self.state()["rev"], self.base)
        self.cli("show", "../outside", code=2)
        self.cli("review", REPORT, "--ref", "missing-ref", code=2)

    def test_sarif_and_privacy(self):
        sarif = {
            "runs": [
                {
                    "results": [
                        {
                            "ruleId": "<script>",
                            "level": "error",
                            "message": {"text": "SECRET-CANARY"},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"uri": "sample.py"},
                                        "region": {"startLine": 3},
                                    }
                                }
                            ],
                        }
                    ]
                }
            ]
        }
        self.report.write_text(json.dumps(sarif))
        self.cli("review", REPORT, "--effort", "deep")
        self.assertEqual(self.row()["severity"], "high")
        self.cli("export", "latest", "deliver")
        out = self.repo / "deliver"
        self.assertEqual(
            {p.name for p in out.iterdir()},
            {"index.html", "REPORT.md", "report.json", "findings.json"},
        )
        self.assertIn("&lt;script&gt;", (out / "index.html").read_text())
        self.assertNotIn("<script>", (out / "index.html").read_text())
        for f in out.iterdir():
            self.assertNotIn("SECRET-CANARY", f.read_text())
            self.assertNotIn(str(self.repo), f.read_text())
        self.cli("export", "latest", "deliver", code=2)

    def test_bad_input(self):
        for raw in [
            "bad",
            "{}",
            '{"runs":[{}]}',
            '[{"rule":"r","line":-1}]',
            '[{"rule":"x","path":"../a"}]',
            '[{"rule":"x","path":"/tmp/f"}]',
            '[{"rule":"x","severity":"arbitrary"}]',
        ]:
            self.report.write_text(raw)
            self.cli("review", REPORT, code=2)
        self.report.unlink()
        self.report.symlink_to(self.repo / "sample.py")
        self.cli("review", REPORT, code=2)

    def test_verifier_gates(self):
        self.cli("review", REPORT)
        self.votes(other="triage", code=2)
        self.votes(revision="bad", code=2)
        self.votes(result="unsupported")
        self.assertEqual(self.row()["status"], "needs-review")
        self.votes()
        self.assertEqual(self.row()["status"], "verified")
        self.cli("review", REPORT, "--effort", "quick")
        self.votes()
        self.assertEqual(self.row()["status"], "needs-review")

    def test_patch_cycle(self):
        self.cli("review", REPORT, "--effort", "deep")
        target = self.repo / "sample.py"
        old = target.read_text()
        self.proc(sys.executable, "-B", "-m", "unittest", "test_policy", code=1)
        target.write_text(old.replace("30", "7"))
        self.proc(sys.executable, "-B", "-m", "unittest", "test_policy")
        diff = self.git("diff")
        target.write_text(old)
        bundle = self.repo / "bundle"
        bundle.mkdir()
        (bundle / "SEC-001.patch").write_text(diff)
        combined = bundle / "ALL_SECURITY_FIXES.patch"
        combined.write_text(diff)
        cmd = ("patches", "latest", "--check", bundle, "--ids", self.row()["id"])
        self.cli(*cmd, code=2)
        self.votes()
        combined.write_text(diff.replace("+    return 7", "+    return 8"))
        self.cli(*cmd, code=2)
        combined.write_text(diff)
        count = self.git("count-objects")
        self.assertIn("PASS", self.cli(*cmd))
        self.assertEqual(count, self.git("count-objects"))
        self.assertIn("+    return 7", self.cli("patches", "latest", "--show"))
        self.cli("patches", "latest", "--mark", "rejected")
        self.cli("dashboard", data="1\np\naccepted\nq\n")
        self.assertEqual(self.state()["patch"]["decision"], "accepted")
        self.assertEqual(target.read_text(), old)
        self.assertEqual(self.git("diff", "--cached"), "")
        (self.latest().parent / "patches/SEC-001.patch").write_text("changed")
        self.assertIn("stale", self.cli("patches", "latest"))
        self.cli("patches", "latest", "--mark", "accepted", code=2)

    def test_dashboard(self):
        out = self.cli("dashboard", data=f"n\n{REPORT}\ndeep\nb\nq\n")
        self.assertIn("line-present", out)
        self.cli("review", REPORT, "--pause-after", "file")
        out = self.cli("dashboard", data="1\nr\nb\nd\n2\n1\n\nq\n")
        self.assertIn("added: 0", out)
        self.assertEqual(self.state()["stage"], "complete")

    def test_delta(self):
        self.cli("review", REPORT)
        first = self.state()["id"]
        self.report.write_text('[{"rule":"new"}]')
        self.cli("review", REPORT)
        out = self.cli("compare", first, "latest")
        self.assertIn("added: 1", out)
        self.assertIn("absent: 1", out)
        self.report.write_text('[{"rule":"new","severity":"high"}]')
        second = self.state()["id"]
        self.cli("review", REPORT)
        self.assertIn("updated: 1", self.cli("compare", second, "latest"))

    def test_pr_compare(self):
        self.report.write_text('[{"rule":"demo-pr","path":"sample.py","line":2}]')
        (self.repo / "sample.py").write_text("def retention_days():\n    return 7\n")
        head = self.commit()
        self.report.write_text("dirty checkout must not be used")
        out = self.repo / "summary.md"
        self.cli(
            "ci",
            "--head",
            head,
            "--base",
            self.base,
            "--require-reports",
            "--strict",
            env=dict(os.environ, GITHUB_STEP_SUMMARY=str(out)),
        )
        result = json.loads((self.repo / ".repo-guard/ci/report.json").read_text())
        self.assertEqual(len(result["delta"]["absent"]), 1)
        self.assertEqual(len(result["delta"]["added"]), 1)
        self.assertTrue(result["rows"][0]["changed"])
        self.assertNotIn("demo-pr", out.read_text())
        self.assertIn("Baru **1**", out.read_text())

    def test_ci_status(self):
        self.assertIn("Tidak ada laporan", self.cli("ci", "--reports-dir", "no"))
        self.cli("ci", "--reports-dir", "no", "--require-reports", code=2)
        self.report.write_text('[{"rule":"x","path":"sample.py","line":90}]')
        self.commit()
        self.assertIn("line-missing", self.cli("ci", "--strict", code=2))
        self.report.write_text("INVALID")
        self.commit()
        self.cli("ci", code=2)


if __name__ == "__main__":
    unittest.main()
