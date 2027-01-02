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
            "revision": revision or self.state()["rev"],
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

    def test_fingerprint_move(self):
        self.cli("review", REPORT)
        first = self.row()["id"]
        f = self.repo / "sample.py"
        f.write_text("# header\n" + f.read_text())
        self.report.write_text(
            self.report.read_text().replace('"line": 3', '"line": 4')
        )
        self.commit()
        self.cli("review", REPORT, "--effort", "deep")
        self.assertEqual(self.row()["id"], first)
        self.assertEqual(self.row()["line"], 4)
        self.cli("export", "latest", "out")
        data = json.loads((self.repo / "out/results.sarif").read_text())
        self.assertEqual(data["version"], "2.1.0")
        self.assertEqual(
            data["runs"][0]["results"][0]["partialFingerprints"]["repoGuard/v1"], first
        )
        self.assertEqual(
            json.loads((self.repo / "out/findings.jsonl").read_text())["fingerprint"],
            first,
        )
        self.cli("review", "out/results.sarif")
        self.assertEqual(first, self.row()["id"])

    def test_context_map_and_redaction(self):
        ctx = self.repo / "context.json"
        obj = {
            "environment": "local",
            "facts": {"days": 30},
            "requires": {"DEMO-RETENTION": {"days": 7}},
            "components": {"<sample>": ["log"]},
        }
        ctx.write_text(json.dumps(obj))
        self.cli("context", "--set", ctx)
        self.cli("review", REPORT)
        self.assertEqual("mismatch", self.row()["deployment"])
        view = Path(self.cli("map").strip()).read_text()
        self.assertIn("&lt;sample&gt;", view)
        self.assertIn("<details>", view)
        self.assertIn("sample.py", view)
        self.cli("context", "--clear")
        self.assertEqual(self.state()["context"]["environment"], "local")
        obj["notes"] = "password=SUPERPRIVATE"
        ctx.write_text(json.dumps(obj))
        self.cli("context", "--set", ctx, code=2)
        self.report.write_text(
            '[{"rule":"token=SUPERPRIVATE","path":"sample.py","line":3}]'
        )
        self.cli("review", REPORT)
        self.assertEqual(self.row()["deployment"], "unknown")
        self.cli("export", "latest", "public")
        for f in (self.repo / "public").iterdir():
            self.assertNotIn("SUPERPRIVATE", f.read_text())
            if f.name == ".gitignore":
                self.assertEqual(f.read_text(), "*\n")
            elif f.name not in {
                "COVERAGE.md",
                "PATCH_STATUS.md",
                "PRECONDITIONS.md",
                "audit.json",
                "integrity.json",
                "VERIFIED.md",
                "verified.sarif",
                "verified.json","verified.jsonl",
                "patches.jsonl",
            }:
                self.assertIn("REDACTED", f.read_text())

    def test_panel_sessions(self):
        # Deliberately simulate the JSONL boundary without account access.
        fake = self.repo / "codex"
        fake.write_text("""#!/usr/bin/env python3
import json, os, sys, uuid
q=sys.stdin.read()
assert 'SECRET-CANARY' not in q
if 'authentication-failure' in q:
    print(json.dumps({'type':'error','message':'sign in again'}))
    sys.exit(1)
role=q.split('.')[0]
vote='approve' if 'reviewer' in role and 'evidence-reviewer' not in role else 'verified'
if 'independent' in role and 'split request' in q:
    vote='unsupported'
if 'scope' in role and 'reject request' in q:
    vote='reject'
print(json.dumps({'type':'thread.started','thread_id':str(uuid.uuid4())}))
print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps({'verdict':vote,'evidence':'password=SECRET-CANARY'})}}))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':12,'output_tokens':3}}))
""")
        fake.chmod(0o700)
        env = dict(os.environ, PATH=str(self.repo) + os.pathsep + os.environ["PATH"])
        self.cli("review", REPORT, "--effort", "deep")
        fid = self.row()["id"]
        (self.repo / "evidence").write_text("password=SECRET-CANARY")
        cmd = ("panel", "latest", fid, "--evidence", "evidence")
        self.assertNotIn("SECRET-CANARY", self.cli(*cmd))
        self.assertNotIn("panels", self.state())
        (self.repo / "evidence").write_text("authentication-failure")
        self.cli(*cmd, "--send", env=env, code=2)
        self.assertEqual(self.row()["status"], "needs-review")
        self.assertIn("authentication failed", self.cli("live", "--once"))
        (self.repo / "evidence").write_text("split request")
        self.cli(*cmd, "--send", env=env)
        (self.repo / "evidence").write_text("password=SECRET-CANARY")
        self.assertEqual(self.row()["status"], "needs-review")
        self.cli(*cmd, "--send", env=env)
        self.assertEqual(self.row()["status"], "verified")
        self.assertEqual(len(self.row()["reviews"]), 3)
        self.assertEqual(self.row()["rigor"], 100)
        self.assertEqual(self.row()["confidence"], "high")
        self.assertTrue(self.state()["panels"][-1]["timeline"])
        live = self.cli("live", "latest", "--once")
        self.assertIn("Token tercatat 90", live)
        self.assertNotIn("SECRET-CANARY", live)
        source = self.repo / "sample.py"
        old = source.read_text()
        source.write_text(old.replace("30", "7"))
        diff = self.git("diff")
        source.write_text(old)
        for f in ("SEC-001.patch", "ALL_SECURITY_FIXES.patch"):
            (self.repo / f).write_text(diff)
        self.cli("patches", "latest", "--check", ".", "--ids", fid)
        pcmd = ("panel", "latest", "patch", "--evidence", "evidence", "--send")
        (self.repo / "evidence").write_text("reject request")
        self.cli(*pcmd, env=env)
        (self.repo / "evidence").write_text("test results")
        self.assertEqual(self.state()["patch"]["panel"], "reject")
        self.cli("patches", "latest", "--mark", "accepted", code=2)
        self.cli(*pcmd, env=env)
        self.assertEqual(self.state()["patch"]["panel"], "approve")
        self.assertEqual(self.state()["patch"]["decision"], "pending")

        self.cli("patches", "latest", "--mark", "accepted")
        self.assertEqual(self.state()["patch"]["decision"], "accepted")
        state = self.state()
        state["panels"][-1]["binding"] = "invalid"
        self.latest().write_text(json.dumps(state))
        self.cli("patches", "latest", "--mark", "accepted", code=2)

        self.assertIn("pending", self.cli("patches", "latest"))

    def test_policy_inline(self):
        self.cli("ci", "--fail-on", "low", code=3)
        self.cli("ci", "--fail-on", "medium")
        (self.repo / "sample.py").write_text("def retention_days():\n    return 4\n")
        self.report.write_text('[{"rule":"example","path":"sample.py","line":2}]')
        head = self.commit()
        helper = self.repo / "gh"
        helper.write_text("""#!/usr/bin/env python3
import sys,os,json
if '--method' in sys.argv:
    open('payload','w').write(sys.stdin.read())
elif '--paginate' in sys.argv:
    pass
elif sys.argv[-1]=='.head.sha':
    print(os.environ['TEST_HEAD'])
else:
    print(json.dumps([os.environ['TEST_BASE'],os.environ['TEST_HEAD'],'open']))
""")
        helper.chmod(0o700)
        env = dict(
            os.environ,
            PATH=str(self.repo) + os.pathsep + os.environ["PATH"],
            TEST_BASE=self.base,
            TEST_HEAD=head,
        )
        self.cli("pr", "4", "--inline", env=env)
        self.assertFalse((self.repo / "payload").exists())
        plan = next((self.repo / ".repo-guard").rglob("inline.json"))
        self.assertEqual(json.loads(plan.read_text())[0]["line"], 2)
        self.cli("pr", "4", "--publish", env=env)
        self.assertEqual(
            json.loads((self.repo / "payload").read_text())["commit_id"], head
        )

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
            {
                "index.html",
                "REPORT.md",
                "report.json",
                "findings.json",
                "findings.jsonl",
                "results.sarif",
                ".gitignore",
                "PRECONDITIONS.md",
                "TRIAGE.md",
                "COVERAGE.md",
                "PATCH_STATUS.md",
                "audit.json",
                "integrity.json",
                "VERIFIED.md",
                "verified.sarif",
                "verified.json","verified.jsonl",
                "patches.jsonl",
            },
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
        self.cli("patches", "latest", "--mark", "accepted", code=2)
        self.assertEqual(self.state()["patch"]["decision"], "rejected")
        self.assertEqual(target.read_text(), old)
        self.assertEqual(self.git("diff", "--cached"), "")
        (self.latest().parent / "patches/SEC-001.patch").write_text("changed")
        self.assertIn("stale", self.cli("patches", "latest"))
        self.cli("patches", "latest", "--mark", "accepted", code=2)

    def test_batch_sends_only_matching_evidence(self):
        self.report.write_text(
            json.dumps(
                [
                    {"path": "sample.py", "line": 3, "rule": rule}
                    for rule in ("a", "b", "c")
                ]
            )
        )
        self.cli("review", REPORT, "--effort", "deep")
        for r in self.state()["rows"][:2]:
            (self.repo / (r["id"] + ".txt")).write_text("policy demo")
        fake = self.repo / "codex"
        fake.write_text("""#!/usr/bin/env python3
import json,sys,uuid
assert "policy demo" in sys.stdin.read()
print(json.dumps({"type":"thread.started","thread_id":str(uuid.uuid4())}))
print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":json.dumps({"verdict":"verified","evidence":"example"})}}))
print(json.dumps({"type":"turn.completed","usage":{"input_tokens":13,"output_tokens":4}}))
""")
        fake.chmod(0o700)
        env = dict(os.environ, PATH=str(self.repo) + os.pathsep + os.environ["PATH"])
        self.cli(
            "batch",
            "latest",
            "--evidence-dir",
            ".",
            "--send",
            "--budget",
            "30000",
            "--input-rate",
            "1",
            "--output-rate",
            "3",
            env=env,
        )
        state = self.state()
        self.assertEqual(len(state["panels"]), 2)
        self.assertEqual(state["coverage"]["decided"], 2)
        self.assertEqual(state["rows"][2]["status"], "needs-review")
        self.assertAlmostEqual(state["panels"][0]["estimated_usd"], 0.000075)

    @unittest.skipIf(os.name == "nt", "POSIX advisory lock")
    def test_concurrent_writer(self):
        import fcntl

        self.cli("review", REPORT)
        with (self.latest().parent / "writer.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.votes(code=2)
            self.assertIn("needs-review", self.cli("show", "latest"))
        self.votes()

    def test_regression_history(self):
        self.cli("review", REPORT, "--effort", "deep")
        self.votes()
        src = self.repo / "sample.py"
        original = src.read_text()
        src.write_text(original.replace("30", "7"))
        patch = self.git("diff")
        src.write_text(original)
        for name in ("SEC-001.patch", "ALL_SECURITY_FIXES.patch"):
            (self.repo / name).write_text(patch)
        self.cli("patches", "latest", "--check", ".", "--ids", self.row()["id"])
        cmd = (
            "regress",
            "latest",
            "--",
            sys.executable,
            "-B",
            "-m",
            "unittest",
            "test_policy",
        )
        self.cli(*cmd)
        result = self.state()["patch"]["regressions"][-1]
        self.assertEqual((result["before"], result["after"]), (1, 0))
        self.assertEqual(src.read_text(), original)
        self.assertEqual(self.git("diff"), "")
        self.cli("export", "latest", "out")
        self.assertIn(
            "sebelum 1 · sesudah 0", (self.repo / "out/PATCH_INDEX.md").read_text()
        )
        self.assertIn(self.row()["id"], (self.repo / "out/SEC-001.md").read_text())
        self.cli(
            "regress",
            "latest",
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(2)",
            code=2,
        )
        self.assertEqual(self.state()["patch"]["regressions"][-1]["after"], 2)
        self.assertEqual(self.state()["patch"]["panel"], "needs-review")

    def test_recheck_and_batch(self):
        self.cli("review", REPORT, "--effort", "deep")
        self.votes()
        old = self.state()
        self.assertEqual(self.row()["rigor"], 80)
        self.assertEqual(self.row()["confidence"], "medium")
        self.cli("gate", "latest", "--fail-on", "low", "--min-confidence", "high")
        self.cli(
            "gate", "latest", "--fail-on", "low", "--min-confidence", "medium", code=3
        )
        path = self.repo / "sample.py"
        path.write_text("# moved\n" + path.read_text())
        self.report.write_text(
            self.report.read_text().replace('"line": 3', '"line": 4')
        )
        self.commit()
        self.cli("review", REPORT, "--effort", "deep")
        self.assertEqual(self.state()["reverification"]["baseline"], old["id"])
        self.assertTrue(self.row()["recheck"]["pending"])
        self.assertEqual(self.row()["status"], "needs-review")
        self.assertNotIn("reviews", self.row())
        cmd = ("batch", "latest", "--evidence-dir", ".", "--recheck")
        self.cli(*cmd, code=2)
        (self.repo / (self.row()["id"] + ".txt")).write_text("password=SECRET-CANARY")
        preview = self.cli(*cmd)
        self.assertNotIn("SECRET-CANARY", preview)
        self.assertIn("Preview only", preview)
        self.cli(*cmd, "--budget", "8", "--send", code=2)
        self.assertNotIn("panels", self.state())
        self.votes()
        self.assertFalse(self.row()["recheck"]["pending"])

    def test_consolidation_gate(self):
        obj = {
            "path": "sample.py",
            "line": 3,
            "rule": "a",
            "root_cause": "demo-cause",
            "severity": "critical",
            "confidence": "low",
        }
        self.report.write_text(json.dumps([obj, dict(obj, rule="b")]))
        self.commit()
        self.cli("review", REPORT, REPORT, "--effort", "deep")
        groups = self.state()["cause_groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(next(iter(groups.values()))), 2)
        self.assertEqual(self.row()["count"], 2)
        self.assertEqual(
            self.state()["coverage"],
            {"located": 2, "total": 2, "reviewed": 0, "decided": 0},
        )
        self.assertNotIn("demo-cause", self.latest().read_text())
        self.votes()
        self.assertEqual(self.row()["assessed_severity"], "high")
        self.assertEqual(self.row()["severity"], "critical")
        self.cli("ci", "--fail-on", "high", code=3)
        self.cli("ci", "--fail-on", "high", "--min-confidence", "medium")
        del obj["confidence"]
        self.report.write_text(json.dumps([obj]))
        self.commit()
        self.cli("ci", "--fail-on", "high", "--min-confidence", "high", code=3)

    def test_context_discovery(self):
        self.assertIn("POLICY.md", self.cli("discover"))
        answers = "test\nretention\nservice\napp\nlog, db\n" + ("\n" * 6)
        self.assertIn("STRIDE", self.cli("interview", data=answers))
        self.assertEqual(json.loads(self.cli("context")), {})
        self.cli("interview", "--save", data=answers)
        self.cli("review", REPORT)
        self.assertEqual(self.state()["context"]["components"]["app"], ["log", "db"])
        self.assertIn("POLICY.md", self.state()["discovery"]["documents"])
        self.assertTrue((self.latest().parents[1] / "THREAT_MODEL.md").exists())
        self.cli(
            "interview",
            "--save",
            data=answers.replace("retention", "token=SECRET-CANARY"),
            code=2,
        )
        self.assertNotIn("SECRET-CANARY", self.cli("context"))

    def test_5_triage_context(self):
        self.cli("triage", "reports", "--choose", data="1\n1\n")
        self.assertEqual(self.state()["scope"]["folders"], ["/"])
        fid = self.row()["id"]
        (self.repo / "sample.py").write_text("not the reviewed revision")
        out = self.cli("panel", "latest", fid, "--source")
        self.assertIn("return 30", out)
        self.assertNotIn("not the reviewed revision", out)
        self.assertIn("POLICY.md", out)
        self.assertNotIn("panels", self.state())
        self.assertEqual(json.loads(self.cli("session"))["coverage"]["total"], 1)
        self.cli("triage", "reports", "--scope", "reports")
        self.assertFalse(self.state()["rows"])
        self.assertIn(
            "outside selected scope",
            (self.latest().parent / "report/COVERAGE.md").read_text(),
        )
        self.cli("review", REPORT, "--doc", "../oops", code=2)

    def test_5_revisit(self):
        self.cli("triage", REPORT)
        self.votes()
        fid = self.row()["id"]
        self.report.write_text("[]")
        self.commit()
        self.cli("triage", REPORT, "--revisit", "latest")
        self.assertEqual(self.state()["restored_ids"], [fid])
        self.assertEqual(self.row()["status"], "needs-review")
        self.assertTrue(self.row()["recheck"]["pending"])
        preview = self.cli(
            "batch",
            "latest",
            "--source",
            "--recheck",
            "--input-rate",
            "1",
            "--output-rate",
            "4",
        )
        self.assertIn("ETA unknown", preview)
        self.assertNotIn("USD unknown", preview)

    def test_5_ratings_and_suppression(self):
        vector = "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"
        self.report.write_text(
            json.dumps(
                [
                    {
                        "rule": "demo",
                        "path": "sample.py",
                        "line": 3,
                        "severity": "critical",
                        "cvss_vector": vector,
                    }
                ]
            )
        )
        self.cli("triage", REPORT)
        self.assertEqual(self.row()["cvss4"]["vector"], vector)
        if "score" in self.row()["cvss4"]:
            self.assertEqual(self.row()["cvss4"]["score"], 9.3)
        self.votes()
        doc = json.loads((self.repo / "votes.json").read_text())
        item = doc["decisions"][0]
        item["triage"]["severity"] = "critical"
        item["verifier"]["severity"] = "low"
        (self.repo / "votes.json").write_text(json.dumps(doc))
        self.cli("decide", "latest", "votes.json")
        self.assertEqual(self.row()["assessed_severity"], "low")
        for role in ("triage", "verifier"):
            item[role]["verdict"] = "unsupported"
        (self.repo / "votes.json").write_text(json.dumps(doc))
        self.cli("decide", "latest", "votes.json")
        out = self.latest().parent / "report"
        sarif = json.loads((out / "results.sarif").read_text())
        self.assertEqual(
            sarif["runs"][0]["results"][0]["suppressions"][0]["kind"], "external"
        )
        self.assertEqual(self.row()["status"], "unsupported")
        self.cli("draft", "latest", "--evidence", "POLICY.md", code=2)
        self.assertFalse(list(self.latest().parent.rglob("*.patch")))
        self.assertIn(self.row()["id"], (out / "PRECONDITIONS.md").read_text())

    def test_5_resume_roles(self):
        fake = self.repo / "codex"
        fake.write_text("""#!/usr/bin/env python3
import json,sys,uuid,pathlib
role=sys.stdin.read().split('.')[0]
marker=pathlib.Path(__file__).with_name('attempted')
if 'independent-verifier' in role and not marker.exists():
    marker.touch()
    sys.exit(1)
print(json.dumps({'type':'thread.started','thread_id':str(uuid.uuid4())}))
print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps({'verdict':'verified','severity':'low','evidence':'reviewed policy demo'})}}))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':12,'output_tokens':2}}))
""")
        fake.chmod(0o700)
        env = dict(os.environ, PATH=str(self.repo) + os.pathsep + os.environ["PATH"])
        self.cli("triage", REPORT)
        cmd = ["panel", "latest", self.row()["id"], "--source", "--send"]
        self.cli(*cmd, env=env, code=2)
        self.cli(*cmd, "--resume-agents", "--model", "changed", env=env, code=2)
        self.cli(*cmd, "--resume-agents", env=env)
        self.assertEqual(sum(bool(v.get("reused")) for v in self.row()["reviews"]), 2)
        self.assertEqual(self.row()["status"], "verified")

    def test_5_proposal_and_behavior(self):
        self.cli("triage", REPORT)
        self.votes()
        fid = self.row()["id"]
        cmd = ["suggest-patches", "latest", "--edits", "."]
        self.cli(*cmd, code=2)
        self.assertIn(
            "No replacement",
            (self.latest().parent / "report/PATCH_STATUS.md").read_text(),
        )
        text = (self.repo / "sample.py").read_text()
        (self.repo / (fid + ".txt")).write_text(text.replace("30", "7"))
        self.cli(*cmd)
        self.cli(
            "regress",
            "--each",
            "--behavior",
            "latest",
            "--",
            sys.executable,
            "-B",
            "-c",
            "import sample;print(sample.retention_days())",
            code=2,
        )
        results = self.state()["patch"]["regressions"]
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["part"], "SEC-001.patch")
        self.assertEqual(results[-1]["behavior"], "changed")
        self.cli(
            "patches", "latest", "--mark", "rejected", "--reason", "policy exception"
        )
        self.assertIn(
            "policy exception",
            (self.latest().parent / "report/PATCH_STATUS.md").read_text(),
        )
        self.assertEqual(text, (self.repo / "sample.py").read_text())

    def test_5_prior_gate(self):
        self.report.write_text("[]")
        self.commit()
        self.cli("ci", "--prior-head", self.base, "--fail-on", "low", code=3)
        out = self.repo / ".repo-guard/ci/audit.json"
        data = json.loads(out.read_text())
        self.assertEqual(len(data["tracking"]["held"]), 1)
        self.assertEqual(data["ci"]["exit_code"], 3)
        (self.repo / "sample.py").write_text("different\n")
        self.commit()
        self.cli("ci", "--prior-head", self.base, "--fail-on", "low")
        self.assertEqual(
            len(json.loads(out.read_text())["tracking"]["changed_requires_review"]), 1
        )

    def test_5_hosted_and_install(self):
        gh = self.repo / "gh"
        gh.write_text(
            "#!/bin/sh\necho '"
            + json.dumps([44, "demo", "medium", self.base, "sample.py", 3])
            + "'\n"
        )
        gh.chmod(0o700)
        env = dict(os.environ, PATH=str(self.repo) + os.pathsep + os.environ["PATH"])
        self.cli("hosted", "--latest-commit", "HEAD", "--import-report", env=env)
        self.assertEqual(self.row()["severity"], "medium")
        self.cli("install-cli", "--bin-dir", self.repo / "bin")
        self.assertEqual("Repo Guard 9.0.0", self.proc(self.repo / "bin/repo-guard", "--version").strip())
        self.assertIn("git OK", self.cli("doctor"))

    def test_5_suggest_pr(self):
        src = self.repo / "sample.py"
        src.write_text(src.read_text().replace("30", "20"))
        head = self.commit()
        self.cli("triage", REPORT)
        self.votes()
        fid = self.row()["id"]
        (self.repo / (fid + ".txt")).write_text(src.read_text().replace("20", "7"))
        self.cli("suggest-patches", "latest", "--edits", ".")
        fake = self.repo / "gh"
        fake.write_text("""#!/usr/bin/env python3
import json,sys,os
if '--method' in sys.argv:
    open('posted','w').write(sys.stdin.read())
elif '--paginate' in sys.argv:
    pass
elif sys.argv[-1]=='.head.sha':
    print(os.environ["TEST_HEAD"])
else:
    print(json.dumps([os.environ["TEST_BASE"],os.environ["TEST_HEAD"],"open"]))
""")
        fake.chmod(0o700)
        model = self.repo / "codex"
        model.write_text("""#!/usr/bin/env python3
import sys,uuid,json
sys.stdin.read()
print(json.dumps({'type':'thread.started','thread_id':str(uuid.uuid4())}))
print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps({'verdict':'approve','evidence':'fixture approval'})}}))
""")
        model.chmod(0o700)
        env = dict(
            os.environ,
            TEST_BASE=self.base,
            TEST_HEAD=head,
            PATH=str(self.repo) + os.pathsep + os.environ["PATH"],
        )
        self.cli("suggest-pr", "latest", "123", env=env, code=2)
        self.cli(
            "panel", "latest", "patch", "--evidence", "POLICY.md", "--send", env=env
        )
        self.cli("patches", "latest", "--mark", "accepted")
        result = self.cli("suggest-pr", "latest", "123", env=env)
        self.assertIn("suggestion", result)
        self.assertFalse((self.repo / "posted").exists())
        self.cli("suggest-pr", "latest", "123", "--publish", env=env)
        self.assertIn(
            "return 7",
            json.loads((self.repo / "posted").read_text())["comments"][0]["body"],
        )
        env["TEST_HEAD"] = self.base
        self.cli("suggest-pr", "latest", "123", "--publish", env=env, code=2)

    def test_5_reverify_workflow(self):
        self.cli("triage", REPORT)
        self.votes()
        prior = self.state()["id"]
        result = self.cli("reverify", prior, REPORT, "--source")
        self.assertIn("Selected 1 of 1", result)
        self.assertIn("return 30", result)
        self.assertEqual(self.state()["reverification"]["baseline"], prior)
        self.assertNotIn("panels", self.state())
        self.assertIn(
            "Suggest Patches", self.cli("dashboard", "--menu", data="t\nreports\nq\n")
        )

    def test_5_proposal_stale(self):
        self.cli("review", REPORT)
        self.votes()
        (self.repo / "sample.py").write_text("different")
        self.commit()
        self.cli("suggest-patches", "latest", code=2)
        self.assertIn(
            "HEAD", (self.latest().parent / "report/PATCH_STATUS.md").read_text()
        )
        self.assertNotIn("patch", self.state())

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
